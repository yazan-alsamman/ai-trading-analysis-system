"""The platform's own reading of the chart a user uploaded (docs/chart-analysis.md, "engine").

The vision model is good at reading *what* the screenshot shows (symbol, timeframe, the price
axis) and bad at exact prices. So when the screenshot is of an instrument the platform has real
candles for, the numbers come from those candles instead of the model:

1. ``match_instrument``: the model's (or the user's) symbol and timeframe are matched to an
   active instrument and one of the stored timeframes (``30m`` is read as ``15m``, ``2h`` as
   ``1h`` and so on: the nearest stored one below).
2. The latest ``LOOKBACK`` closed-or-forming bars are read. They are used only when they are
   *the same chart*: fresh (the last bar is at most ``MAX_AGE`` old) and, when the model read
   the price axis, the last close lies inside the visible price range (with a margin). A
   screenshot of an old chart, another broker far away in price, or demo candles fail this, and
   the model's own reading is kept (``levels_source = "model"``).
3. ``compute_levels``: trend from EMA 20/50, ATR 14, and support / resistance from swing pivots
   (a high or low that is the extreme of ``PIVOT`` bars on each side), merged when closer than
   ``MERGE_ATR`` x ATR and ranked by touches; the nearest three on each side of the last close.
4. The idea is an open rule-based setup of the platform's engines for that instrument when
   there is one (an AI-engine setup, else a TRIAD setup if this user may read TRIAD). Otherwise
   it is ``wait`` with a zone to watch: the nearest support band in an uptrend, the nearest
   resistance band in a downtrend, the nearest of the two sideways.

Nothing here is a validated model: setups are labelled "rule-based" and the result keeps the
disclaimer. ai-service is only read through the stored setups, never changed.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.ai import AISetup
from app.models.candle import Timeframe
from app.models.instrument import Instrument
from app.models.user import User, UserRole
from app.services import market_service, triad_service
from app.vision.schemas import ChartAnalysis, EngineInfo, Idea, ModelReading

LOOKBACK = 300
MIN_BARS = 60
PIVOT = 3
MERGE_ATR = 0.35
ZONE_ATR = 0.25
MAX_LEVELS = 3
AXIS_MARGIN = 0.15  # of the visible range, on each side
SOURCE_ORDER = ("fxpro", "binance", "twelvedata")  # real feeds first
AI_OPEN_STATES = ("ARMED", "ACTIVE")
MINUTES = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}
# a weekend (gold) plus a margin: older than this, the stored chart is not the screenshot's
MAX_AGE = {"1m": 3, "5m": 3, "15m": 3, "1h": 4, "4h": 5, "1d": 7}  # days

TEXT = {
    "en": {
        "source": "Levels from the platform's engine on real {symbol} {tf} candles ({bars} bars, "
        "last close {close}).",
        "trend": "Trend by EMA 20/50: {trend}.",
        "levels": "Support and resistance are the most-touched swing lows and highs, merged within "
        "{merge} ATR (ATR 14 = {atr}).",
        "ai_setup": "An open rule-based setup of the platform's AI engine ({profile}): {side} at "
        "{entry}. Rule-based, not validated: not a recommendation.",
        "triad": "An open TRIAD setup ({brain}, demo forward test): {side} near {entry}. "
        "Advisory only, not a recommendation.",
        "watch": "No open engine setup: the zone to watch is the {kind} band {low} - {high}.",
        "trend_names": {"up": "up", "down": "down", "sideways": "sideways"},
        "kinds": {"support": "nearest support", "resistance": "nearest resistance"},
    },
    "ar": {
        "source": "المستويات من محرّك المنصة على شموع {symbol} {tf} الحقيقية ({bars} شمعة، آخر "
        "إغلاق {close}).",
        "trend": "الاتجاه حسب المتوسطين EMA 20/50: {trend}.",
        "levels": "الدعم والمقاومة هما أكثر القيعان والقمم تكراراً، مدموجة ضمن {merge} من ATR "
        "(ATR 14 = {atr}).",
        "ai_setup": "إعداد مفتوح قائم على قواعد من محرّك المنصة ({profile}): {side} عند {entry}. "
        "قائم على قواعد وغير مُختبَر: ليس توصية.",
        "triad": "إعداد TRIAD مفتوح ({brain}، اختبار على حساب تجريبي): {side} قرب {entry}. "
        "استرشادي فقط وليس توصية.",
        "watch": "لا يوجد إعداد مفتوح في المحرّك: منطقة المراقبة هي نطاق {kind} {low} - {high}.",
        "trend_names": {"up": "صاعد", "down": "هابط", "sideways": "عرضي"},
        "kinds": {"support": "أقرب دعم", "resistance": "أقرب مقاومة"},
    },
}
SIDES = {"en": {"buy": "buy", "sell": "sell"}, "ar": {"buy": "شراء", "sell": "بيع"}}


# --- matching -----------------------------------------------------------------------------------


def normalize_symbol(text: str | None) -> str | None:
    """'XAU/USD', 'xauusd.r', 'OANDA:XAUUSD', 'XAUUSDm' -> 'XAUUSD'; None when nothing usable."""
    if not text:
        return None
    s = text.strip().upper()
    s = s.split(":")[-1]  # exchange prefixes
    s = re.split(r"[\s,·|]", s)[0]
    s = re.sub(r"[^A-Z0-9]", "", s)
    s = re.sub(r"(M|PRO|ECN|RAW|R|I|C|X)$", "", s) if len(s) > 6 else s  # broker suffixes
    return s or None


_TF = re.compile(r"^(?:([MHDW])(\d*)|(\d+)\s*([MHDW]|MIN|MINS|MINUTES?|HOURS?|DAYS?)?)$")


def normalize_timeframe(text: str | None) -> Timeframe | None:
    """'M5', '5m', '5', 'H1', '1H', '30m', 'D', 'W' -> the nearest stored timeframe at or below."""
    if not text:
        return None
    m = _TF.match(text.strip().upper().replace(" ", ""))
    if not m:
        return None
    if m.group(1):
        unit, count = m.group(1), int(m.group(2) or 1)
    else:
        count, unit = int(m.group(3)), (m.group(4) or "M")[0]
    # 'M' is read as minutes: on a chart '1M' is one minute far more often than one month
    minutes = count * {"M": 1, "H": 60, "D": 1440, "W": 10080}[unit]
    best = None
    for tf, size in MINUTES.items():
        if size <= minutes:
            best = tf
    return Timeframe(best) if best else None


async def match_instrument(session: AsyncSession, symbols: list[str | None]) -> list[Instrument]:
    """Active instruments whose symbol matches one of ``symbols``, real feeds first."""
    wanted = [s for s in (normalize_symbol(x) for x in symbols) if s]
    if not wanted:
        return []
    rows = (await session.scalars(select(Instrument).where(Instrument.is_active.is_(True)))).all()
    found = [i for i in rows if i.symbol.replace("/", "").upper() in wanted]
    rank = {s: n for n, s in enumerate(SOURCE_ORDER)}
    return sorted(found, key=lambda i: (rank.get(i.source, len(rank)), i.source))


# --- the levels ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Bars:
    high: list[float]
    low: list[float]
    close: list[float]


def ema(values: list[float], length: int) -> list[float]:
    k = 2 / (length + 1)
    out, prev = [], values[0]
    for v in values:
        prev = v * k + prev * (1 - k)
        out.append(prev)
    return out


def atr(bars: Bars, length: int = 14) -> float:
    trs = [bars.high[0] - bars.low[0]]
    for i in range(1, len(bars.close)):
        prev = bars.close[i - 1]
        trs.append(
            max(bars.high[i] - bars.low[i], abs(bars.high[i] - prev), abs(bars.low[i] - prev))
        )
    value = sum(trs[:length]) / min(length, len(trs))
    for tr in trs[length:]:  # Wilder
        value = (value * (length - 1) + tr) / length
    return value


def trend_of(
    close: list[float], atr_value: float
) -> tuple[Literal["up", "down", "sideways"], float]:
    fast, slow = ema(close, 20), ema(close, 50)
    gap = (fast[-1] - slow[-1]) / atr_value if atr_value > 0 else 0.0
    # the slow EMA's move over the last 50 bars, in ATRs: a swing inside a range moves it little
    back = min(50, len(slow) - 1)
    slope = (slow[-1] - slow[-1 - back]) / atr_value if atr_value > 0 and back > 0 else 0.0
    strength = max(0.0, min(1.0, abs(slope) / 10))
    if gap > 0.3 and slope > 2:
        return "up", strength
    if gap < -0.3 and slope < -2:
        return "down", strength
    return "sideways", min(strength, 0.3)


def pivots(bars: Bars, k: int = PIVOT) -> tuple[list[float], list[float]]:
    """(swing highs, swing lows): bars that are the extreme of k bars on each side."""
    highs, lows = [], []
    n = len(bars.close)
    for i in range(k, n - k):
        window_h = bars.high[i - k : i + k + 1]
        window_l = bars.low[i - k : i + k + 1]
        if bars.high[i] == max(window_h):
            highs.append(bars.high[i])
        if bars.low[i] == min(window_l):
            lows.append(bars.low[i])
    return highs, lows


def cluster(prices: list[float], width: float) -> list[tuple[float, int]]:
    """(level, touches), prices merged while within ``width`` of the running mean."""
    groups: list[list[float]] = []
    for p in sorted(prices):
        if groups and p - sum(groups[-1]) / len(groups[-1]) <= width:
            groups[-1].append(p)
        else:
            groups.append([p])
    return [(sum(g) / len(g), len(g)) for g in groups]


@dataclass
class Levels:
    last_close: float
    atr: float
    trend: Literal["up", "down", "sideways"]
    trend_strength: float
    support: list[float]
    resistance: list[float]


def compute_levels(bars: Bars, precision: int = 2) -> Levels:
    last = bars.close[-1]
    a = atr(bars)
    trend, strength = trend_of(bars.close, a)
    highs, lows = pivots(bars)
    # the extremes of the window count too: the highest high and lowest low are levels
    highs.append(max(bars.high))
    lows.append(min(bars.low))
    levels = cluster(highs + lows, MERGE_ATR * a)
    above = sorted((lv for lv in levels if lv[0] > last), key=lambda lv: lv[0])
    below = sorted((lv for lv in levels if lv[0] < last), key=lambda lv: -lv[0])

    def pick(side: list[tuple[float, int]]) -> list[float]:
        # the nearest level, then the nearest ones touched at least twice
        chosen = side[:1] + [lv for lv in side[1:] if lv[1] >= 2]
        return [round(lv[0], precision) for lv in chosen[:MAX_LEVELS]]

    return Levels(last, a, trend, round(strength, 2), pick(below), pick(above))


def zone_to_watch(levels: Levels) -> tuple[Literal["support", "resistance"], float, float] | None:
    s = levels.support[0] if levels.support else None
    r = levels.resistance[0] if levels.resistance else None
    if levels.trend == "up" and s is not None:
        kind, centre = "support", s
    elif levels.trend == "down" and r is not None:
        kind, centre = "resistance", r
    elif s is not None and (r is None or levels.last_close - s <= r - levels.last_close):
        kind, centre = "support", s
    elif r is not None:
        kind, centre = "resistance", r
    else:
        return None
    half = ZONE_ATR * levels.atr
    return kind, centre - half, centre + half


# --- the reading --------------------------------------------------------------------------------


@dataclass
class EngineReading:
    instrument: Instrument
    timeframe: Timeframe
    bars: int
    as_of: datetime
    levels: Levels
    idea: dict[str, Any]
    setup_source: Literal["ai_setup", "triad", "levels"]
    setup_id: str | None
    reasoning: list[str] = field(default_factory=list)


def _fits_axis(close: float, axis: list[Any]) -> bool:
    if len(axis) < 2:
        return True  # nothing to compare: freshness alone decides
    prices = [t.price for t in axis]
    lo, hi = min(prices), max(prices)
    margin = (hi - lo) * AXIS_MARGIN
    return lo - margin <= close <= hi + margin


async def _ai_setup(session: AsyncSession, instrument: Instrument) -> AISetup | None:
    return await session.scalar(
        select(AISetup)
        .where(AISetup.instrument_id == instrument.id, AISetup.state.in_(AI_OPEN_STATES))
        .order_by(AISetup.updated_at.desc())
        .limit(1)
    )


async def _triad(session: AsyncSession, user: User, instrument: Instrument) -> dict | None:
    if user.role != UserRole.admin and not get_settings().triad_reads_for_all_users:
        return None
    symbol = instrument.symbol.replace("/", "")
    items, _ = await triad_service.open_setups(
        session, brain=None, symbol=symbol, limit=5, offset=0
    )
    for item in items:
        if not item.get("expired") and item.get("signal"):
            return item
    return None


def _num(value: Any) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0 else None


async def read(
    session: AsyncSession,
    user: User,
    *,
    symbols: list[str | None],
    timeframes: list[str | None],
    price_axis: list[Any],
    language: str,
    now: datetime | None = None,
) -> EngineReading | None:
    """The engine's reading, or None when the screenshot is not a chart the platform has."""
    tf = next((t for t in (normalize_timeframe(x) for x in timeframes) if t), None)
    if tf is None:
        return None
    now = now or datetime.now(UTC)
    for instrument in await match_instrument(session, symbols):
        candles = await market_service.get_candles(session, instrument.id, tf, limit=LOOKBACK)
        if len(candles) < MIN_BARS:
            continue
        if now - candles[-1].ts > timedelta(days=MAX_AGE[tf.value]):
            continue
        if not _fits_axis(candles[-1].close, price_axis):
            continue
        bars = Bars([c.high for c in candles], [c.low for c in candles], [c.close for c in candles])
        precision = instrument.price_precision if instrument.price_precision is not None else 2
        levels = compute_levels(bars, precision)
        return await _reading(session, user, instrument, tf, candles, levels, precision, language)
    return None


