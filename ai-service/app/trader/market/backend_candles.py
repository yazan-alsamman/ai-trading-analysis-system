"""M1 gold candles from the team's backend REST endpoint (Amendment 2), and the "hybrid" source
(the pinned FxPro export up to its last bar, the backend only for the minutes after it). Step E12.

OFF by default. ``request_sources`` picks the route's sources from the environment:

    TRADER_PRICE_SOURCE unset or empty   exactly the behaviour before E12: the pinned FxPro export
                                         when TRADER_ANALYSIS_PRIVATE_DIR is set, else no candles
    TRADER_PRICE_SOURCE=backend          the backend only (needs TRADER_CANDLES_BASE_URL and
                                         TRADER_CANDLES_API_KEY)
    TRADER_PRICE_SOURCE=hybrid           the export, and the backend after its last bar (needs
                                         the pinned export in TRADER_ANALYSIS_PRIVATE_DIR, the
                                         URL and the key)

Any other value, or a mode whose settings are missing or not valid, falls back to the behaviour
before E12 and logs the reason (setting names only). TRADER_CANDLES_INSTRUMENT_ID is optional.

The backend source is built anew for each request and keeps what it fetched in memory for that
request only: nothing goes to disk, nothing about the trader is kept or logged, and the API key
is sent only in the X-API-Key header (never logged, never in an error or a repr). TLS is always
verified; plain HTTP is accepted only for a loopback host (the tests' fake server).

Fetching. Bars are fetched in blocks of three UTC days (one request of 5,000 bars holds them),
contiguous missing blocks in one paginated range, from just after the last bar returned. A
request that fails (401, 403, 404, 422, 429, any other status, a timeout after one retry, a TLS
or network error, a malformed answer), the bar cap (250,000 per upload) or the time budget (8 s
per upload, from the first request) STOPS the fetching for the rest of the request: there is no
waiting loop; one request waits at most 4 s. What was not fetched is missing, and ``covers``
says so, so the price guard decides. Nothing raises to the caller.

Coverage. ``covers(start, end)`` is true only when [start, end) lies inside the backend's first
and last closed bar (two requests per upload), every block it touches was fetched completely,
AND no block in the engine's hourly lookback before it (16 days, score config) failed. A trade
whose window was not fetched, or only partly, is therefore not covered.

Spread. The backend's ``spread`` is the time-weighted mean ask minus bid of the minute; a
backfilled bar has none (null). The engine's existing rule for a bar with no spread is a spread
of 0 (the context checks treat a spread <= 0 as "no spread"), so null becomes 0.0. The v3 score
features never read a bar's spread (a sell's ask is the bid plus the configured reference
spread); see docs/trader/DEPLOYMENT.md for what it means for the context checks.
"""

from __future__ import annotations

import http.client
import json
import logging
import math
import os
import ssl
import threading
import time
import uuid
from bisect import bisect_left
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from app.trader.market.candles import Bar, CandleSource
from app.trader.market.fxpro_csv import FxProCsvSource
from app.trader.market.schedule import trading_minutes

log = logging.getLogger(__name__)

ENV_MODE = "TRADER_PRICE_SOURCE"
ENV_URL = "TRADER_CANDLES_BASE_URL"
ENV_KEY = "TRADER_CANDLES_API_KEY"
ENV_INSTRUMENT = "TRADER_CANDLES_INSTRUMENT_ID"
ENV_PRIVATE = "TRADER_ANALYSIS_PRIVATE_DIR"
SETTINGS = (ENV_MODE, ENV_URL, ENV_KEY, ENV_INSTRUMENT)

FETCH_BUDGET_SECONDS = 8.0  # per upload, from the first request (step E12, 0.3)
REQUEST_TIMEOUT_SECONDS = 4.0  # one request; a timeout is retried once, within the budget
MAX_BARS_PER_UPLOAD = 250_000  # 50 full pages
PAGE = 5000  # the backend's MAX_CANDLES_LIMIT
MAX_RESPONSE_BYTES = 8 << 20
BLOCK = timedelta(days=3)  # 4,320 minutes: one page
MINUTE = timedelta(minutes=1)
EPOCH = datetime(1970, 1, 1)
EARLIEST = datetime(2000, 1, 1)
API = "/api/v1"
PROVIDER = "fxpro"
SYMBOLS = ("XAU/USD", "XAUUSD")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
USER_AGENT = "ai-service-trader-candles"

