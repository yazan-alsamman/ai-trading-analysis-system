"""TRIAD explain (contract ``triad-explain/0.1``, ai-service/triad/docs/TRIAD_EXPLAIN.md).

After a gold chart screenshot has been matched to one of our own candles (vision/engine.py), the
backend asks TRIAD's ``POST /explain`` on the VPS for the engine's reading of that chart: its
verdict on the last candle, the signals and near misses in the range with their SHAP factors,
and its context (levels, volatility, next release). Every number comes from TRIAD; the vision
model only identified the chart.

Rules (agreed with Fadi, 2026-12-02):
- send only after our alignment succeeded, with our candle (``open_utc`` + OHLC);
- one request per analysis, at most ``TRIAD_EXPLAIN_PER_MINUTE`` a minute, 20 s timeout;
- any error or timeout: the analysis keeps our own levels engine and says why (``triad_skipped``);
- ``conditions`` (TRIAD's trigger rules near price) are hidden on ``NO_TRADE`` (Yazan's
  decision); they stay in the stored response for review;
- every call is stored in ``triad_explain`` with the analysis' id, deleted with it.

Advisory only: TRIAD is a demo / forward test. Nothing here places or suggests an order."""

import logging
import ssl
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field
from redis.asyncio import Redis

from app.core.config import get_settings
from app.models.triad import TriadExplain
from app.services import triad_text

logger = logging.getLogger(__name__)

SCHEMA = "triad-explain/0.1"
# our timeframes → TRIAD's; 1d is outside the contract (§2)
TIMEFRAMES = {"1m": "M1", "5m": "M5", "15m": "M15", "30m": "M30", "1h": "H1", "4h": "H4"}
STEP_MINUTES = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240}
# longest range TRIAD takes (§2): start → end of the last candle
MAX_RANGE = {"M1": timedelta(hours=6), "M5": timedelta(hours=24)}
DEFAULT_MAX_RANGE = timedelta(days=3)
GOLD = {"XAU/USD", "XAUUSD", "GOLD"}
RATE_KEY = "triad:explain:minute:"
MAX_SIGNALS = 6
MAX_NEAR_MISSES = 3
MAX_FACTORS = 5
MAX_LEVELS = 6

Skip = Literal[
    "off",
    "not_gold",
    "unsupported_timeframe",
    "not_aligned",
    "busy",
    "timeout",
    "unavailable",
    "no_bars",
    "alignment_failed",
    "rejected",
    "bad_response",
]


# --- what the analysis shows -------------------------------------------------------------------


class TriadFactorView(BaseModel):
    feature: str
    meaning: str | None = None
    meaning_ar: str | None = None
    value: Any = None
    shap: float
    effect: Literal["for", "against"]


class TriadSignalView(BaseModel):
    brain: str
    time_ny: str | None = None
    side: Literal["buy", "sell"] | None = None
    book: str | None = None
    score: float | None = None
    threshold: float | None = None
    factors: list[TriadFactorView] = Field(default_factory=list)


class TriadNearMissView(BaseModel):
    brain: str
    time_ny: str | None = None
    side: Literal["buy", "sell"] | None = None
    score: float | None = None
    threshold: float | None = None
    gap: float | None = None
    factors: list[TriadFactorView] = Field(default_factory=list)


class TriadLevelView(BaseModel):
    name: str
    code: str | None = None  # TRIAD's short id (pdh, asl, h4l, ...), the chart label
    price: float
    where: Literal["above", "below", "at"] | None = None
    distance_usd: float | None = None


class TriadConditionView(BaseModel):
    text: str  # TRIAD's "if"
    side: Literal["buy", "sell"] | None = None
    price: float | None = None  # the level whose close-through triggers it (drawn on SIGNAL)
    status: str | None = None