async def _reading(session, user, instrument, tf, candles, levels, precision, language):
    t = TEXT[language]
    fmt = lambda v: f"{v:,.{precision}f}"  # noqa: E731
    reasoning = [
        t["source"].format(
            symbol=instrument.symbol, tf=tf.value, bars=len(candles), close=fmt(levels.last_close)
        ),
        t["trend"].format(trend=t["trend_names"][levels.trend]),
        t["levels"].format(merge=MERGE_ATR, atr=fmt(levels.atr)),
    ]
    idea: dict[str, Any] = {"action": "wait", "confidence": 0.0}
    source: Literal["ai_setup", "triad", "levels"] = "levels"
    setup_id = None
    ai = await _ai_setup(session, instrument)
    triad = None if ai else await _triad(session, user, instrument)
    if ai is not None and _num(ai.entry):
        idea = {
            "action": ai.direction,
            "confidence": 0.0,
            "entry": ai.entry,
            "stop_loss": ai.sl,
            "take_profit": ai.tp,
        }
        half = ZONE_ATR * levels.atr
        idea["entry_low"], idea["entry_high"] = ai.entry - half, ai.entry + half
        source, setup_id = "ai_setup", ai.setup_id
        reasoning.append(
            t["ai_setup"].format(
                profile=ai.profile, side=SIDES[language][ai.direction], entry=fmt(ai.entry)
            )
        )
    elif triad is not None:
        signal = triad.get("signal") or {}
        side = signal.get("side")
        entry = _num((triad.get("opened") or {}).get("entry_price")) or _num(
            signal.get("ref_price")
        )
        dist = _num(signal.get("sl_dist"))
        if side in ("buy", "sell") and entry:
            stop = None if dist is None else (entry - dist if side == "buy" else entry + dist)
            half = ZONE_ATR * levels.atr
            idea = {
                "action": side,
                "confidence": 0.0,
                "entry": entry,
                "entry_low": entry - half,
                "entry_high": entry + half,
                "stop_loss": stop,
            }
            source, setup_id = "triad", triad.get("setup_id")
            reasoning.append(
                t["triad"].format(
                    brain=triad.get("brain"), side=SIDES[language][side], entry=fmt(entry)
                )
            )
    if source == "levels":
        zone = zone_to_watch(levels)
        if zone is not None:
            kind, low, high = zone
            idea["entry_low"], idea["entry_high"] = low, high
            reasoning.append(t["watch"].format(kind=t["kinds"][kind], low=fmt(low), high=fmt(high)))
    for key in ("entry", "entry_low", "entry_high", "stop_loss", "take_profit"):
        if idea.get(key) is not None:
            idea[key] = round(float(idea[key]), precision)
    return EngineReading(
        instrument=instrument,
        timeframe=tf,
        bars=len(candles),
        as_of=candles[-1].ts,
        levels=levels,
        idea=idea,
        setup_source=source,
        setup_id=setup_id,
        reasoning=reasoning,
    )


