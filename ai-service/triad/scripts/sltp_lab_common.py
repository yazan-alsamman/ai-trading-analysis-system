"""Shared structure helpers for SLTP-LAB / SLTP-TRAIL (same definitions as scripts/sltp_lab.py)."""
import numpy as np
import pandas as pd


def swings(bars, rule):
    """Confirmed 2-bar fractal swings: (confirm time ns, price) for lows and highs."""
    g = bars.resample(rule, label="left", closed="left").agg({"high": "max", "low": "min"}).dropna()
    H, L, t = g.high.to_numpy(), g.low.to_numpy(), g.index
    step = pd.Timedelta(rule)
    out = {}
    for name, x, cmp in (("low", L, np.less_equal), ("high", H, np.greater_equal)):
        j = np.arange(2, len(x) - 2)
        ok = cmp(x[j], x[j - 1]) & cmp(x[j], x[j - 2]) & cmp(x[j], x[j + 1]) & cmp(x[j], x[j + 2])
        j = j[ok]
        out[name] = ((t[j] + 3 * step).as_unit("ns").asi8, x[j])   # known once bar j+2 has closed
    return out


def nth_beyond(conf, px, T, ref, side_sign, n, maxage):
    """n-th most recent swing (known by T, younger than maxage) strictly beyond ref on side_sign (−1 below, +1 above)."""
    k = np.searchsorted(conf, T, "right") - 1; found = 0
    while k >= 0 and T - conf[k] <= maxage:
        if (px[k] - ref) * side_sign > 0:
            found += 1
            if found == n:
                return px[k]
        k -= 1
    return np.nan