NAME_EXPORT = "fxpro export"
NAME_NONE = "none"
NAME_BACKEND = "team backend"
NAME_HYBRID = "fxpro export + team backend"


class _Stop(Exception):
    """Fetching stops for the rest of the request; ``reason`` is a short code (no secrets)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _iso(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _block(when: datetime) -> int:
    return (when - EPOCH) // BLOCK


def _block_start(index: int) -> datetime:
    return EPOCH + index * BLOCK


class _Client:
    """One upload's HTTP client: budget, bar cap, one retry on a timeout, then stop for good."""

    def __init__(self, base_url: str, key: str, budget: float, cap: int, timeout: float) -> None:
        parts = urlsplit(base_url.strip())
        if parts.scheme not in ("https", "http") or not parts.hostname:
            raise ValueError("not an http(s) URL")
        if parts.scheme == "http" and parts.hostname not in LOOPBACK:
            raise ValueError("plain http is accepted only for a loopback host")
        if parts.query or parts.fragment or parts.username or parts.password:
            raise ValueError("the base URL may not carry a query, a fragment or credentials")
        self._scheme, self._host, self._port = parts.scheme, parts.hostname, parts.port
        self._prefix = parts.path.rstrip("/") + API
        self.__key = key
        self.budget, self.cap, self.timeout = budget, cap, timeout
        self.requests = 0
        self.bars = 0
        self.stopped: str | None = None
        self.elapsed = 0.0
        self._deadline: float | None = None
        self._started: float | None = None
        self._retried = False
        self._conn: http.client.HTTPConnection | None = None

    def __repr__(self) -> str:  # never the key
        return f"<backend candle client {self._scheme}://{self._host}>"

    def remaining(self) -> float:
        if self._deadline is None:
            return self.budget
        return self._deadline - time.monotonic()

    def _connection(self, timeout: float) -> http.client.HTTPConnection:
        if self._conn is None:
            if self._scheme == "https":
                self._conn = http.client.HTTPSConnection(
                    self._host, self._port, timeout=timeout, context=ssl.create_default_context()
                )
            else:
                self._conn = http.client.HTTPConnection(self._host, self._port, timeout=timeout)
        else:
            self._conn.timeout = timeout
            if self._conn.sock is not None:
                self._conn.sock.settimeout(timeout)
        return self._conn

    def _close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:  # noqa: BLE001 - closing never matters
                pass
            self._conn = None

    def stop(self, reason: str) -> _Stop:
        self.stopped = self.stopped or reason
        self._close()
        if self._started is not None:
            self.elapsed = time.monotonic() - self._started
        return _Stop(self.stopped)

    def get(self, path: str, params: dict) -> object:
        """The parsed JSON of one GET, or _Stop."""
        if self.stopped:
            raise _Stop(self.stopped)
        if self._deadline is None:
            self._started = time.monotonic()
            self._deadline = self._started + self.budget
        target = f"{self._prefix}{path}?{urlencode(params)}"
        headers = {"X-API-Key": self.__key, "Accept": "application/json",
                   "User-Agent": USER_AGENT}  # fmt: skip
        while True:
            left = self.remaining()
            if left <= 0:
                raise self.stop("budget")
            try:
                self.requests += 1
                conn = self._connection(min(left, self.timeout))
                conn.request("GET", target, headers=headers)
                response = conn.getresponse()
                status = response.status
                body = response.read(MAX_RESPONSE_BYTES + 1)
            except TimeoutError:
                self._close()
                if self._retried or self.remaining() <= 0:
                    raise self.stop("timeout" if self.remaining() > 0 else "budget") from None
                self._retried = True
                continue
            except (ssl.SSLError, ssl.CertificateError):
                raise self.stop("tls") from None
            except (OSError, http.client.HTTPException):
                raise self.stop("network") from None
            self.elapsed = time.monotonic() - self._started
            if status != 200:
                raise self.stop(f"http_{status}")
            if len(body) > MAX_RESPONSE_BYTES:
                raise self.stop("malformed")
            try:
                return json.loads(body)
            except ValueError:
                raise self.stop("malformed") from None


