"""Step E12: the backend and hybrid price sources (app/trader/market/backend_candles.py), against a
fake backend on 127.0.0.1 started by the test. No test reaches the real backend: the settings
are cleared for every trader test (tests/trader/conftest.py), and every URL here is loopback.

B1 off by default · B2 equality with the CSV source · B3 the hybrid split · B4 pagination,
merging, the bar cap, the instrument lookup · B5 errors · B6 the budget · B7 the missing spread ·
B8 the key never shows · B9 no real settings."""

import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.trader import api
from app.trader.analysis import Sources, dumps, validate_report
from app.trader.engine.report_v3 import analyse_v3_report
from app.trader.market import backend_candles as B
from app.trader.market.candles import Bar
from app.trader.market.fxpro_csv import HEADER, FxProCsvSource
from app.trader.news import load_calendar
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG, T, report
from tests.trader.test_context import ENTRY_UTC, LAST, MIN, make_bars, up
from tests.trader.timing import assert_within

SETTINGS = CONFIG.market
KEY = "unit-test-key-" + "q7" * 12  # a made-up value, for the leak checks
GOLD_ID = "6f1c2a8e-4b1d-4c55-9a51-2d6f0c9e7b13"
GOLD = {"id": GOLD_ID, "symbol": "XAU/USD", "source": "fxpro"}
EPOCH = datetime(1970, 1, 1)
STAMP = datetime(2026, 12, 18, 12, 0)
CANDLES = f"/api/v1/market/instruments/{GOLD_ID}/candles"


# --- the fake backend ---------------------------------------------------------------------------


def row(bar: Bar, spread: bool = True) -> dict:
    out = {"time": int((bar.time - EPOCH).total_seconds()), "open": bar.open, "high": bar.high,
           "low": bar.low, "close": bar.close, "volume": float(bar.tick_volume)}  # fmt: skip
    if spread:
        out["spread"] = bar.spread
    return out


