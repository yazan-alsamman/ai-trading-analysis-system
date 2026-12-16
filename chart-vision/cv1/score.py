"""CV1 scoring (PREREG_CV1 section 5): truth, the per-screenshot error, the paired test.

Frozen with the plan (sha256 in PREREG_CV1.md section 3).

Truth (fix 1): ``compute_levels`` on the 150 bars the screenshot shows, ATR 14 (Wilder) on the
same bars. The engine's own truth (its ``LOOKBACK`` = 300 bars) is a secondary reading.

Error of one screenshot (fix 2), for one method, in ATR:

- Per side (support, resistance), with true levels T and predicted P (each at most 3):
  ``cost(x, S) = min(min |x - s| / ATR, 2)`` and 2 when S is empty;
  ``e_side = mean(mean cost(t, P) over T, mean cost(p, T) over P)``; a direction whose source
  set is empty is left out of that mean; a side with T and P both empty is left out.
- The screenshot's error is the mean of its sides' errors.

The test (fix 6): d = LLM error - detector error per screenshot. H-CV1: d is shifted above 0.
One-sided Wilcoxon signed-rank, Pratt's zero handling, normal approximation with the tie
correction on the non-zero ranks (as ``scipy.stats.wilcoxon(zero_method="pratt", correction=False,
alternative="greater")``); Hodges-Lehmann estimate (median of the Walsh averages) with a
percentile bootstrap 95% interval over screenshots and a block bootstrap over symbol x timeframe
cells (10,000 resamples each, seed ``SEED``).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from chartvision.levels import Bars, compute_levels
from cv1.extract import MAX_PER_SIDE, Sides

CAP = 2.0
VISIBLE = 150
SEED = 20261211
RESAMPLES = 10_000


def truth(bars: Bars, last: int = VISIBLE) -> tuple[Sides, float, float]:
    """(true levels, ATR, last close) on the last ``last`` bars."""
    window = Bars(bars.high[-last:], bars.low[-last:], bars.close[-last:])
    lv = compute_levels(window)
    return Sides(lv.support[:MAX_PER_SIDE], lv.resistance[:MAX_PER_SIDE]), lv.atr, lv.last_close


def _cost(x: float, others: Sequence[float], atr: float) -> float:
    if not others:
        return CAP
    return min(min(abs(x - o) for o in others) / atr, CAP)


def side_error(true: Sequence[float], pred: Sequence[float], atr: float) -> float | None:
    parts = []
    if true:
        parts.append(sum(_cost(t, pred, atr) for t in true) / len(true))
    if pred:
        parts.append(sum(_cost(p, true, atr) for p in pred) / len(pred))
    return sum(parts) / len(parts) if parts else None


def error(true: Sides, pred: Sides, atr: float) -> float:
    errs = [
        e
        for e in (
            side_error(true.support, pred.support, atr),
            side_error(true.resistance, pred.resistance, atr),
        )
        if e is not None
    ]
    return sum(errs) / len(errs) if errs else 0.0


def false_levels(true: Sides, pred: Sides, atr: float) -> int:
    """Predicted levels more than 1 ATR from every true level (any side)."""
    all_true = [*true.support, *true.resistance]
    return sum(
        1
        for p in [*pred.support, *pred.resistance]
        if not all_true or min(abs(p - t) for t in all_true) > atr
    )


# --- statistics ---------------------------------------------------------------------------------


def _ranks(values: np.ndarray) -> np.ndarray:
    """Average ranks (1-based) with ties."""
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values))
    sorted_v = values[order]
    i = 0
    while i < len(values):
        j = i
        while j + 1 < len(values) and sorted_v[j + 1] == sorted_v[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def wilcoxon_pratt_greater(d: Sequence[float]) -> tuple[float, float]:
    """(W+, one-sided p) for d shifted above 0; Pratt zeros, normal approximation."""
    d = np.asarray(d, dtype=float)
    n = len(d)
    r = _ranks(np.abs(d))
    w_plus = float(r[d > 0].sum())
    n0 = int((d == 0).sum())
    mean = n * (n + 1) / 4 - n0 * (n0 + 1) / 4
    var = n * (n + 1) * (2 * n + 1) / 24 - n0 * (n0 + 1) * (2 * n0 + 1) / 24
    _, counts = np.unique(r[d != 0], return_counts=True)  # zeros are not in the tie correction
    var -= float((counts**3 - counts).sum()) / 48
    if var <= 0:
        return w_plus, 1.0
    z = (w_plus - mean) / math.sqrt(var)
    return w_plus, 0.5 * math.erfc(z / math.sqrt(2))


def hodges_lehmann(d: Sequence[float]) -> float:
    d = np.asarray(d, dtype=float)
    i, j = np.triu_indices(len(d))
    return float(np.median((d[i] + d[j]) / 2))


def bootstrap_ci(d: Sequence[float], seed: int = SEED, n: int = RESAMPLES) -> tuple[float, float]:
    d = np.asarray(d, dtype=float)
    rng = np.random.default_rng(seed)
    stats = [hodges_lehmann(d[rng.integers(0, len(d), len(d))]) for _ in range(n)]
    lo, hi = np.percentile(stats, [2.5, 97.5])
    return float(lo), float(hi)


def block_bootstrap_ci(
    d: Sequence[float], cells: Sequence[str], seed: int = SEED + 2, n: int = RESAMPLES
) -> tuple[float, float]:
    """Whole symbol x timeframe cells resampled with replacement."""
    d = np.asarray(d, dtype=float)
    names = sorted(set(cells))
    groups = [d[[c == name for c in cells]] for name in names]
    rng = np.random.default_rng(seed)
    stats = []
    for _ in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        stats.append(hodges_lehmann(np.concatenate([groups[k] for k in pick])))
    lo, hi = np.percentile(stats, [2.5, 97.5])
    return float(lo), float(hi)


def cell_signs(d: Sequence[float], cells: Sequence[str]) -> dict[str, float]:
    """Hodges-Lehmann estimate per cell (its sign is reported)."""
    d = np.asarray(d, dtype=float)
    return {c: hodges_lehmann(d[[x == c for x in cells]]) for c in sorted(set(cells))}
