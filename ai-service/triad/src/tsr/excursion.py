"""Direction-prediction diagnostics with no trade rules (no stop, no target).

For each signal: entry reference = open of the bar after the signal bar; unit = H1 ATR at the signal.
Everything is measured in the predicted direction (side), on M1 highs/lows, up to `max_bars` ahead.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

HORIZONS = (15, 30, 60, 120, 240, 480, 1440)
TARGETS = (0.5, 1.0, 2.0, 3.0)


@njit(cache=True)
def _scan(o, h, l, c, start, side, unit, max_bars, horizons, targets):
    m = start.shape[0]
    H, T = horizons.shape[0], targets.shape[0]
    fwd = np.full((m, H), np.nan)
    t_up = np.full((m, T), -1.0)       # minutes until +X reached
    mae_before = np.full((m, T), np.nan)  # worst adverse excursion before +X (in units)
    first_up = np.full((m, T), -1)      # 1 = +X first, 0 = −X first, -1 = neither within max_bars
    mfe_day = np.full(m, np.nan)
    mae_day = np.full(m, np.nan)
    n = o.shape[0]
    for k in range(m):
        i0 = start[k]
        if i0 >= n or not (unit[k] > 0):
            continue
        s = side[k]
        p0 = o[i0]
        u = unit[k]
        worst = 0.0
        best = 0.0
        hi_ = 0
        for j in range(max_bars):
            i = i0 + j
            if i >= n:
                break
            fav = s * ((h[i] if s > 0 else l[i]) - p0) / u
            adv = s * ((l[i] if s > 0 else h[i]) - p0) / u
            # adverse first within the bar (conservative)
            if adv < worst:
                worst = adv
            for q in range(T):
                X = targets[q]
                if first_up[k, q] == -1 and worst <= -X:
                    first_up[k, q] = 0
            if fav > best:
                best = fav
            for q in range(T):
                X = targets[q]
                if t_up[k, q] < 0 and best >= X:
                    t_up[k, q] = j + 1
                    mae_before[k, q] = worst
                    if first_up[k, q] == -1:
                        first_up[k, q] = 1
            while hi_ < H and j + 1 == horizons[hi_]:
                fwd[k, hi_] = s * (c[i] - p0) / u
                hi_ += 1
            if j + 1 == 1440:
                mfe_day[k] = best
                mae_day[k] = worst
    return fwd, t_up, mae_before, first_up, mfe_day, mae_day


def scan(bars: pd.DataFrame, start: np.ndarray, side: np.ndarray, unit: np.ndarray, max_bars: int = 2880):
    return _scan(bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy(),
                 start.astype(np.int64), side.astype(np.int64), unit.astype(np.float64), max_bars,
                 np.array(HORIZONS, dtype=np.int64), np.array(TARGETS, dtype=np.float64))


def summarize(res, drift: np.ndarray | None = None, side: np.ndarray | None = None) -> dict:
    """drift: market drift per horizon in units (subtracted in the predicted direction)."""
    fwd, t_up, mae_b, first, mfe_d, mae_d = res
    out = {"n": len(fwd)}
    for q, hz in enumerate(HORIZONS):
        x = fwd[:, q]
        if drift is not None and side is not None:
            x = x - side * drift[q]
        x = x[np.isfinite(x)]
        out[f"drift_{hz}m"] = x.mean()
        out[f"t_{hz}m"] = x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 else np.nan
        out[f"right_{hz}m"] = (x > 0).mean()
    for q, X in enumerate(TARGETS):
        f = first[:, q]
        dec = f >= 0
        out[f"+{X:g}_before_-{X:g}"] = (f[dec] == 1).mean() if dec.any() else np.nan
        reached = t_up[:, q] > 0
        out[f"reach_+{X:g}_2d"] = reached.mean()
        out[f"median_min_to_+{X:g}"] = np.median(t_up[reached, q]) if reached.any() else np.nan
        mb = -mae_b[reached, q]
        out[f"MAE_before_+{X:g}_median"] = np.median(mb) if reached.any() else np.nan
        out[f"MAE_before_+{X:g}_p75"] = np.percentile(mb, 75) if reached.any() else np.nan
    out["MFE_1day_median"] = np.nanmedian(mfe_d)
    out["MAE_1day_median"] = -np.nanmedian(mae_d)
    return out
