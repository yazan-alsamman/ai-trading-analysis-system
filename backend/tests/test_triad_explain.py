"""TRIAD explain (app/services/triad_explain.py, contract triad-explain/0.1): the request built
from our aligned candle, the per-timeframe range limits, the call and its errors, what the
analysis shows (conditions hidden on NO_TRADE), and the chart-analysis flow end to end with the
VPS replaced by a mock transport, against Fadi's recorded samples."""

import hashlib
import json
import ssl
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token
from app.llm import hosted
from app.models.triad import TriadExplain
from app.services import triad_explain, triad_text
from tests.test_chart_analysis_api import URL, colors, post
from tests.test_chart_analysis_api import fake as fake  # noqa: F401 - the fixture
from tests.test_chart_engine import axis, gold, last_bar
from tests.test_chart_vision import answer, response
from tests.utils import bearer

SAMPLES = Path(__file__).parent / "fixtures" / "triad_explain"


def sample(name: str) -> dict:
    return json.loads((SAMPLES / f"{name}.response.json").read_text(encoding="utf-8"))


def candle(ts: datetime, close: float = 4171.9) -> SimpleNamespace:
    return SimpleNamespace(ts=ts, open=close - 5, high=close + 2, low=close - 6, close=close)


@pytest.fixture
def on(monkeypatch: pytest.MonkeyPatch, redis_client):
    settings = get_settings()
    monkeypatch.setattr(settings, "triad_explain_url", "https://triad.test")
    monkeypatch.setattr(settings, "triad_explain_key", SecretStr("tx_test"))
    monkeypatch.setattr(settings, "triad_explain_text_timeout_seconds", 0)  # the template
    return settings


def vps(status: int, body: dict | None, seen: list | None = None) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handle)


# --- the request ---------------------------------------------------------------------------------


def test_request_from_our_aligned_candle() -> None:
    at = datetime(2025, 11, 28, 10, 0, tzinfo=UTC)
    aid = uuid.uuid4()
    body = triad_explain.build_request(aid, "XAU/USD", "15m", candle(at), "ar")
    assert body == {
        "schema": "triad-explain/0.1",
        "chart_analysis_id": str(aid),
        "symbol": "XAUUSD",
        "timeframe": "M15",
        "last_candle": {
            "open_utc": "2025-11-28T10:00:00Z",
            "open": 4166.9,
            "high": 4173.9,
            "low": 4165.9,
            "close": 4171.9,
        },
        "range_start_utc": "2025-11-25T10:15:00Z",  # 3 days to the end of the last candle
        "lang": "ar",
    }
    m1 = triad_explain.build_request(aid, "XAUUSD", "1m", candle(at), "en")
    assert m1["range_start_utc"] == "2025-11-28T04:01:00Z"  # 6 h
    m5 = triad_explain.build_request(aid, "XAUUSD", "5m", candle(at), "en")
    assert m5["range_start_utc"] == "2025-11-27T10:05:00Z"  # 24 h


def test_no_request_outside_the_contract() -> None:
    at = datetime(2025, 11, 28, 10, 0, tzinfo=UTC)
    aid = uuid.uuid4()
    assert triad_explain.build_request(aid, "EUR/USD", "15m", candle(at), "en") == "not_gold"
    assert triad_explain.build_request(aid, "XAU/USD", "1d", candle(at), "en") == (
        "unsupported_timeframe"
    )
    assert triad_explain.build_request(aid, "XAU/USD", "15m", None, "en") == "not_aligned"


# --- the answer ----------------------------------------------------------------------------------


def test_signal_view_keeps_conditions_and_no_trade_hides_them() -> None:
    at = datetime(2025, 11, 28, 10, 0, tzinfo=UTC)
    signal = triad_explain.view(sample("signal_m15"), at, "M15")
    assert signal.verdict == "SIGNAL" and signal.signals_now
    first = signal.signals_now[0]
    assert first.brain == "LEVELS" and first.side == "buy" and first.score > first.threshold
    assert 0 < len(first.factors) <= 5 and first.factors[0].meaning_ar
    assert signal.conditions and signal.levels and signal.near_misses
    assert signal.conditions[0].price == 4172.77  # drawn on the chart with a SIGNAL
    assert signal.levels[0].code == "h4l"
    assert signal.label == "demo / forward test"

    quiet = triad_explain.view(sample("no_trade_m1"), at, "M1")
    assert quiet.verdict == "NO_TRADE" and quiet.signals_now == []
    assert quiet.conditions == []  # Yazan: no price thresholds near price on NO_TRADE
    assert "conditions" in sample("no_trade_m1")  # TRIAD still sends them (kept for review)