class TriadExplainView(BaseModel):
    """TRIAD's own reading of the chart (triad-explain/0.1), trimmed for display. A demo /
    forward test: a description of the engine, never an entry suggestion."""

    label: str = "demo / forward test"
    disclaimer: str
    verdict: Literal["SIGNAL", "NO_TRADE"]
    candle_utc: datetime
    timeframe: str
    signals_now: list[TriadSignalView] = Field(default_factory=list)
    price: float | None = None
    session: str | None = None
    levels: list[TriadLevelView] = Field(default_factory=list)
    next_release: str | None = None
    range_signals: list[TriadSignalView] = Field(default_factory=list)
    near_misses: list[TriadNearMissView] = Field(default_factory=list)
    conditions: list[TriadConditionView] = Field(
        default_factory=list,
        description="TRIAD's trigger rules near price; only with a SIGNAL (hidden on NO_TRADE)",
    )
    latency_ms: int | None = None
    text: str | None = Field(
        None, description="A short plain-text explanation (the language model, else a template)"
    )
    text_source: Literal["llm", "template"] | None = None


# --- request ---------------------------------------------------------------------------------


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def configured() -> bool:
    s = get_settings()
    return bool(s.triad_explain_url.strip() and s.triad_explain_key.get_secret_value())


def build_request(
    analysis_id: uuid.UUID,
    symbol: str,
    timeframe: str,
    candle: Any,
    language: str,
) -> dict[str, Any] | Skip:
    """The request body (§2), or why none is sent. ``candle`` is OUR bar that matched the
    screenshot's last candle (``ts`` = open time in UTC, ``open/high/low/close``)."""
    if symbol.upper().replace(" ", "") not in GOLD:
        return "not_gold"
    tf = TIMEFRAMES.get(timeframe)
    if tf is None:
        return "unsupported_timeframe"
    if candle is None:
        return "not_aligned"
    open_utc: datetime = candle.ts.astimezone(UTC)
    end = open_utc + timedelta(minutes=STEP_MINUTES[tf])
    start = end - MAX_RANGE.get(tf, DEFAULT_MAX_RANGE)
    return {
        "schema": SCHEMA,
        "chart_analysis_id": str(analysis_id),
        "symbol": "XAUUSD",
        "timeframe": tf,
        "last_candle": {
            "open_utc": _iso(open_utc),
            "open": float(candle.open),
            "high": float(candle.high),
            "low": float(candle.low),
            "close": float(candle.close),
        },
        "range_start_utc": _iso(start),
        "lang": "ar" if language == "ar" else "en",
    }


# --- the call --------------------------------------------------------------------------------


async def _take_slot(redis: Redis) -> bool:
    """At most TRIAD_EXPLAIN_PER_MINUTE calls a minute from this server (§1)."""
    key = f"{RATE_KEY}{int(time.time() // 60)}"
    try:
        used = await redis.incr(key)
        if used == 1:
            await redis.expire(key, 90)
    except Exception:  # noqa: BLE001 - no Redis: let the call through, TRIAD answers 429 anyway
        logger.warning("triad explain: the rate counter is unavailable", exc_info=True)
        return True
    return used <= get_settings().triad_explain_per_minute


ERRORS: dict[str, Skip] = {
    "no_bars": "no_bars",
    "alignment_failed": "alignment_failed",
    "busy": "busy",
}


def tls_context() -> ssl.SSLContext:
    """Certificate checks for the VPS: with TRIAD_EXPLAIN_CA_FILE, that certificate is the only
    one trusted (TRIAD's is self-signed, CA:TRUE, IP SAN), so any other server fails the
    handshake. Hostname (IP) checks stay on."""
    ca = get_settings().triad_explain_ca_file
    return ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()


