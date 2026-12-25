"""EMA, ATR and trend on closed bars (oldest first). Plain arithmetic."""

from dataclasses import dataclass

from app.trader.context.frames import FrameBar


def ema(values: list[float], period: int) -> list[float]:
    alpha, out = 2 / (period + 1), []
    for value in values:
        out.append(value if not out else out[-1] + alpha * (value - out[-1]))
    return out


def atr(bars: list[FrameBar], period: int) -> list[float | None]:
    """Wilder's ATR; None until ``period`` bars exist."""
    ranges = [
        b.high - b.low
        if i == 0
        else max(b.high - b.low, abs(b.high - bars[i - 1].close), abs(b.low - bars[i - 1].close))
        for i, b in enumerate(bars)
    ]
    out: list[float | None] = [None] * len(bars)
    if len(bars) < period:
        return out
    out[period - 1] = sum(ranges[:period]) / period
    for i in range(period, len(bars)):
        out[i] = (out[i - 1] * (period - 1) + ranges[i]) / period
    return out


@dataclass(frozen=True)
class Trend:
    state: str  # "up", "down" or "neutral"
    distance: float  # (close - EMA) / ATR
    slope: float  # (EMA now - EMA some bars earlier) / ATR
    atr: float


def trend(bars: list[FrameBar], s: dict) -> Trend | None:
    """None when the bars are too few for the indicators."""
    if len(bars) < max(s["ema_period"], s["atr_period"]) + s["slope_bars"]:
        return None
    averages = ema([b.close for b in bars], s["ema_period"])
    now = atr(bars, s["atr_period"])[-1]
    if not now:
        return None
    close, slope_base = bars[-1].close, averages[-1 - s["slope_bars"]]
    distance, slope = (close - averages[-1]) / now, (averages[-1] - slope_base) / now
    state = "neutral"
    if close > averages[-1] and slope >= s["slope_min"]:
        state = "up"
    elif close < averages[-1] and slope <= -s["slope_min"]:
        state = "down"
    return Trend(state, distance, slope, now)
