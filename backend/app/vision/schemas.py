"""The chart analysis result (Y14, docs/chart-analysis.md).

``ModelChartAnalysis`` is what Gemini must return (``response_schema``): plain types, so the
schema stays inside what structured output supports. ``finalize`` turns it into the stored
``ChartAnalysis``:

- confidences and the trend strength are clamped to 0..1;
- support and resistance keep only positive, finite numbers;
- the idea's prices must be on the right side (buy: stop < entry < target; sell: target <
  entry < stop). If they are not, the prices are dropped with a warning, and the rest of the
  result is kept;
- the idea's entry zone (``entry_low`` .. ``entry_high``, the price area the model reads as the
  place to enter) must be a real range that holds the entry (when there is one) and stays on the
  right side of the stop and the target. Otherwise only the zone is dropped, with a warning.
  For ``wait`` it is the zone to watch, kept when low < high;
- ``risk_reward`` is computed by code from the kept prices, never taken from the model;
- ``price_axis`` (labelled axis values with their height in the image, so the web app can draw
  the levels on the uploaded image) is kept only when it is usable: at least two ticks with
  0 <= y <= 1, distinct prices, a higher price always higher in the image, and the ticks at least
  10% of the image height apart. Otherwise it is emptied;
- ``last_candle`` (the OHLC of the newest candle, the key the engine aligns on) is kept only
  when it is a real bar;
- ``is_chart = false`` empties every other field;
- the disclaimer is added by code, in the requested language, never by the model.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.services.triad_explain import TriadExplainView

Language = Literal["ar", "en"]

DISCLAIMERS: dict[str, str] = {
    "ar": "هذا التحليل آلي ولأغراض تعليمية فقط، وليس نصيحة مالية. قرار التداول ومخاطره عليك وحدك.",
    "en": "This is an automated analysis for educational purposes only, not financial advice. "
    "Trading decisions and their risks are yours alone.",
}

WARNINGS: dict[str, dict[str, str]] = {
    "ar": {
        "prices_dropped": "أُزيلت أسعار الفكرة لأنها غير متسقة مع اتجاه الصفقة "
        "(الشراء: الوقف < الدخول < الهدف؛ البيع: الهدف < الدخول < الوقف).",
        "zone_dropped": "أُزيلت منطقة الدخول لأنها غير متسقة مع سعر الدخول أو الوقف أو الهدف.",
    },
    "en": {
        "prices_dropped": "The idea's prices were removed because they are inconsistent with "
        "its direction (buy: stop < entry < target; sell: target < entry < stop).",
        "zone_dropped": "The entry zone was removed because it is inconsistent with the entry, "
        "the stop or the target.",
    },
}


# --- what the model returns ----------------------------------------------------------------------


class ModelPattern(BaseModel):
    name: str
    confidence: float
    description: str


class ModelIndicator(BaseModel):
    name: str
    reading: str


class ModelIdea(BaseModel):
    action: Literal["buy", "sell", "wait"]
    confidence: float
    entry: float | None = None
    entry_low: float | None = None
    entry_high: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    risk_reward: float | None = None


class ModelAxisTick(BaseModel):
    price: float
    y: float


class ModelCandle(BaseModel):
    open: float
    high: float
    low: float
    close: float


class ModelChartAnalysis(BaseModel):
    is_chart: bool
    symbol_guess: str | None = None
    timeframe_guess: str | None = None
    # first the legend, then the axis, then the levels: the model writes keys in schema order
    last_candle: ModelCandle | None = None
    price_axis: list[ModelAxisTick] = Field(default_factory=list)
    trend: Literal["up", "down", "sideways"] | None = None
    trend_strength: float | None = None
    patterns: list[ModelPattern] = Field(default_factory=list)
    support_levels: list[float] = Field(default_factory=list)
    resistance_levels: list[float] = Field(default_factory=list)
    indicators_seen: list[ModelIndicator] = Field(default_factory=list)
    idea: ModelIdea | None = None
    summary: str = ""
    reasoning: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# --- what is stored and returned -----------------------------------------------------------------


class Pattern(BaseModel):
    name: str
    confidence: float = Field(ge=0, le=1)
    description: str


class Indicator(BaseModel):
    name: str
    reading: str


class Idea(BaseModel):
    action: Literal["buy", "sell", "wait"]
    confidence: float | None = Field(
        default=None, ge=0, le=1, description="the model's own estimate; null for the engine"
    )
    entry: float | None = None
    entry_low: float | None = Field(default=None, description="entry zone, the model's reading")
    entry_high: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    risk_reward: float | None = Field(
        default=None, description="computed from entry, stop and target (null without all three)"
    )


class AxisTick(BaseModel):
    price: float = Field(gt=0)
    y: float = Field(ge=0, le=1, description="fraction of the image height, 0 = top")


class Candle(BaseModel):
    open: float
    high: float
    low: float
    close: float


class EngineInfo(BaseModel):
    """Where the engine's levels come from (docs/chart-analysis.md, "engine")."""

    instrument_id: uuid.UUID
    symbol: str
    source: str
    timeframe: str
    bars: int
    as_of: datetime = Field(
        description="open time of our bar that matched the screenshot's last candle (the last "
        "bar used)"
    )
    last_close: float
    atr: float
    setup_source: Literal["ai_setup", "triad", "levels"] = Field(
        description="the idea: an open rule-based setup of the AI engine or TRIAD, or a zone to "
        "watch from the levels"
    )
    setup_id: str | None = None
    alignment: Literal["matched", "latest"] = Field(
        default="matched",
        description="matched: our bar matched the screenshot's last candle; latest: the model "
        "could not read it, so the screenshot was taken as current and our newest bar was used",
    )


