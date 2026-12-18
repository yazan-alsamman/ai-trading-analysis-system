"""Bars of a timeframe from M1, and Wilder's ATR on the last N closed bars, for many entries at
once. The definition is that of rule C01 (``app.context.indicators.atr`` on the
``warmup_bars`` closed bars of ``app.context.frames``): the seed is the mean of the first
``period`` true ranges of the window (the first bar's true range is high - low), then Wilder's
smoothing. ``tests/test_labels_atr.py`` checks this against the app's own code.

Bars start at multiples of their length on the export's server clock; the server offset is a
whole number of hours, so they are also multiples of their length in UTC minutes.
"""

from dataclasses import dataclass

import numpy as np

MINUTES = {"M1": 1, "M5": 5, "M15": 15}


@dataclass
class BarSeries:
    start: np.ndarray  # minute of the bar's open (UTC)
    end: np.ndarray  # start + length: the bar has CLOSED at this minute
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    true_range: np.ndarray  # continuous series; a window replaces its first entry


def aggregate(
    minutes: np.ndarray, o: np.ndarray, h: np.ndarray, lo: np.ndarray, c: np.ndarray, step: int
) -> BarSeries:
    """The bars of length ``step`` built from the given M1 bars (sorted, unique minutes)."""
    ids = minutes // step
    cuts = np.flatnonzero(np.diff(ids)) + 1
    first = np.concatenate([[0], cuts])
    last = np.concatenate([cuts, [len(minutes)]]) - 1
    high = np.maximum.reduceat(h, first)
    low = np.minimum.reduceat(lo, first)
    close = c[last]
    previous = np.concatenate([[np.nan], close[:-1]])
    tr = np.maximum(high - low, np.maximum(np.abs(high - previous), np.abs(low - previous)))
    tr[0] = high[0] - low[0]
    start = ids[first] * step
    return BarSeries(start, start + step, o[first], high, low, close, tr)


def wilder_atr(bars: BarSeries, closed_count: np.ndarray, window: int, period: int) -> np.ndarray:
    """ATR of the ``window`` bars before index ``closed_count`` (the bars closed so far).

    ``closed_count`` must be at least ``window`` for every entry."""
    first = closed_count - window
    sums = bars.high[first] - bars.low[first]
    for i in range(1, period):
        sums = sums + bars.true_range[first + i]
    atr = sums / period
    for i in range(period, window):
        atr = (atr * (period - 1) + bars.true_range[first + i]) / period
    return atr