def apply(analysis: ChartAnalysis, reading: EngineReading) -> ChartAnalysis:
    """The analysis with the engine's trend, levels and idea; the model's own kept aside."""
    kept = ModelReading(
        trend=analysis.trend,
        trend_strength=analysis.trend_strength,
        support_levels=analysis.support_levels,
        resistance_levels=analysis.resistance_levels,
        idea=analysis.idea,
        summary=analysis.summary,
    )
    lv = reading.levels
    info = EngineInfo(
        instrument_id=reading.instrument.id,
        symbol=reading.instrument.symbol,
        source=reading.instrument.source,
        timeframe=reading.timeframe.value,
        bars=reading.bars,
        as_of=reading.as_of,
        last_close=lv.last_close,
        atr=round(lv.atr, 6),
        setup_source=reading.setup_source,
        setup_id=reading.setup_id,
    )
    idea = Idea(**{k: v for k, v in reading.idea.items() if k != "confidence"}, confidence=None)
    return analysis.model_copy(
        update={
            "trend": lv.trend,
            "trend_strength": lv.trend_strength,
            "support_levels": lv.support,
            "resistance_levels": lv.resistance,
            "idea": idea,
            # the engine's own words lead; the model's summary stays in model_reading
            "summary": " ".join(reading.reasoning[:2]),
            "reasoning": [*reading.reasoning[2:], *analysis.reasoning],
            "levels_source": "engine",
            "engine": info,
            "model_reading": kept,
        }
    )