class ModelReading(BaseModel):
    """The vision model's own levels, kept when the engine's replace them."""

    trend: Literal["up", "down", "sideways"] | None = None
    trend_strength: float | None = None
    support_levels: list[float] = Field(default_factory=list)
    resistance_levels: list[float] = Field(default_factory=list)
    idea: Idea | None = None
    summary: str = ""


ReaderSkip = Literal["unavailable", "error", "no_plot_area", "no_axis", "no_levels"]


class ReaderInfo(BaseModel):
    """The chart reader that gave the levels (chart-reader, CV-5): read from the image's pixels
    without an LLM, when the platform has no candles for the chart."""

    version: str
    candles: int = Field(description="candles read from the image")
    last_close: float | None = Field(default=None, description="the last close as read")
    atr: float | None = None


class ChartAnalysis(BaseModel):
    is_chart: bool
    symbol_guess: str | None = None
    timeframe_guess: str | None = None
    trend: Literal["up", "down", "sideways"] | None = None
    trend_strength: float | None = Field(default=None, ge=0, le=1)
    patterns: list[Pattern] = Field(default_factory=list)
    support_levels: list[float] = Field(
        default_factory=list, description="only when the price axis is readable"
    )
    resistance_levels: list[float] = Field(default_factory=list)
    indicators_seen: list[Indicator] = Field(default_factory=list)
    idea: Idea | None = None
    summary: str = Field(default="", description="2-4 sentences in the requested language")
    reasoning: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str = Field(description="fixed per language, added by the backend")
    price_axis: list[AxisTick] = Field(
        default_factory=list,
        description="read axis labels with their height in the image (empty when unusable)",
    )
    levels_source: Literal["engine", "reader", "model"] = Field(
        default="model",
        description="engine: trend, levels and idea computed from the platform's real candles; "
        "reader: levels read from the image's pixels by the chart reader (no LLM); "
        "model: read from the image by the vision model",
    )
    last_candle: Candle | None = Field(
        default=None, description="the last candle's OHLC as the model read it (the alignment key)"
    )
    engine: EngineInfo | None = None
    engine_skipped: Literal["not_covered", "no_last_candle", "no_alignment", "error"] | None = (
        Field(
            default=None,
            description="why the engine did not replace the model's levels: no recent candles for "
            "this symbol/timeframe, no readable last candle, or no bar of ours matches it",
        )
    )
    model_reading: ModelReading | None = Field(
        default=None,
        description="the vision model's own reading when the engine's or the reader's replaced it",
    )
    reader: ReaderInfo | None = None
    reader_skipped: ReaderSkip | None = Field(
        default=None,
        description="why the chart reader did not replace the model's levels (only when it is "
        "on and the engine was skipped)",
    )
    triad: TriadExplainView | None = Field(
        default=None,
        description="TRIAD's own reading of an aligned gold chart (triad-explain/0.1): its verdict "
        "on the last candle, signals and near misses with SHAP factors, levels. Demo / forward "
        "test; the trigger conditions are left out on NO_TRADE",
    )
    triad_skipped: str | None = Field(
        default=None,
        description="why there is no TRIAD reading (off, not_gold, unsupported_timeframe, "
        "not_aligned, busy, timeout, unavailable, no_bars, alignment_failed, rejected, "
        "bad_response); the platform's levels engine answers instead",
    )


def clamp01(value: float | None) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value):
        return 0.0
    return min(1.0, max(0.0, float(value)))


def _price(value: float | None) -> float | None:
    return float(value) if value is not None and math.isfinite(value) and value > 0 else None


