"""Volume / market profile from M1 tick volume, built only from COMPLETED trading days.

profile(bars_slice) → POC, VAH, VAL and the histogram (price grid + volume per bin).
day_profiles(bars, day, lookback) → per trading day d, the profile of days d-lookback … d-1 (composite when
lookback > 1). Value area = the 70% of volume grown outward from the POC (standard rule).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def profile(tp: np.ndarray, vol: np.ndarray, n_bins: int = 80, va: float = 0.7):
    lo, hi = tp.min(), tp.max()
    step = max((hi - lo) / n_bins, 1e-9)
    b = ((tp - lo) / step).astype(int).clip(0, n_bins - 1)
    h = np.bincount(b, weights=vol, minlength=n_bins)
    poc = int(h.argmax())
    lo_k = hi_k = poc
    acc, total = h[poc], h.sum()
    while acc < va * total and (lo_k > 0 or hi_k < n_bins - 1):
        left = h[lo_k - 1] if lo_k > 0 else -1
        right = h[hi_k + 1] if hi_k < n_bins - 1 else -1
        if right >= left:
            hi_k += 1
            acc += h[hi_k]
        else:
            lo_k -= 1
            acc += h[lo_k]
    edges = lo + step * np.arange(n_bins + 1)
    return {"poc": lo + (poc + 0.5) * step, "vah": lo + (hi_k + 1) * step, "val": lo + lo_k * step,
            "edges": edges, "hist": h, "lo": lo, "hi": hi}


def day_profiles(bars: pd.DataFrame, day: np.ndarray, lookback: int = 1, n_bins: int = 80) -> dict:
    """{day: profile of the `lookback` completed trading days before it}."""
    tp = ((bars.high + bars.low + bars.close) / 3).to_numpy()
    vol = bars.tick_volume.to_numpy().astype(float)
    days = pd.unique(day)
    pos = pd.Series(np.arange(len(bars))).groupby(day)
    first = pos.min().reindex(days).to_numpy()
    last = pos.max().reindex(days).to_numpy()
    out = {}
    for k in range(lookback, len(days)):
        a, b = first[k - lookback], last[k - 1] + 1
        out[days[k]] = profile(tp[a:b], vol[a:b], n_bins)
    return out