@pytest.mark.parametrize(
    ("status", "body", "skip"),
    [
        (409, sample("error_alignment"), "alignment_failed"),
        (429, {"error": "busy"}, "busy"),
        (404, {"error": "no_bars"}, "no_bars"),
        (422, {"error": "range_too_long"}, "rejected"),
        (401, {"error": "bad_key"}, "rejected"),
        (503, None, "unavailable"),
    ],
)
async def test_errors_fall_back(on, redis_client, status, body, skip) -> None:
    at = datetime(2025, 11, 28, 10, 0, tzinfo=UTC)
    shown, why, row = await triad_explain.explain(
        redis_client,
        analysis_id=uuid.uuid4(),
        symbol="XAU/USD",
        timeframe="15m",
        candle=candle(at),
        language="en",
        extraction=None,
        transport=vps(status, body),
    )
    assert shown is None and why == skip
    assert row is not None and row.error == skip and row.http_status == status


async def test_the_call_sends_the_key_and_honours_the_minute_limit(
    on, redis_client, monkeypatch
) -> None:
    monkeypatch.setattr(on, "triad_explain_per_minute", 1)
    async for key in redis_client.scan_iter(f"{triad_explain.RATE_KEY}*"):
        await redis_client.delete(key)
    seen: list[httpx.Request] = []
    args = dict(
        symbol="XAU/USD",
        timeframe="15m",
        candle=candle(datetime(2025, 11, 28, 10, 0, tzinfo=UTC)),
        language="ar",
        extraction=None,
        transport=vps(200, sample("signal_m15"), seen),
    )
    shown, why, _ = await triad_explain.explain(redis_client, analysis_id=uuid.uuid4(), **args)
    assert why is None and shown.verdict == "SIGNAL"
    assert shown.disclaimer.startswith("TRIAD محرّك")  # the answer's language
    assert str(seen[0].url) == "https://triad.test/explain"
    assert seen[0].headers["X-API-Key"] == "tx_test"
    _, why, row = await triad_explain.explain(redis_client, analysis_id=uuid.uuid4(), **args)
    assert why == "busy" and row is None and len(seen) == 1  # not sent: over 1 a minute


async def test_off_without_url_or_key(redis_client) -> None:
    shown, why, row = await triad_explain.explain(
        redis_client,
        analysis_id=uuid.uuid4(),
        symbol="XAU/USD",
        timeframe="15m",
        candle=candle(datetime(2025, 11, 28, tzinfo=UTC)),
        language="en",
        extraction=None,
    )
    assert (shown, why, row) == (None, "off", None)


# --- the chart analysis ------------------------------------------------------------------------


async def test_chart_analysis_adds_triads_reading_and_stores_the_call(
    client: AsyncClient, session: AsyncSession, make_user, fake, on, monkeypatch, redis_client
) -> None:
    async for key in redis_client.scan_iter(f"{triad_explain.RATE_KEY}*"):
        await redis_client.delete(key)
    instrument = await gold(session)
    user = await make_user("triad@example.com")
    last = await last_bar(session, instrument)
    seen: list[httpx.Request] = []
    replies = iter([(200, sample("no_trade_m1")), (409, sample("error_alignment"))])
    original = triad_explain.call

    async def via_mock(body, *, transport=None):
        status, payload = next(replies)
        return await original(body, transport=vps(status, payload, seen))

    monkeypatch.setattr(triad_explain, "call", via_mock)
    reading = answer(
        symbol_guess="XAUUSD",
        timeframe_guess="1m",
        price_axis=axis(3560, 3640),
        last_candle={k: v + 0.3 for k, v in last.items()},
    )
    fake.answers = [response(reading)]
    headers = bearer(create_access_token(user))
    body = (await post(client, headers)).json()
    r = body["result"]
    assert r["levels_source"] == "engine"  # our levels engine still answers
    assert r["triad"]["verdict"] == "NO_TRADE" and r["triad"]["conditions"] == []
    assert r["triad"]["label"] == "demo / forward test" and r["triad_skipped"] is None
    assert r["triad"]["text_source"] == "template" and "TRIAD" in r["triad"]["text"]

    sent = json.loads(seen[0].content)
    assert sent["chart_analysis_id"] == body["id"] and sent["timeframe"] == "M1"
    assert sent["last_candle"]["close"] == last["close"]  # our bar, not the model's reading
    stored = await session.scalar(select(TriadExplain))
    assert str(stored.chart_analysis_id) == body["id"] and stored.verdict == "NO_TRADE"
    assert stored.response["conditions"] is not None  # kept for review
    assert stored.extraction["symbol_guess"] == "XAUUSD"

    # TRIAD's candle differs: the analysis says why and keeps the engine's levels
    fake.answers = [response(reading.model_copy(update={"summary": "another chart"}))]
    other = (await post(client, headers, colors(2)[1])).json()
    assert other["result"]["triad"] is None
    assert other["result"]["triad_skipped"] == "alignment_failed"
    assert other["result"]["levels_source"] == "engine"

    # deleted with the analysis
    assert (await client.delete(f"{URL}/{body['id']}", headers=headers)).status_code == 204
    left = await session.scalar(select(func.count()).select_from(TriadExplain))
    assert left == 1