def parse_time(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")


class Fake:
    """The backend's market endpoints, as backend/app/api/v1/market.py answers them."""

    def __init__(self, rows: list[dict], instruments=(GOLD,), key: str = KEY) -> None:
        self.rows = sorted(rows, key=lambda r: r["time"])
        self.instruments, self.key = list(instruments), key
        self.log: list[tuple[str, dict]] = []
        self.delay = 0.0
        self.override = None  # (path, params, number of the request) -> (status, body) or None

    def answer(self, path: str, params: dict) -> tuple[int, bytes]:
        if path == "/api/v1/market/instruments":
            items = [i for i in self.instruments if params.get("q", "") in i["symbol"]]
            return 200, json.dumps({"items": items, "total": len(items)}).encode()
        if path.startswith("/api/v1/market/instruments/") and path.endswith("/candles"):
            limit = int(params.get("limit", 500))
            end = params.get("end")
            rows = self.rows
            if end:
                last = (parse_time(end) - EPOCH).total_seconds()
                rows = [r for r in rows if r["time"] <= last]
            if "start" in params:
                first = (parse_time(params["start"]) - EPOCH).total_seconds()
                rows = [r for r in rows if r["time"] >= first][:limit]
            else:
                rows = rows[-limit:]
            body = {"instrument_id": path.split("/")[-2], "timeframe": params["timeframe"],
                    "candles": rows}  # fmt: skip
            return 200, json.dumps(body).encode()
        return 404, b'{"detail": "not found"}'


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    fake: Fake

    def log_message(self, *args) -> None:  # quiet
        pass

    def do_GET(self) -> None:  # noqa: N802
        parts = urlsplit(self.path)
        params = {k: v[0] for k, v in parse_qs(parts.query).items()}
        fake = self.fake
        fake.log.append((parts.path, params))
        if fake.delay:
            time.sleep(fake.delay)
        found = fake.override(parts.path, params, len(fake.log)) if fake.override else None
        if found is None:
            if self.headers.get("X-API-Key") != fake.key:
                found = 401, b'{"detail": "bad key"}'
            else:
                found = fake.answer(parts.path, params)
        status, body = found
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:  # the client gave up (a timeout test)
            pass


@pytest.fixture
def serve():
    servers = []

    def start(fake: Fake) -> str:
        handler = type("FakeHandler", (Handler,), {"fake": fake})
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def source(url: str, **kwargs) -> B.BackendCandleSource:
    return B.BackendCandleSource(url, KEY, SETTINGS, **kwargs)


def candle_requests(fake: Fake) -> list[dict]:
    return [p for path, p in fake.log if path.endswith("/candles")]


# --- the synthetic fixture: a CSV export and a report priced by it -----------------------------


def write_csv(path, bars: list[Bar]):
    """The bars as an FxPro MT5 export, on a server clock two hours ahead of UTC (winter)."""
    lines = [HEADER]
    for b in bars:
        server = b.time + timedelta(hours=2)
        lines.append("\t".join([server.strftime("%Y.%m.%d"), server.strftime("%H:%M:%S"),
                                f"{b.open:.2f}", f"{b.high:.2f}", f"{b.low:.2f}", f"{b.close:.2f}",
                                "50", "5000", str(round(b.spread / 0.01))]))  # fmt: skip
    path.write_text("\n".join(lines), encoding="utf-8")
    return FxProCsvSource(path, SETTINGS)


def csv_bars(csv: FxProCsvSource) -> list[Bar]:
    first, last = csv.bounds()
    out, cursor = [], first
    while cursor <= last:
        out += csv.get_m1(cursor, min(cursor + timedelta(days=7), last + MIN))
        cursor += timedelta(days=7)
    return out


def priced_report():
    """Twelve trades on one morning at the prices of the synthetic market, and one in April that
    no source covers (as tests/trader/test_analysis.py's with_candles)."""
    trades = []
    for i in range(12):
        opened = i * 17
        entry = round(up(ENTRY_UTC + opened * MIN), 2)
        exit_ = round(up(ENTRY_UTC + (opened + 5) * MIN), 2)
        trades.append(T(opened, opened + 5, entry=entry, pnl=round(exit_ - entry, 2), sl=entry - 1))
    trades.append(T(40 * 1440, 40 * 1440 + 5, entry=3000.0, sl=2999.0))
    return report(trades)


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    """(CSV source of the whole month, its bars, CSV source of the first part only)."""
    folder = tmp_path_factory.mktemp("e12")
    bars = make_bars(up)
    full = write_csv(folder / "GOLD_M1_full.csv", bars)
    cut = ENTRY_UTC + timedelta(minutes=100)  # inside the morning's trades
    part = write_csv(folder / "GOLD_M1_part.csv", [b for b in bars if b.time < cut])
    return full, csv_bars(full), part


def analyse(candles, name: str = "x") -> dict:
    sources = Sources(candles, load_calendar(), name)
    return analyse_v3_report(priced_report(), sources, CONFIG, generated_at=STAMP,
                             source_format="html", narrative="template")  # fmt: skip


def without_source(value):
    """The report with the blocks that name the candle source taken out."""
    if isinstance(value, dict):
        return {k: without_source(v) for k, v in value.items() if k != "candle_source"}
    if isinstance(value, list):
        return [without_source(v) for v in value]
    return value


def final(report: dict) -> dict:
    return report["scores"]["final_score"]


@pytest.fixture(scope="module")
def csv_report(market):
    return analyse(market[0], "fxpro export")


# --- B1 and B9: off by default, and never the real settings -------------------------------------


def test_b9_the_real_settings_are_cleared_for_every_trader_test():
    assert all(name not in os.environ for name in B.SETTINGS)


def test_b1_without_settings_the_selection_is_the_behaviour_before_e12():
    assert B.select_candles(SETTINGS, {}) == (None, "none")
    assert B.select_candles(SETTINGS, {"TRADER_PRICE_SOURCE": ""}) == (None, "none")
    sources = api.default_sources()
    if not os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"):
        assert (sources.candles, sources.candle_source_name) == (None, "none")
    else:
        assert sources.candle_source_name in ("fxpro export", "none")
        assert api.default_sources().candles is sources.candles  # the export is built once


@pytest.mark.parametrize(
    "env, says",
    [
        ({"TRADER_PRICE_SOURCE": "cloud"}, "must be 'backend' or 'hybrid'"),
        ({"TRADER_PRICE_SOURCE": "backend", "TRADER_CANDLES_BASE_URL": "https://x.test"},
         "needs TRADER_CANDLES_BASE_URL and TRADER_CANDLES_API_KEY"),
        ({"TRADER_PRICE_SOURCE": "backend", "TRADER_CANDLES_API_KEY": KEY},
         "needs TRADER_CANDLES_BASE_URL and TRADER_CANDLES_API_KEY"),
        ({"TRADER_PRICE_SOURCE": "hybrid", "TRADER_CANDLES_BASE_URL": "https://x.test",
          "TRADER_CANDLES_API_KEY": KEY}, "hybrid needs the pinned export"),
        ({"TRADER_PRICE_SOURCE": "backend", "TRADER_CANDLES_BASE_URL": "http://x.test",
          "TRADER_CANDLES_API_KEY": KEY}, "plain http is accepted only for a loopback host"),
    ],
)  # fmt: skip
def test_b1_a_mode_without_its_settings_falls_back_and_says_why(env, says, caplog):
    B._logged.clear()
    with caplog.at_level(logging.WARNING, logger=B.__name__):
        assert B.select_candles(SETTINGS, env) == (None, "none")
    assert says in caplog.text and KEY not in caplog.text


def test_the_modes_build_a_new_backend_source_for_each_request(serve):
    url = serve(Fake([]))
    env = {"TRADER_PRICE_SOURCE": "BACKEND ", "TRADER_CANDLES_BASE_URL": url,
           "TRADER_CANDLES_API_KEY": KEY}  # fmt: skip
    first, name = B.select_candles(SETTINGS, env)
    second, _ = B.select_candles(SETTINGS, env)
    assert isinstance(first, B.BackendCandleSource) and name == "team backend"
    assert first is not second


# --- B2: the same bars give the same report -----------------------------------------------------


def test_b2_the_backend_report_equals_the_csv_report(market, csv_report, serve):
    fake = Fake([row(b) for b in market[1]])
    backend = source(serve(fake))
    report = analyse(backend, "team backend")
    assert validate_report(report, "3") == []
    assert without_source(report) == without_source(csv_report)
    assert final(csv_report)["status"] != "withheld"  # 12 of the 13 trades priced: 0.92
    assert final(csv_report)["value"] is not None
    assert backend.stopped is None and backend.requests > 0


def test_b2_the_hybrid_report_equals_the_csv_report(market, csv_report, serve):
    fake = Fake([row(b) for b in market[1]])
    hybrid = B.HybridSource(market[2], source(serve(fake)), SETTINGS)
    report = analyse(hybrid, "fxpro export + team backend")
    assert validate_report(report, "3") == []
    assert without_source(report) == without_source(csv_report)
    assert report["header"]["versions"]["candle_source"]["name"] == "fxpro export + team backend"


# --- B3: the hybrid asks the backend only for what the export does not have ---------------------


def test_b3_the_hybrid_requests_only_minutes_after_the_exports_last_bar(market, serve):
    fake = Fake([row(b) for b in market[1]])
    hybrid = B.HybridSource(market[2], source(serve(fake)), SETTINGS)
    analyse(hybrid)
    split = market[2].coverage_end
    requests = candle_requests(fake)
    assert requests
    for params in requests:
        if "start" in params:
            assert parse_time(params["start"]) >= split
        else:  # the latest bar
            assert params["limit"] == "1"
    starts = [parse_time(p["start"]) for p in requests if "start" in p]
    assert min(starts) == split


def test_b3_without_the_backend_the_hybrid_is_the_export(market, serve):
    fake = Fake([])
    hybrid = B.HybridSource(market[2], source(serve(fake)), SETTINGS)
    assert hybrid.bounds() == market[2].bounds()
    cut = market[2].coverage_end
    assert hybrid.covers(cut - timedelta(hours=2), cut)
    assert not hybrid.covers(cut - timedelta(hours=2), cut + MIN)
    assert hybrid.get_m1(cut - timedelta(hours=1), cut + timedelta(hours=1)) == market[2].get_m1(
        cut - timedelta(hours=1), cut
    )


# --- B4: pagination, merging, the cap, the instrument -------------------------------------------


def every_minute(first: datetime, days: int) -> list[Bar]:
    return [Bar(first + i * MIN, 3000.0, 3000.5, 2999.5, 3000.2, 7, 0, 0.3)
            for i in range(days * 1440)]  # fmt: skip


def test_b4_a_long_window_is_paginated_from_just_after_the_last_bar(serve):
    bars = every_minute(datetime(2026, 1, 5), 12)
    fake = Fake([row(b) for b in bars])
    backend = source(serve(fake))
    start, end = datetime(2026, 1, 6), datetime(2026, 1, 13)
    got = backend.get_m1(start, end)
    assert [b.time for b in got] == [b.time for b in bars if start <= b.time < end]
    pages = [p for p in candle_requests(fake) if "start" in p and p["limit"] == "5000"]
    assert len(pages) >= 3
    run = [parse_time(p["start"]) for p in pages]
    served = sorted(int((b.time - EPOCH).total_seconds()) for b in bars)
    for previous, nxt in zip(run, run[1:], strict=False):
        first = served.index(int((previous - EPOCH).total_seconds()))
        last_served = EPOCH + timedelta(seconds=served[first + 4999])
        assert nxt == last_served + MIN
    assert backend.covers(start, end)


def test_b4_overlapping_requests_are_fetched_once(serve):
    fake = Fake([row(b) for b in every_minute(datetime(2026, 1, 5), 12)])
    backend = source(serve(fake))
    backend.get_m1(datetime(2026, 1, 7), datetime(2026, 1, 9))
    before = len(candle_requests(fake))
    backend.get_m1(datetime(2026, 1, 7, 6), datetime(2026, 1, 9, 6))
    backend.get_m1(datetime(2026, 1, 8), datetime(2026, 1, 8, 0, 1))
    assert len(candle_requests(fake)) == before


def test_b4_the_bar_cap_stops_the_fetch_and_the_rest_is_not_covered(serve):
    bars = every_minute(datetime(2026, 1, 5), 12)
    fake = Fake([row(b) for b in bars])
    backend = source(serve(fake), cap=12_000)
    got = backend.get_m1(datetime(2026, 1, 5), datetime(2026, 1, 12))
    assert backend.stopped == "cap" and backend.bars_fetched <= 12_000
    assert 0 < len(got) < 7 * 1440
    assert not backend.covers(datetime(2026, 1, 5), datetime(2026, 1, 12))
    assert not backend.covers(datetime(2026, 1, 11), datetime(2026, 1, 11, 1))
    before = len(fake.log)
    assert backend.get_m1(datetime(2026, 1, 15), datetime(2026, 1, 16)) == []
    assert len(fake.log) == before  # stopped for the rest of the request


@pytest.mark.parametrize(
    "instruments, found",
    [
        ([], False),
        ([GOLD], True),
        ([GOLD, {"id": str(uuid.uuid4()), "symbol": "XAU/USD", "source": "dukascopy"}], True),
        ([{"id": GOLD_ID, "symbol": "XAUUSD", "source": "FxPro"}], True),
        ([GOLD, {"id": str(uuid.uuid4()), "symbol": "XAUUSD", "source": "fxpro"}], False),
    ],
)
def test_b4_the_instrument_is_found_only_when_exactly_one_matches(instruments, found, serve):
    fake = Fake([row(b) for b in every_minute(datetime(2026, 1, 5), 2)], instruments)
    backend = source(serve(fake))
    span = (datetime(2026, 1, 5, 12), datetime(2026, 1, 5, 13))
    assert (len(backend.get_m1(*span)) == 60) is found
    assert backend.covers(*span) is found
    lookups = [p for path, p in fake.log if path == "/api/v1/market/instruments"]
    assert len(lookups) == 1 and lookups[0]["source"] == "fxpro"
    if not found:
        assert candle_requests(fake) == []


def test_b4_a_configured_instrument_skips_the_lookup(serve):
    fake = Fake([row(b) for b in every_minute(datetime(2026, 1, 5), 2)], instruments=[])
    backend = source(serve(fake), instrument_id=GOLD_ID)
    assert len(backend.get_m1(datetime(2026, 1, 5, 12), datetime(2026, 1, 5, 13))) == 60
    assert all(path == CANDLES for path, _ in fake.log)


# --- B5: errors end with the price guard deciding -----------------------------------------------


def failing(kind: str, after: int = 0):
    """An override that fails every request after the first ``after``."""

    def override(path, params, number):
        if number <= after:
            return None
        if kind == "malformed":
            return 200, b'{"candles": [ {"time": "soon"'
        if kind == "empty":
            return 200, b'{"items": [], "total": 0}' if path.endswith("instruments") else (
                b'{"timeframe": "1m", "candles": []}')  # fmt: skip
        if kind == "timeout":
            time.sleep(1.0)
            return None
        return int(kind), b'{"detail": "no"}'

    return override


ERRORS = ["401", "403", "404", "422", "429", "timeout", "malformed", "empty"]


@pytest.mark.parametrize("kind", ERRORS)
def test_b5_an_error_leaves_the_prices_missing_and_the_guard_withholds(kind, market, serve):
    fake = Fake([row(b) for b in market[1]])
    fake.override = failing(kind)
    backend = source(serve(fake), timeout=0.3)
    report = analyse(backend)
    assert validate_report(report, "3") == []
    assert final(report)["status"] == "withheld"
    assert final(report)["price_coverage"] == 0.0
    expected = {"timeout": "timeout", "malformed": "malformed", "empty": None}
    assert backend.stopped == expected.get(kind, f"http_{kind}")


@pytest.mark.parametrize("kind", ["429", "malformed", "timeout"])
def test_b5_a_failure_partway_counts_the_unfetched_trades_as_not_covered(kind, market, serve):
    fake = Fake([row(b) for b in market[1]])
    fake.override = failing(kind, after=4)  # the lookup, the two bounds, one page
    backend = source(serve(fake), timeout=0.3)
    report = analyse(backend)
    assert validate_report(report, "3") == []
    assert backend.stopped is not None
    assert final(report)["status"] == "withheld"
    assert final(report)["price_coverage"] < 0.9


@pytest.fixture
def route(serve, monkeypatch):
    """The real route with TRADER_PRICE_SOURCE=backend pointed at a fake backend."""

    def start(fake: Fake) -> TestClient:
        monkeypatch.setenv("TRADER_PRICE_SOURCE", "backend")
        monkeypatch.setenv("TRADER_CANDLES_BASE_URL", serve(fake))
        monkeypatch.setenv("TRADER_CANDLES_API_KEY", KEY)
        app.dependency_overrides.pop(api.get_sources, None)
        return TestClient(app)

    return start


def post(client: TestClient):
    files = {"file": ("report.html", fixture_bytes("scenario_fxpro_demo.html"), "text/html")}
    return client.post(api.ROUTE + "?narrative=template", files=files)


@pytest.mark.parametrize("kind", ERRORS)
def test_b5_the_route_answers_a_valid_report_whatever_the_backend_does(kind, route, monkeypatch):
    monkeypatch.setattr(B, "REQUEST_TIMEOUT_SECONDS", 0.3)
    fake = Fake([row(b) for b in make_bars(up)])
    fake.override = failing(kind)
    response = post(route(fake))
    assert response.status_code == 200
    report = response.json()
    assert validate_report(report, "3") == []
    assert report["header"]["versions"]["candle_source"]["name"] == "team backend"
    assert final(report)["status"] == "withheld"


# --- B6: the budget -----------------------------------------------------------------------------


def test_b6_a_slow_backend_stops_at_the_budget(serve):
    fake = Fake([row(b) for b in every_minute(datetime(2026, 1, 5), 12)])
    fake.delay = 0.25
    backend = source(serve(fake), budget=1.0)
    started = time.monotonic()
    backend.get_m1(datetime(2026, 1, 5), datetime(2026, 1, 12))
    took = time.monotonic() - started
    assert backend.stopped == "budget"
    assert not backend.covers(datetime(2026, 1, 5), datetime(2026, 1, 12))
    assert_within(took, 1.0 + 0.5, "a slow backend against a 1 s budget")


def test_b6_with_a_slow_backend_the_route_stays_inside_its_limit(route):
    """The production budget (8 s) against a backend that takes 1.5 s per answer."""
    fake = Fake([row(b) for b in make_bars(up)])
    fake.delay = 1.5
    client = route(fake)
    started = time.monotonic()
    response = post(client)
    took = time.monotonic() - started
    assert response.status_code == 200 and validate_report(response.json(), "3") == []
    assert len(fake.log) <= B.FETCH_BUDGET_SECONDS / fake.delay + 1
    assert_within(took, CONFIG.upload["time_budget_seconds"], "the route with a slow backend")


# --- B7: a bar without a spread -----------------------------------------------------------------


def test_b7_a_null_spread_becomes_zero_the_no_spread_rule(serve):
    bars = every_minute(datetime(2026, 1, 5), 1)
    rows = [row(b, spread=i % 2 == 0) for i, b in enumerate(bars)]
    rows[0]["spread"] = None
    backend = source(serve(Fake(rows)))
    got = backend.get_m1(datetime(2026, 1, 5), datetime(2026, 1, 6))
    assert [b.spread for b in got[:4]] == [0.0, 0.0, 0.3, 0.0]


def test_b7_null_spreads_leave_the_scores_unchanged(market, csv_report, serve):
    fake = Fake([row(b, spread=False) for b in market[1]])
    report = analyse(source(serve(fake)))
    assert report["scores"] == csv_report["scores"]
    assert "not_assessable_no_spread" in dumps(report)
    assert "not_assessable_no_spread" not in dumps(csv_report)


# --- B8: the key never shows --------------------------------------------------------------------


def test_b8_the_key_is_in_no_log_report_repr_or_error(market, serve, caplog):
    fake = Fake([row(b) for b in market[1]])
    with caplog.at_level(logging.DEBUG):
        good = source(serve(fake))
        report = analyse(good)
        bad = Fake([row(b) for b in market[1]])
        bad.override = failing("401", after=2)
        failed = source(serve(bad))
        analyse(failed)
        B._logged.clear()
        B.select_candles(SETTINGS, {"TRADER_PRICE_SOURCE": "backend",
                                    "TRADER_CANDLES_API_KEY": KEY})  # fmt: skip
    assert fake.log and all(h == KEY for h in [fake.key])
    for text in (caplog.text, dumps(report), repr(good), repr(failed), repr(good._client),
                 str(failed.stopped)):  # fmt: skip
        assert KEY not in text
    assert all(KEY not in json.dumps(p) for _, p in fake.log + bad.log)  # never in a URL


def test_b8_tls_is_verified_and_plain_http_is_loopback_only():
    for url in (
        "http://triad.example",
        "ftp://x.test",
        "https://user:pw@x.test",
        "https://x.test/?a=1",
    ):
        with pytest.raises(ValueError):
            source(url)
    secure = source("https://x.test")
    connection = secure._client._connection(1.0)
    assert connection._context.verify_mode.name == "CERT_REQUIRED"
    assert connection._context.check_hostname


def test_the_full_month_is_far_inside_the_cap_and_budget(market, serve):
    fake = Fake([row(b) for b in market[1]])
    backend = source(serve(fake))
    analyse(backend)
    assert backend.stopped is None and backend.bars_fetched < B.MAX_BARS_PER_UPLOAD
    assert LAST > ENTRY_UTC
