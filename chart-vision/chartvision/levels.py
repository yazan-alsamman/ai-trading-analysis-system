"""The labels: the same levels the backend's chart engine computes (backend/app/vision/engine.py).

The functions below are copies of ``ema``, ``atr``, ``trend_of``, ``pivots``, ``cluster`` and
``compute_levels`` in the backend, with one addition: ``pivot_indices`` also says *which* bar is
the swing, because an image label needs its position. ``tests/test_levels.py`` loads the
backend's own functions from its source file and checks that both give the same levels on the same
bars, so a change there fails here until this copy follows it.

The model learns to see what this code computes. It never sees a price it could not compute from
the drawn candles, and it is not taught any direction or outcome (Fadi's rule: no direction model).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PIVOT = 3
MERGE_ATR = 0.35
ZONE_ATR = 0.25
MAX_LEVELS = 3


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
    back = min(50, len(slow) - 1)
    slope = (slow[-1] - slow[-1 - back]) / atr_value if atr_value > 0 and back > 0 else 0.0
    strength = max(0.0, min(1.0, abs(slope) / 10))
    if gap > 0.3 and slope > 2:
        return "up", strength
    if gap < -0.3 and slope < -2:
        return "down", strength
    return "sideways", min(strength, 0.3)


def pivot_indices(bars: Bars, k: int = PIVOT) -> tuple[list[int], list[int]]:
    """(indices of swing highs, of swing lows): the extreme of k bars on each side."""
    highs, lows = [], []
    n = len(bars.close)
    for i in range(k, n - k):
        if bars.high[i] == max(bars.high[i - k : i + k + 1]):
            highs.append(i)
        if bars.low[i] == min(bars.low[i - k : i + k + 1]):
            lows.append(i)
    return highs, lows


def pivots(bars: Bars, k: int = PIVOT) -> tuple[list[float], list[float]]:
    hi, lo = pivot_indices(bars, k)
    return [bars.high[i] for i in hi], [bars.low[i] for i in lo]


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
    highs.append(max(bars.high))
    lows.append(min(bars.low))
    levels = cluster(highs + lows, MERGE_ATR * a)
    above = sorted((lv for lv in levels if lv[0] > last), key=lambda lv: lv[0])
    below = sorted((lv for lv in levels if lv[0] < last), key=lambda lv: -lv[0])

    def pick(side: list[tuple[float, int]]) -> list[float]:
        chosen = side[:1] + [lv for lv in side[1:] if lv[1] >= 2]
        return [round(lv[0], precision) for lv in chosen[:MAX_LEVELS]]

    return Levels(last, a, trend, round(strength, 2), pick(below), pick(above))