async def test_no_call_when_the_chart_is_not_aligned(
    client: AsyncClient, session: AsyncSession, make_user, fake, on, monkeypatch
) -> None:
    await gold(session)
    user = await make_user("far@example.com")
    called = []

    async def never(body, *, transport=None):
        called.append(body)
        raise AssertionError("TRIAD must not be asked without an aligned candle")

    monkeypatch.setattr(triad_explain, "call", never)
    fake.answers = [
        response(
            answer(
                symbol_guess="XAUUSD",
                timeframe_guess="1m",
                price_axis=axis(3560, 3640),
                last_candle={"open": 1, "high": 2, "low": 0.5, "close": 1.5},
            )
        )
    ]
    r = (await post(client, bearer(create_access_token(user)))).json()["result"]
    assert r["triad"] is None and called == []


# --- the pinned certificate ---------------------------------------------------------------------

CERT = Path(triad_explain.__file__).parent.parent / "certs" / "triad_explain.pem"


def test_the_bundled_certificate_is_fadis() -> None:
    # the fingerprint Fadi sent with it (email of 2026-12-02); a swapped file fails here
    der = ssl.PEM_cert_to_DER_cert(CERT.read_text(encoding="ascii"))
    assert hashlib.sha256(der).hexdigest().upper() == (
        "B5523201A2EF27F320CCAE38F76A0112C081792F557986C48A8C6CF2EADAE1CA"
    )


def test_only_the_pinned_certificate_is_trusted(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "triad_explain_ca_file", str(CERT))
    ctx = triad_explain.tls_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    trusted = ctx.get_ca_certs()
    assert len(trusted) == 1 and "triad-explain" in str(trusted[0]["subject"])


async def test_a_missing_certificate_file_falls_back(monkeypatch, on) -> None:
    monkeypatch.setattr(on, "triad_explain_ca_file", "/nonexistent/triad.pem")
    status, _, skip, _ = await triad_explain.call({"schema": triad_explain.SCHEMA})
    assert status is None and skip == "unavailable"


# --- the plain-text explanation ------------------------------------------------------------------

AT = datetime(2025, 11, 28, 10, 0, tzinfo=UTC)


def test_template_text_signal_and_no_trade() -> None:
    signal = triad_explain.view(sample("signal_m15"), AT, "M15")
    ar = triad_text.template_text(signal, "ar")
    assert ar.startswith("عند هذه الشمعة أعطى TRIAD إشارة شراء من LEVELS")
    assert "0.550" in ar and "0.494" in ar and "مكان السعر بمدى مبارح نسبةً للصفقة،" in ar
    assert "اتجاه الصفقة" not in ar  # the trade's own side is not a reason
    assert "4172.77" in ar and "أقرب مستويات TRIAD" in ar
    en = triad_text.template_text(signal, "en")
    assert en.startswith("At this candle TRIAD gave a buy signal from LEVELS")

    quiet = triad_explain.view(sample("no_trade_m1"), AT, "M1")
    text = triad_text.template_text(quiet, "ar")
    assert text.startswith("لا توجد صفقة لدى TRIAD عند هذه الشمعة")
    assert "4150.00" not in text or "4150.00 (" in text  # a trigger price only as a level
    for word in ("ادخل", "وقف", "هدف"):
        assert word not in text


def test_the_model_never_sees_conditions_on_no_trade() -> None:
    quiet = triad_explain.view(sample("no_trade_m1"), AT, "M1")
    facts = triad_text._facts(quiet)
    assert "conditions" not in json.dumps(facts) and facts["verdict"] == "NO_TRADE"
    assert len(facts["nearest_levels"]) <= 2


async def test_llm_text_first_then_the_template(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "triad_explain_text_timeout_seconds", 5)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(hosted, "configured", lambda: (True, None))
    seen: list = []

    async def answers(messages, **kw):
        seen.append(messages)
        return hosted.HostedReply(
            content="**TRIAD** لا يرى صفقة عند هذه الشمعة، والسعر قريب من مستوى h4l.",
            model="m",
            input_tokens=1,
            output_tokens=1,
        )

    monkeypatch.setattr(hosted, "chat", answers)
    quiet = triad_explain.view(sample("no_trade_m1"), AT, "M1")
    text, source = await triad_text.write(quiet, "ar")
    assert source == "llm" and text.startswith("TRIAD لا يرى")  # markdown stripped
    assert "Language: Arabic" in seen[0][1]["content"]

    async def fails(messages, **kw):
        raise hosted.HostedError("unavailable", "down")

    monkeypatch.setattr(hosted, "chat", fails)
    text, source = await triad_text.write(quiet, "en")
    assert source == "template" and text.startswith("TRIAD has no trade")
