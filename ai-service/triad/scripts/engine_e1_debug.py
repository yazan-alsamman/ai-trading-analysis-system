"""E1 follow-up: is the E1a mismatch plumbing or model randomness? And how big is the model's own seed noise?

1. E1a rows re-ordered into v1.2's exact row order: labels and features compared row by row, then the same book.
   (LightGBM row bagging depends on row order, so the same rows in another order give a different model.)
2. Seed noise: v1.2 and E1b with LightGBM random_state 1..5 → spread of R per risk and trade overlap.
"""
import numpy as np
import pandas as pd

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.events import Ctx, all_events
from tsr.engine.features import add_range_arrays, row_features
from tsr.engine.label import template_a
from tsr.engine.points import LEVEL_GROUPS, cooldown, decision_points
from tsr.features import context_arrays, event_features

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")


def book(t, X):
    p, _ = pl.walk_forward(t, X)
    ref = p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)]
    d = pl.apply_v12(t, p, ref, bars, cost)
    return d[d.period != "train-only"]


def rpr(d):
    return {per: g.pnl.sum() / g.w.sum() for per, g in d.groupby("period")}


key = lambda d: set(zip(d.entry_idx.to_numpy(), d.side.to_numpy()))  # noqa: E731

t0, X0 = pl.build_trades(bars, cal, cost, gi["round_step"], k=1.5)
ctx = Ctx(bars, cal, gi["round_step"])
ev = all_events(ctx, ["LEVEL"])
ev = ev[ev.type.str.endswith("break")].reset_index(drop=True)
arr = context_arrays(bars, ctx.lv)
e = ev.sort_values("i", kind="stable").reset_index(drop=True)
e["day"] = ctx.day[e.i.to_numpy()]
bb = e.groupby("day").cumcount().to_numpy()
grp = e.type.str.split("_").str[0].map(LEVEL_GROUPS).to_numpy()
Xa = event_features(arr, e.i.to_numpy(), e.side.to_numpy(), e.ref.to_numpy(), grp, bb)
ta = template_a(bars, cal, cost, e.i.to_numpy(), e.side.to_numpy(), ctx.atr_h1, ctx.day)
ta["level"] = e.ref.to_numpy()
keep = ta.filled.to_numpy()
ta, Xa = ta[keep].reset_index(drop=True), Xa[keep].reset_index(drop=True)

# 1. align E1a rows to v1.2's order
ka = pd.DataFrame({"sig_i": ta.sig_i, "side": ta.side, "level": ta.level.round(6), "pos": np.arange(len(ta))})
k0 = pd.DataFrame({"sig_i": t0.sig_i, "side": t0.side, "level": t0.level.round(6)})
k0["n"] = k0.groupby(["sig_i", "side", "level"]).cumcount()
ka["n"] = ka.groupby(["sig_i", "side", "level"]).cumcount()
m = k0.merge(ka, on=["sig_i", "side", "level", "n"], how="left")
matched = m.pos.notna().mean()
perm = m.pos.astype(int).to_numpy()
ta2, Xa2 = ta.iloc[perm].reset_index(drop=True), Xa.iloc[perm].reset_index(drop=True)
same_r = np.isclose(ta2.r.to_numpy(), t0.r.to_numpy()).mean()
feat_diff = {c: float((~np.isclose(Xa2[c].to_numpy(float), X0[c].to_numpy(float), equal_nan=True)).mean())
             for c in X0.columns}
feat_diff = {c: v for c, v in feat_diff.items() if v > 0}
ref = book(t0, X0)
a2 = book(ta2, Xa2)
ov = len(key(ref) & key(a2)) / len(key(ref))

# 2. seed noise
kept = cooldown(ev, bars.index)
pts = decision_points(kept, ctx.day, ["LEVEL"])
add_range_arrays(arr, bars)
Xb = row_features(arr, pts)
tb = template_a(bars, cal, cost, pts.i.to_numpy(), pts.side.to_numpy(), ctx.atr_h1, ctx.day)
keep = tb.filled.to_numpy()
tb, Xb = tb[keep].reset_index(drop=True), Xb[keep].reset_index(drop=True)
rows = []
for seed in (1, 2, 3, 4, 5):
    pl.PARAMS["random_state"] = seed
    for name, (t, X) in {"v1.2": (t0, X0), "E1b": (tb, Xb)}.items():
        d = book(t, X)
        r = rpr(d)
        rows.append({"model": name, "seed": seed, "OOS_R_per_risk": r.get("OOS 2019-22"),
                     "VALID_R_per_risk": r.get("VALID 2023-26"), "trades": len(d),
                     "overlap_with_v1.2_seed0": len(key(ref) & key(d)) / len(key(ref))})
pl.PARAMS.pop("random_state")
S = pd.DataFrame(rows)
summ = S.groupby("model")[["OOS_R_per_risk", "VALID_R_per_risk", "overlap_with_v1.2_seed0"]].agg(["mean", "min", "max"])
md = ["# Engine E1 follow-up — plumbing vs model randomness\n", __doc__.replace("\n", "  \n"),
      f"E1a rows matched to v1.2 rows: {matched:.1%}; identical net R on matched rows: {same_r:.1%}; "
      f"features that differ (share of rows): {feat_diff if feat_diff else 'none'}.\n",
      f"E1a re-ordered like v1.2 → trade overlap with v1.2: {ov:.1%}; R per risk {rpr(a2)} vs v1.2 {rpr(ref)}.\n",
      "## Seed noise (LightGBM random_state 1–5)\n", S.round(3).to_markdown(index=False), "\n", summ.round(3).to_markdown()]
(config.REPORTS / "engine_e1_debug.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