def _levels(values: list[float]) -> list[float]:
    return [float(v) for v in values if v is not None and math.isfinite(v) and v > 0]


MIN_AXIS_SPREAD = 0.1


def _candle(c: ModelCandle | None) -> Candle | None:
    """The read last candle, or None unless it is a real bar (low <= open, close <= high)."""
    if c is None:
        return None
    o, h, lo, cl = (_price(v) for v in (c.open, c.high, c.low, c.close))
    if None in (o, h, lo, cl) or not lo <= min(o, cl) <= max(o, cl) <= h:
        return None
    return Candle(open=o, high=h, low=lo, close=cl)


def _axis(ticks: list[ModelAxisTick]) -> list[AxisTick]:
    """The ticks sorted by price, or [] unless they can place a price in the image."""
    kept: dict[float, float] = {}
    for t in ticks:
        if math.isfinite(t.price) and t.price > 0 and math.isfinite(t.y) and 0 <= t.y <= 1:
            kept.setdefault(float(t.price), float(t.y))
    ordered = sorted(kept.items())
    if len(ordered) < 2:
        return []
    ys = [y for _, y in ordered]
    if any(b >= a for a, b in zip(ys, ys[1:], strict=False)) or ys[0] - ys[-1] < MIN_AXIS_SPREAD:
        return []
    return [AxisTick(price=p, y=y) for p, y in ordered]


def _zone_fits(action: str, low: float, high: float, entry: float | None, stop, target) -> bool:
    """low < high, the entry inside, the stop beyond the zone and the target past it."""
    if not low < high or (entry is not None and not low <= entry <= high):
        return False
    if action == "buy":
        return (stop is None or stop < low) and (target is None or target > high)
    return (stop is None or stop > high) and (target is None or target < low)


def _idea(idea: ModelIdea, language: str) -> tuple[Idea, list[str]]:
    entry, stop, target = _price(idea.entry), _price(idea.stop_loss), _price(idea.take_profit)
    # the known prices in the order they must rise: buy stop < entry < target, sell the reverse
    sequence = (target, entry, stop) if idea.action == "sell" else (stop, entry, target)
    ordered = [p for p in sequence if p is not None]
    consistent = idea.action == "wait" or all(
        a < b for a, b in zip(ordered, ordered[1:], strict=False)
    )
    warnings = []
    if not consistent:
        entry = stop = target = None
        warnings.append(WARNINGS[language]["prices_dropped"])
    low, high = _price(idea.entry_low), _price(idea.entry_high)
    if not consistent or low is None or high is None:
        low = high = None
    elif idea.action == "wait":
        low, high = (low, high) if low < high else (None, None)  # a zone to watch, no prices
    elif not _zone_fits(idea.action, low, high, entry, stop, target):
        low = high = None
        warnings.append(WARNINGS[language]["zone_dropped"])
    rr = None
    if None not in (entry, stop, target) and idea.action != "wait" and entry != stop:
        rr = round(abs(target - entry) / abs(entry - stop), 2)
    return (
        Idea(
            action=idea.action,
            confidence=clamp01(idea.confidence) or 0.0,
            entry=entry,
            entry_low=low,
            entry_high=high,
            stop_loss=stop,
            take_profit=target,
            risk_reward=rr,
        ),
        warnings,
    )


def finalize(raw: ModelChartAnalysis, language: str) -> ChartAnalysis:
    """The model's answer, checked and completed by code (module docstring)."""
    disclaimer = DISCLAIMERS[language]
    if not raw.is_chart:
        return ChartAnalysis(is_chart=False, disclaimer=disclaimer)
    idea, extra = (None, []) if raw.idea is None else _idea(raw.idea, language)
    return ChartAnalysis(
        is_chart=True,
        symbol_guess=(raw.symbol_guess or None),
        timeframe_guess=(raw.timeframe_guess or None),
        trend=raw.trend,
        trend_strength=clamp01(raw.trend_strength),
        patterns=[
            Pattern(name=p.name, confidence=clamp01(p.confidence) or 0.0, description=p.description)
            for p in raw.patterns
        ],
        support_levels=_levels(raw.support_levels),
        resistance_levels=_levels(raw.resistance_levels),
        indicators_seen=[Indicator(name=i.name, reading=i.reading) for i in raw.indicators_seen],
        idea=idea,
        summary=raw.summary.strip(),
        reasoning=[r for r in raw.reasoning if r.strip()],
        warnings=[*[w for w in raw.warnings if w.strip()], *extra],
        disclaimer=disclaimer,
        price_axis=_axis(raw.price_axis),
        last_candle=_candle(raw.last_candle),
    )
