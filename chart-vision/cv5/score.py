"""CV-5 truth (PREREG_CV5 section 5). Error and statistics are CV1's frozen ``cv1/score.py``.

The one change from CV1 (Fadi, 2026-12-10): truth levels are rounded to the instrument's own price
precision, read from the archive values of the window, not to 2 decimals.
"""

from __future__ import annotations

import numpy as np

from chartvision.levels import Bars, compute_levels
from cv1.extract import MAX_PER_SIDE, Sides

VISIBLE = 150


def decimals(x: float) -> int:
    text = f"{x:.8f}".rstrip("0")
    return len(text.split(".")[1]) if "." in text else 0


def precision(bars: Bars) -> int:
    return max(decimals(v) for v in (*bars.high, *bars.low, *bars.close))


def truth(bars: Bars, last: int = VISIBLE) -> tuple[Sides, float, float]:
    """(true levels, ATR, last close) on the last ``last`` bars, at the instrument's precision."""
    window = Bars(bars.high[-last:], bars.low[-last:], bars.close[-last:])
    lv = compute_levels(window, precision(window))
    return Sides(lv.support[:MAX_PER_SIDE], lv.resistance[:MAX_PER_SIDE]), lv.atr, lv.last_close


MEDIAN_SEED = 20261215
RESAMPLES = 10_000
GATE = 0.5


def median_ci(e: list[float], seed: int = MEDIAN_SEED, n: int = RESAMPLES) -> tuple[float, float]:
    """Percentile bootstrap 95% interval of the median error over screenshots."""
    x = np.asarray(e, dtype=float)
    rng = np.random.default_rng(seed)
    stats = [float(np.median(x[rng.integers(0, len(x), len(x))])) for _ in range(n)]
    lo, hi = np.percentile(stats, [2.5, 97.5])
    return float(lo), float(hi)


def supported(p: float, reader_errors: list[float]) -> bool:
    """H-CV5: reader better than the LLM (p < 0.05) and its median error credibly <= 0.5 ATR."""
    return bool(p < 0.05 and median_ci(reader_errors)[1] <= GATE)