async def call(
    body: dict[str, Any], *, transport: httpx.AsyncBaseTransport | None = None
) -> tuple[int | None, dict[str, Any] | None, Skip | None, int]:
    """POST /explain. Returns (http status, json body, skip reason on failure, latency ms)."""
    s = get_settings()
    url = s.triad_explain_url.rstrip("/") + "/explain"
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(
            timeout=s.triad_explain_timeout_seconds, transport=transport, verify=tls_context()
        ) as client:
            res = await client.post(
                url, json=body, headers={"X-API-Key": s.triad_explain_key.get_secret_value()}
            )
    except httpx.TimeoutException:
        return None, None, "timeout", int((time.monotonic() - started) * 1000)
    except httpx.HTTPError:
        logger.warning("triad explain: the VPS did not answer", exc_info=True)
        return None, None, "unavailable", int((time.monotonic() - started) * 1000)
    except OSError:  # TRIAD_EXPLAIN_CA_FILE missing or unreadable
        logger.error("triad explain: cannot load TRIAD_EXPLAIN_CA_FILE", exc_info=True)
        return None, None, "unavailable", int((time.monotonic() - started) * 1000)
    latency = int((time.monotonic() - started) * 1000)
    try:
        payload = res.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        payload = None
    if res.status_code == 200:
        return 200, payload, None if payload else "bad_response", latency
    if res.status_code == 401:
        logger.error("triad explain: the VPS refused our key (401); check TRIAD_EXPLAIN_KEY")
    code = str((payload or {}).get("error") or "")
    if res.status_code == 429:
        return 429, payload, "busy", latency
    if res.status_code >= 500:
        return res.status_code, payload, "unavailable", latency
    return res.status_code, payload, ERRORS.get(code, "rejected"), latency


# --- reading the answer ------------------------------------------------------------------------


def _side(value: Any) -> Literal["buy", "sell"] | None:
    return value if value in ("buy", "sell") else None


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _factors(raw: Any) -> list[TriadFactorView]:
    out = []
    for f in raw if isinstance(raw, list) else []:
        if not isinstance(f, dict) or _num(f.get("shap")) is None or not f.get("feature"):
            continue
        shap = float(f["shap"])
        out.append(
            TriadFactorView(
                feature=str(f["feature"]),
                meaning=f.get("meaning"),
                meaning_ar=f.get("meaning_ar"),
                value=f.get("value_text", f.get("value")),
                shap=shap,
                effect="against" if shap < 0 else "for",
            )
        )
    out.sort(key=lambda f: abs(f.shap), reverse=True)
    return out[:MAX_FACTORS]


def _signal(brain: str, raw: dict[str, Any]) -> TriadSignalView:
    return TriadSignalView(
        brain=str(raw.get("brain") or brain),
        time_ny=raw.get("time_ny"),
        side=_side(raw.get("side")),
        book=raw.get("book"),
        score=_num(raw.get("score")),
        threshold=_num(raw.get("threshold")),
        factors=_factors(raw.get("top") or raw.get("factors")),
    )


