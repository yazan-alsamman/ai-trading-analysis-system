"""Level-story features for trial 5 (definitions: research/trials/T5_PREREG.md section 2).

All features read bars up to and including the signal bar i (the closed break bar) and never later.
"""
from __future__ import annotations

import numpy as np

try:
    from numba import njit
except ImportError:  # plain Python fallback (slow, fine for tests)
    def njit(f=None, **_):
        return f if f is not None else (lambda g: g)

NAMES = ["touch240", "touch_day", "held", "cross_day", "rng30", "rng120", "dwell60", "room_behind"]
HELD_MAX = 10080


@njit(cache=True)
def _story(h, l, c, A, day_first, lv_mat, ii, ss, LL):
    n = len(ii)
    out = np.full((n, 8), np.nan)
    for k in range(n):
        i, s, L = ii[k], ss[k], LL[k]
        a = A[i]
        if not (a > 0):
            continue
        d0 = day_first[i]
        # 1 touch240, 2 touch_day
        t240 = 0
        tday = 0
        for j in range(max(0, i - 240), i):
            ext = h[j] if s > 0 else l[j]
            if s * (ext - L) >= -0.1 * a and s * (c[j] - L) <= 0:
                t240 += 1
        for j in range(d0, i):
            ext = h[j] if s > 0 else l[j]
            if s * (ext - L) >= -0.1 * a and s * (c[j] - L) <= 0:
                tday += 1
        out[k, 0] = t240
        out[k, 1] = tday
        # 3 held: bars since the last close beyond L in the break direction, before i
        held = HELD_MAX
        lo = max(0, i - HELD_MAX)
        for j in range(i - 1, lo - 1, -1):
            if s * (c[j] - L) > 0:
                held = i - j
                break
        out[k, 2] = np.log1p(held)
        # 4 cross_day: sign changes of (close - L) between consecutive closes, day start .. i-1
        cr = 0
        for j in range(d0 + 1, i):
            if (c[j] - L) * (c[j - 1] - L) < 0:
                cr += 1
        out[k, 3] = cr
        # 5 rng30, 6 rng120
        for col, w in ((4, 30), (5, 120)):
            a0 = max(0, i - w)
            if i - a0 >= 1:
                hh = h[a0]
                ll = l[a0]
                for j in range(a0, i):
                    if h[j] > hh:
                        hh = h[j]
                    if l[j] < ll:
                        ll = l[j]
                out[k, col] = (hh - ll) / a
        # 7 dwell60
        dw = 0
        for j in range(max(0, i - 60), i):
            if abs(c[j] - L) <= 0.25 * a:
                dw += 1
        out[k, 6] = dw
        # 8 room_behind
        best = np.inf
        for m in range(lv_mat.shape[1]):
            v = lv_mat[i, m]
            if np.isnan(v) or abs(v - L) < 1e-9:
                continue
            dist = s * (c[i] - v)
            if dist > 0 and dist < best:
                best = dist
        out[k, 7] = min(best / a, 5.0)
    return out


def story_features(h, l, c, atr_h1, day_first, lv_mat, i, side, level):
    """Arrays aligned to bars (h, l, c, atr_h1, day_first = index of the first bar of each bar's trading day,
    lv_mat = bars x levels) and per-event i / side / level. Returns an (events x 8) array, columns NAMES."""
    f = lambda x: np.ascontiguousarray(x, dtype=np.float64)  # noqa: E731
    return _story(f(h), f(l), f(c), f(atr_h1), np.ascontiguousarray(day_first, dtype=np.int64), f(lv_mat),
                  np.ascontiguousarray(i, dtype=np.int64), np.ascontiguousarray(side, dtype=np.int64), f(level))


def day_first_index(day_values: np.ndarray) -> np.ndarray:
    """For each bar, the index of the first bar with the same trading day (bars sorted in time)."""
    start = np.r_[True, day_values[1:] != day_values[:-1]]
    idx = np.where(start, np.arange(len(day_values)), 0)
    return np.maximum.accumulate(idx)
