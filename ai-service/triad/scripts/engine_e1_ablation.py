"""E1b failed (engine features on LEVEL breaks ≈ half of v1.2's R per risk, beyond seed noise). Which change hurts?

A  v1.2 rows (one per level event)   + v1.2 features                         (= v1.2)
B  merged rows (one per minute/side) + v1.2 features of the strongest level event
C  v1.2 rows                         + engine features (event block values from that row's own event)
D  merged rows                       + engine features                       (= E1b)
Each with LightGBM seeds 0, 1, 2 (mean reported); same v1.2 rule (top 5%, top 2% 2×, ≤3 positions).
"""
import numpy as np
import pandas as pd

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.events import Ctx, all_events
from tsr.engine.features import add_range_arrays, context_features, row_features
from tsr.engine.label import template_a
from tsr.engine.points import LEVEL_GROUPS, cooldown, decision_points
from tsr.features import context_arrays, event_features

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
ctx = Ctx(bars, cal, gi["round_step"])
arr = add_range_arrays(context_arrays(bars, ctx.lv), bars)
ev = all_events(ctx, ["LEVEL"])
ev = ev[ev.type.str.endswith("break")].sort_values("i", kind="stable").reset_index(drop=True)
ev["day"] = ctx.day[ev.i.to_numpy()]
ev["bb"] = ev.groupby("day").cumcount()
ev["grp"] = ev.type.str.split("_").str[0].map(LEVEL_GROUPS)


def labelled(i, side, X):
    t = template_a(bars, cal, cost, i, side, ctx.atr_h1, ctx.day)
    k = t.filled.to_numpy()
    return t[k].reset_index(drop=True), X[k].reset_index(drop=True)


# rows
pts = decision_points(cooldown(ev[["i", "side", "family", "type", "strength", "ref"]], bars.index), ctx.day, ["LEVEL"])
strongest = ev.sort_values("strength", ascending=False).drop_duplicates(["i", "side"]).set_index(["i", "side"])
rep = strongest.loc[list(zip(pts.i, pts.side))].reset_index()

v12 = lambda e: event_features(arr, e.i.to_numpy(), e.side.to_numpy(), e.ref.to_numpy(), e.grp.to_numpy(),  # noqa: E731
                               e.bb.to_numpy())
XA = v12(ev)
XB = v12(rep)
XD = row_features(arr, pts)
blk = pts.set_index(["i", "side"]).loc[list(zip(ev.i, ev.side))].reset_index(drop=True)
blk["s_LEVEL"] = ev.strength.to_numpy()
blk["lvl_group"] = ev.grp.to_numpy()
blk["lvl_breaks_before"] = ev.bb.to_numpy()
XC = pd.concat([context_features(arr, ev.i.to_numpy(), ev.side.to_numpy()).reset_index(drop=True), blk], axis=1)

sets = {"A v1.2 rows + v1.2 features": labelled(ev.i.to_numpy(), ev.side.to_numpy(), XA),
        "B merged rows + v1.2 features": labelled(rep.i.to_numpy(), rep.side.to_numpy(), XB),
        "C v1.2 rows + engine features": labelled(ev.i.to_numpy(), ev.side.to_numpy(), XC),
        "D merged rows + engine features (E1b)": labelled(pts.i.to_numpy(), pts.side.to_numpy(), XD)}
rows = []
for seed in (0, 1, 2):
    pl.PARAMS["random_state"] = seed
    for name, (t, X) in sets.items():
        p, _ = pl.walk_forward(t, X)
        ref = p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)]
        d = pl.apply_v12(t, p, ref, bars, cost)
        d = d[d.period != "train-only"]
        for per, g in d.groupby("period"):
            rows.append({"variant": name, "seed": seed, "period": per, "trades": len(g),
                         "R_per_risk": g.pnl.sum() / g.w.sum()})
pl.PARAMS.pop("random_state")
R = pd.DataFrame(rows)
T = R.pivot_table(index="variant", columns="period", values="R_per_risk", aggfunc=["mean", "min", "max"])
N = R.pivot_table(index="variant", columns="period", values="trades", aggfunc="mean")
md = ["# Engine E1b ablation — rows vs features\n", __doc__.replace("\n", "  \n"),
      f"Rows: A/C {len(sets['A v1.2 rows + v1.2 features'][0]):,}; B/D {len(sets['B merged rows + v1.2 features'][0]):,}.\n",
      "## R per unit risk (seeds 0–2)\n", T.round(3).to_markdown(), "\n## Trades (mean)\n", N.round(0).to_markdown()]
(config.REPORTS / "engine_e1_ablation.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