def view(response: dict[str, Any], candle_utc: datetime, timeframe: str) -> TriadExplainView:
    """What the analysis shows from TRIAD's answer (§3). On NO_TRADE the trigger conditions are
    left out: the site shows only that there is no trade."""
    verdict = "SIGNAL" if response.get("verdict") == "SIGNAL" else "NO_TRADE"
    context = response.get("context") if isinstance(response.get("context"), dict) else {}
    disclaimer = response.get("disclaimer") or {}
    lang_text = disclaimer if isinstance(disclaimer, dict) else {}
    levels = []
    for lv in context.get("levels") or []:
        if isinstance(lv, dict) and _num(lv.get("price")) is not None:
            where = lv.get("where") if lv.get("where") in ("above", "below", "at") else None
            levels.append(
                TriadLevelView(
                    name=str(lv.get("name") or lv.get("level") or "level"),
                    code=str(lv["level"]) if lv.get("level") else None,
                    price=float(lv["price"]),
                    where=where,
                    distance_usd=_num(lv.get("distance_usd")),
                )
            )
    release = context.get("next_usd_high_impact")
    next_release = None
    if isinstance(release, dict) and release.get("utc"):
        events = ", ".join(str(e) for e in release.get("events") or [])
        next_release = f"{release['utc']} {events}".strip()
    range_signals: list[TriadSignalView] = []
    near: list[TriadNearMissView] = []
    brains = (response.get("range") or {}).get("brains") or {}
    for brain, block in brains.items() if isinstance(brains, dict) else []:
        if not isinstance(block, dict):
            continue
        for sig in block.get("signals") or []:
            if isinstance(sig, dict):
                range_signals.append(_signal(brain, sig))
        for miss in (block.get("near_misses") or [])[:MAX_NEAR_MISSES]:
            if isinstance(miss, dict):
                near.append(
                    TriadNearMissView(
                        brain=brain,
                        time_ny=miss.get("time_ny"),
                        side=_side(miss.get("side")),
                        score=_num(miss.get("score")),
                        threshold=_num(miss.get("threshold")),
                        gap=_num(miss.get("gap")),
                        factors=_factors(miss.get("top") or miss.get("factors")),
                    )
                )
    conditions = []
    if verdict == "SIGNAL":
        for c in response.get("conditions") or []:
            if isinstance(c, dict) and c.get("if"):
                conditions.append(
                    TriadConditionView(text=str(c["if"]), side=_side(c.get("side")),
                                       price=_num(c.get("level_price")), status=c.get("status"))
                )  # fmt: skip
    now_raw = response.get("signals_now") or []
    latency = response.get("latency_ms")
    return TriadExplainView(
        disclaimer=str(lang_text.get("en") or "TRIAD is a demo / forward test, not advice."),
        verdict=verdict,
        candle_utc=candle_utc,
        timeframe=timeframe,
        signals_now=[_signal(str(s.get("brain") or ""), s) for s in now_raw if isinstance(s, dict)],
        price=_num(context.get("price")),
        session=context.get("session"),
        levels=levels[:MAX_LEVELS],
        next_release=next_release,
        range_signals=range_signals[-MAX_SIGNALS:],
        near_misses=near,
        conditions=conditions,
        latency_ms=latency if isinstance(latency, int) else None,
    )


def localized_disclaimer(response: dict[str, Any] | None, language: str) -> str | None:
    disclaimer = (response or {}).get("disclaimer")
    if isinstance(disclaimer, dict):
        return disclaimer.get(language) or disclaimer.get("en")
    return None


# --- the whole step ----------------------------------------------------------------------------


async def explain(
    redis: Redis,
    *,
    analysis_id: uuid.UUID,
    symbol: str,
    timeframe: str,
    candle: Any,
    language: str,
    extraction: dict[str, Any] | None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[TriadExplainView | None, Skip | None, TriadExplain | None]:
    """Ask TRIAD for its reading of an aligned gold chart. Returns the view (or None), why it is
    missing, and the row to store with the analysis (None when nothing was sent)."""
    if not configured():
        return None, "off", None
    body = build_request(analysis_id, symbol, timeframe, candle, language)
    if isinstance(body, str):
        return None, body, None
    candle_utc = candle.ts.astimezone(UTC)
    if not await _take_slot(redis):
        return None, "busy", None
    http_status, payload, skip, latency = await call(body, transport=transport)
    row = TriadExplain(
        chart_analysis_id=analysis_id,
        extraction=extraction,
        request=body,
        response=payload,
        http_status=http_status,
        error=skip,
        verdict=(payload or {}).get("verdict") if skip is None else None,
        candle_utc=candle_utc,
        latency_ms=latency,
    )
    logger.info(
        "triad explain tf=%s status=%s skip=%s latency_ms=%d",
        body["timeframe"], http_status, skip, latency,
    )  # fmt: skip
    if skip is not None or payload is None:
        return None, skip or "bad_response", row
    try:
        shown = view(payload, candle_utc, body["timeframe"])
    except Exception:  # noqa: BLE001 - a malformed answer falls back like an error
        logger.warning("triad explain: the answer could not be read", exc_info=True)
        row.error = "bad_response"
        return None, "bad_response", row
    text = localized_disclaimer(payload, language)
    if text:
        shown.disclaimer = text
    shown.text, shown.text_source = await triad_text.write(shown, language)
    return shown, None, row