def _number(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError
    return float(value)


def _bars(payload: object, start: datetime, end: datetime) -> list[Bar]:
    """The page's bars, checked: ascending whole minutes inside [start, end), sane prices."""
    if not isinstance(payload, dict) or not isinstance(payload.get("candles"), list):
        raise ValueError
    if payload.get("timeframe", "1m") != "1m":
        raise ValueError
    out: list[Bar] = []
    for item in payload["candles"]:
        if not isinstance(item, dict):
            raise ValueError
        seconds = item.get("time")
        if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds % 60:
            raise ValueError
        when = datetime.fromtimestamp(seconds, UTC).replace(tzinfo=None)
        if not start <= when < end or (out and when <= out[-1].time):
            raise ValueError
        o, h, lo, c = (_number(item.get(k)) for k in ("open", "high", "low", "close"))
        if not lo <= min(o, c) <= max(o, c) <= h or lo <= 0:
            raise ValueError
        ticks = item.get("volume", 0)
        ticks = int(_number(ticks)) if ticks is not None else 0
        spread = item.get("spread")
        spread = _number(spread) if spread is not None else 0.0  # null: the no-spread rule
        out.append(Bar(when, o, h, lo, c, max(ticks, 0), 0, max(spread, 0.0)))
    return out


class BackendCandleSource(CandleSource):
    """The backend's closed M1 bars for one request (see the module notes).

    ``floor``: no minute before it is ever requested (the hybrid source's export end)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        settings: dict,
        instrument_id: str | None = None,
        floor: datetime | None = None,
        budget: float | None = None,
        cap: int | None = None,
        timeout: float | None = None,
    ) -> None:
        """``budget``, ``cap`` and ``timeout`` default to the module's constants."""
        super().__init__(settings)
        self._settings = settings
        self._client = _Client(
            base_url,
            api_key,
            FETCH_BUDGET_SECONDS if budget is None else budget,
            MAX_BARS_PER_UPLOAD if cap is None else cap,
            REQUEST_TIMEOUT_SECONDS if timeout is None else timeout,
        )
        self._instrument = instrument_id
        self._instrument_looked_up = False
        self.floor = floor
        self._bounds: tuple[datetime, datetime] | None = None
        self._bounds_known = False
        self._blocks: dict[int, tuple[list[datetime], list[Bar]]] = {}
        self._failed: set[int] = set()  # blocks a read needed and did not get

    def __repr__(self) -> str:
        return "<BackendCandleSource>"

    # --- what the request did (aggregates only) --------------------------------------------

    @property
    def requests(self) -> int:
        return self._client.requests

    @property
    def stopped(self) -> str | None:
        return self._client.stopped

    @property
    def fetch_seconds(self) -> float:
        return self._client.elapsed

    @property
    def bars_fetched(self) -> int:
        return self._client.bars

    # --- instrument and bounds -------------------------------------------------------------

    def _candles_path(self) -> str | None:
        if not self._instrument_looked_up:
            self._instrument_looked_up = True
            if self._instrument is None:
                self._instrument = self._lookup()
        return None if self._instrument is None else (
            f"/market/instruments/{quote(self._instrument, safe='')}/candles")  # fmt: skip

    def _lookup(self) -> str | None:
        """The one instrument that is FxPro's gold, or None (then every bar is missing)."""
        try:
            page = self._client.get(
                "/market/instruments", {"q": "XAU", "source": PROVIDER, "limit": 100}
            )
        except _Stop:
            return None
        items = page.get("items") if isinstance(page, dict) else None
        if not isinstance(items, list):
            self._client.stop("malformed")
            return None
        found = [
            i for i in items
            if isinstance(i, dict) and str(i.get("source", "")).lower() == PROVIDER
            and str(i.get("symbol", "")).upper() in SYMBOLS
        ]  # fmt: skip
        if len(found) != 1:
            log.warning("backend candles: %d gold instruments found, expected 1", len(found))
            return None
        try:
            return str(uuid.UUID(str(found[0].get("id"))))
        except ValueError:
            self._client.stop("malformed")
            return None

    def _one_bar(self, params: dict) -> datetime | None:
        path = self._candles_path()
        if path is None:
            return None
        base = {"timeframe": "1m", "closed_only": "true", "limit": 1}
        payload = self._client.get(path, {**base, **params})
        bars = _bars(payload, EARLIEST, datetime(2100, 1, 1))
        return bars[0].time if bars else None

    def bounds(self) -> tuple[datetime, datetime] | None:
        """(first, last) closed bar the backend has (from ``floor`` if set); None if unknown."""
        if not self._bounds_known:
            self._bounds_known = True
            try:
                first = self._one_bar({"start": _iso(self.floor or EARLIEST)})
                last = self._one_bar({}) if first is not None else None
                if first is not None and last is not None and first <= last:
                    self._bounds = (first, last)
            except _Stop:
                pass
            except ValueError:
                self._client.stop("malformed")
        return self._bounds

    # --- fetching ----------------------------------------------------------------------------

    def _span(self, index: int, bounds) -> tuple[datetime, datetime]:
        """The part of a block that can hold bars: inside the bounds and from the floor."""
        start = max(_block_start(index), bounds[0], self.floor or EARLIEST)
        return start, min(_block_start(index + 1), bounds[1] + MINUTE)

    def _fetch(self, indices: list[int], bounds) -> None:
        """Fetch the missing blocks among ``indices`` (sorted), run by run, until a stop."""
        runs: list[list[int]] = []
        for i in indices:
            if i in self._blocks:
                continue
            start, end = self._span(i, bounds)
            if end <= start:
                self._blocks[i] = ([], [])  # nothing there to fetch
                continue
            if runs and runs[-1][-1] == i - 1:
                runs[-1].append(i)
            else:
                runs.append([i])
        path = self._candles_path()
        for run in runs:
            if path is None or self._client.stopped:
                return
            try:
                self._fetch_run(path, run, bounds)
            except _Stop:
                log.info("backend candles stopped: %s", self._client.stopped)
                return

    def _keep(self, index: int, bars: list[Bar]) -> None:
        self._blocks[index] = ([b.time for b in bars], bars)

    def _fetch_run(self, path: str, run: list[int], bounds) -> None:
        start = self._span(run[0], bounds)[0]
        end = self._span(run[-1], bounds)[1]
        cursor, pending, todo = start, [], list(run)
        while todo:
            if self._client.bars + PAGE > self._client.cap:
                raise self._client.stop("cap")
            params = {"timeframe": "1m", "closed_only": "true", "start": _iso(cursor),
                      "end": _iso(end - MINUTE), "limit": PAGE}  # fmt: skip
            payload = self._client.get(path, params)
            try:
                page = _bars(payload, cursor, end)
            except ValueError:
                raise self._client.stop("malformed") from None
            self._client.bars += len(page)
            pending += page
            done = len(page) < PAGE
            if not done:
                cursor = page[-1].time + MINUTE
                done = cursor >= end
            # keep every block the pagination has passed (all of them once it is done)
            while todo and (done or _block_start(todo[0] + 1) <= cursor):
                limit = _block_start(todo[0] + 1)
                cut = bisect_left([b.time for b in pending], limit)
                self._keep(todo.pop(0), pending[:cut])
                pending = pending[cut:]

    def _read(self, start_utc: datetime, end_utc: datetime) -> list[Bar]:
        bounds = self.bounds()
        if bounds is None or end_utc <= start_utc:
            return []
        indices = list(range(_block(start_utc), _block(end_utc - MINUTE) + 1))
        self._fetch(indices, bounds)
        out: list[Bar] = []
        for i in indices:
            if i not in self._blocks:
                self._failed.add(i)
            times, bars = self._blocks.get(i, ([], []))
            out += bars[bisect_left(times, start_utc) : bisect_left(times, end_utc)]
        return out

    def covers(self, start_utc: datetime, end_utc: datetime) -> bool:
        """Inside the backend's bounds and every touched block fetched completely."""
        bounds = self.bounds()
        if bounds is None or end_utc > bounds[1] + MINUTE:
            return False
        if start_utc < bounds[0]:
            # from the floor, a closed market before the backend's first bar is no gap
            lead = self.floor is not None and start_utc >= self.floor
            if not lead or trading_minutes(start_utc, bounds[0], self._settings) > 0:
                return False
        if end_utc <= start_utc:
            return True
        first, last = _block(max(start_utc, bounds[0])), _block(end_utc - MINUTE)
        if not all(i in self._blocks for i in range(first, last + 1)):
            return False
        # nor may a block the engine read before it (its hourly lookback) have failed: a trade
        # whose window was fetched only in part is not covered
        earliest = _block(start_utc - _lookback())
        return not any(earliest <= i <= last for i in self._failed)


@cache
def _lookback() -> timedelta:
    """How far before a trade the engine reads M1 bars (score config hourly_lookback_days)."""
    from app.trader.engine.config import default_engine_config

    return timedelta(days=default_engine_config().features["hourly_lookback_days"])


class HybridSource(CandleSource):
    """The pinned export up to its last bar (exactly as before), the backend after it."""

    def __init__(self, export: FxProCsvSource, backend: BackendCandleSource, settings: dict):
        super().__init__(settings)
        self._settings = settings
        self.export, self.backend = export, backend
        self.split = export.coverage_end  # the end of the export's last bar
        backend.floor = self.split
        self.clock = export.clock  # the export's offset table describes the source
        self.issues = list(export.issues)

    def __repr__(self) -> str:
        return "<HybridSource>"

    def bounds(self) -> tuple[datetime, datetime] | None:
        mine = self.export.bounds()
        later = self.backend.bounds()
        if mine is None:
            return None
        # the backend extends the export only if it carries on where the export stops (a closed
        # market between them is no gap)
        if later is None or trading_minutes(mine[1] + MINUTE, later[0], self._settings) > 0:
            return mine
        return mine[0], later[1]

    def _read(self, start_utc: datetime, end_utc: datetime) -> list[Bar]:
        split = self.split
        if split is None or end_utc <= split:
            return self.export.get_m1(start_utc, end_utc)
        out = self.export.get_m1(start_utc, split) if start_utc < split else []
        return out + self.backend.get_m1(max(start_utc, split), end_utc)

    def covers(self, start_utc: datetime, end_utc: datetime) -> bool:
        split = self.split
        if split is None or end_utc <= split:
            return self.export.covers(start_utc, end_utc)
        if start_utc < split and not self.export.covers(start_utc, split):
            return False
        return self.backend.covers(max(start_utc, split), end_utc)


# --- selection (the route's sources) ------------------------------------------------------------

_lock = threading.Lock()
_exports: dict[str, FxProCsvSource | None] = {}
_logged: set[str] = set()


def _export(folder: str, settings: dict) -> FxProCsvSource | None:
    """The pinned export, built once per process for a folder (as before E12). A file with
    another hash raises PriceExportError, every time, as before."""
    with _lock:
        if folder not in _exports:
            _exports[folder] = FxProCsvSource.pinned(Path(folder), settings)
        return _exports[folder]


def _fallback(reason: str) -> None:
    if reason not in _logged:
        _logged.add(reason)
        log.warning("trader price source: %s; using the behaviour without it", reason)


def _instrument(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(uuid.UUID(value.strip()))
    except ValueError:
        _fallback(f"{ENV_INSTRUMENT} is not a UUID, so the instrument is looked up")
        return None


def select_candles(settings: dict, environ: Mapping[str, str] | None = None):
    """(candle source or None, source name) for one request. See the module notes for the
    precedence."""
    env = os.environ if environ is None else environ
    folder = env.get(ENV_PRIVATE)
    mode = (env.get(ENV_MODE) or "").strip().lower()

    def before_e12():
        candles = _export(folder, settings) if folder else None
        return candles, NAME_EXPORT if candles is not None else NAME_NONE

    if not mode:
        return before_e12()
    if mode not in ("backend", "hybrid"):
        _fallback(f"{ENV_MODE} must be 'backend' or 'hybrid'")
        return before_e12()
    url, key = env.get(ENV_URL) or "", env.get(ENV_KEY) or ""
    if not url.strip() or not key.strip():
        _fallback(f"{ENV_MODE}={mode} needs {ENV_URL} and {ENV_KEY}")
        return before_e12()
    export = None
    if mode == "hybrid":
        export = _export(folder, settings) if folder else None
        if export is None or export.coverage_end is None:
            _fallback(f"{ENV_MODE}=hybrid needs the pinned export in {ENV_PRIVATE}")
            return before_e12()
    try:
        backend = BackendCandleSource(
            url, key.strip(), settings, _instrument(env.get(ENV_INSTRUMENT))
        )
    except ValueError as error:
        _fallback(f"{ENV_URL} is not usable ({error})")
        return before_e12()
    if export is None:
        return backend, NAME_BACKEND
    return HybridSource(export, backend, settings), NAME_HYBRID


@cache
def _calendar():
    from app.trader.news import load_calendar

    return load_calendar()


def request_sources(settings: dict, environ: Mapping[str, str] | None = None):
    """The route's ``Sources`` for one request: the shipped calendar (loaded once) and the
    selected candles (a new backend source each time; the export is built once)."""
    from app.trader.analysis import Sources

    candles, name = select_candles(settings, environ)
    return Sources(candles, _calendar(), name)
