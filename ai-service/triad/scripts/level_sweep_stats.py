"""Descriptive (not a strategy test): what happens after a liquidity sweep at a key level? (reports/level_sweep_stats.md)

Sweep = an M1 bar whose high goes above the level but closes below it (PDH / PWH; the mirror for PDL / PWL); first sweep of
that level per trading day; 02:00–14:00 NY. From the sweep bar's close, until the trading-day end, we record:
- P(break): a later M1 close back beyond the level;
- P(drop X before break): price moves X × H1 ATR away from the level side (the rejection pays) before any close beyond the level.
PLACEBO = random bars in the same hours with a fake level L = close + U(0,1) × (high − close) (same "wick above, close below"
shape with no real level). If real levels matter, the sweep rejections should go further / break less than the placebo.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.features import context_arrays  # noqa: E402

D = load(); bars = D["bars"]
c, h, l = D["c"], D["h"], D["l"]; A = D["A"]; end_i = D["end_i"]; mins = D["mins"]; day = D["day"]
arr = context_arrays(bars, __import__("tsr.levels", fromlist=["build_levels"]).build_levels(bars, 25.0))
win = (mins >= 480) & (mins < 1200) & np.isfinite(A)
XS = (0.5, 1.0, 2.0)


def outcome(i, L, up):
    """up=True: level above, sweep high > L, close < L → rejection = price goes DOWN."""
    e = end_i[i]
    if e <= i + 1:
        return None
    cc, hh, ll = c[i + 1:e + 1], h[i + 1:e + 1], l[i + 1:e + 1]
    brk = np.flatnonzero(cc > L) if up else np.flatnonzero(cc < L)
    b = brk[0] if len(brk) else len(cc)
    res = {"break": len(brk) > 0}
    for x in XS:
        tgt = c[i] - x * A[i] if up else c[i] + x * A[i]
        hit = np.flatnonzero(ll[:b + 1] <= tgt) if up else np.flatnonzero(hh[:b + 1] >= tgt)
        # a hit on the breaking bar itself is counted only if it comes before the close beyond (unknown) → exclude that bar
        res[f"drop{x}"] = bool(len(hit) and hit[0] < b)
    return res


rows = []
for name, col, up in (("PDH", "pdh", True), ("PDL", "pdl", False), ("PWH", "pwh", True), ("PWL", "pwl", False)):
    L = arr[col]
    with np.errstate(invalid="ignore"):
        sw = win & ((h > L) & (c < L) if up else (l < L) & (c > L))
    idx = np.flatnonzero(sw)
    first = pd.Series(idx).groupby(day[idx]).first().to_numpy()
    for i in first:
        o = outcome(i, L[i], up)
        if o:
            rows.append({"kind": name, "year": bars.index[i].year, **o})
rng = np.random.default_rng(0)
cand = np.flatnonzero(win & (h > c + 0.05 * A))
for i in rng.choice(cand, 40000, replace=False):
    o = outcome(i, c[i] + rng.random() * (h[i] - c[i]), True)
    if o:
        rows.append({"kind": "PLACEBO (no level)", "year": bars.index[i].year, **o})
T = pd.DataFrame(rows)
T["period"] = np.where(T.year >= 2024, "2024-26", "2017-23")
T = T[T.year >= 2017]
G = T.groupby(["period", "kind"]).agg(n=("break", "size"), P_break=("break", "mean"),
                                       **{f"P_{x}ATR_before_break": (f"drop{x}", "mean") for x in XS})
md = [__doc__.replace("\n", "  \n"), G.round(3).to_markdown()]
(config.REPORTS / "level_sweep_stats.md").write_text("\n".join(md), encoding="utf-8")
print(G.round(3).to_string())
