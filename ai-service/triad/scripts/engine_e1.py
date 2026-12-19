"""Engine phase E1 — sanity against v1.2 (gold, dev data, walk-forward 2019–2025). docs/ENGINE_DESIGN.md §3.

REF  v1.2 exactly as before: pipeline.build_trades → walk_forward → apply_v12 (top 5%, top 2% at 2×, ≤3 positions).
E1a  plumbing: the engine's LEVEL events (breaks) + engine label (template A) + the same v1.2 features and rule.
     PASS = ≥ 95% of v1.2's trades (entry bar, side) are also E1a trades, and vice versa, 2019–2025.
E1b  features: engine decision points from LEVEL breaks only (same-minute breaks merged) + engine features
     (context without level-specific fields, compact LEVEL block, level map, short range), same v1.2 rule.
     PASS = R per unit risk within ±10% of v1.2's in OOS 2019–22 and in VALID 2023–25.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.events import Ctx, all_events
from tsr.engine.features import add_range_arrays, row_features
from tsr.engine.label import template_a
from tsr.engine.points import LEVEL_GROUPS, cooldown, decision_points
from tsr.features import context_arrays, event_features
from tsr.pipeline import apply_v12, build_trades, walk_forward

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
days = {"OOS 2019-22": 0, "VALID 2023-26": 0}


def book(t, X):
    p, _ = walk_forward(t, X)
    ref = p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)]
    d = apply_v12(t, p, ref, bars, cost)
    return d[d.period != "train-only"]


def stats(d):
    rows = []
    for per, g in d.groupby("period"):
        eq = np.cumsum(g.pnl.to_numpy())
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        nd = g.entry_time.dt.normalize().nunique()
        rows.append({"period": per, "trades": len(g), "R_per_risk": g.pnl.sum() / g.w.sum(), "flat_avg_r": g.r.mean(),
                     "total_R": g.pnl.sum(), "max_dd_R": dd, "trades_per_active_day": len(g) / nd})
    return pd.DataFrame(rows).set_index("period")


# ---------------- REF: v1.2
t0, X0 = build_trades(bars, cal, cost, gi["round_step"], k=1.5)
ref = book(t0, X0)

# ---------------- engine events (LEVEL breaks)
ctx = Ctx(bars, cal, gi["round_step"])
ev = all_events(ctx, ["LEVEL"])
ev = ev[ev.type.str.endswith("break")].reset_index(drop=True)
arr = context_arrays(bars, ctx.lv)

# ---------------- E1a: v1.2 rows and features, engine label
e = ev.sort_values("i", kind="stable").reset_index(drop=True)
e["day"] = ctx.day[e.i.to_numpy()]
bb = e.groupby("day").cumcount().to_numpy()
grp = e.type.str.split("_").str[0].map(LEVEL_GROUPS).to_numpy()
Xa = event_features(arr, e.i.to_numpy(), e.side.to_numpy(), e.ref.to_numpy(), grp, bb)
ta = template_a(bars, cal, cost, e.i.to_numpy(), e.side.to_numpy(), ctx.atr_h1, ctx.day)
keep = ta.filled.to_numpy()
ta, Xa = ta[keep].reset_index(drop=True), Xa[keep].reset_index(drop=True)
e1a = book(ta, Xa)

# ---------------- E1b: engine decision points and features
kept = cooldown(ev, bars.index)
pts = decision_points(kept, ctx.day, ["LEVEL"])
add_range_arrays(arr, bars)
Xb = row_features(arr, pts)
tb = template_a(bars, cal, cost, pts.i.to_numpy(), pts.side.to_numpy(), ctx.atr_h1, ctx.day)
keep = tb.filled.to_numpy()
tb, Xb = tb[keep].reset_index(drop=True), Xb[keep].reset_index(drop=True)
e1b = book(tb, Xb)

# ---------------- comparisons
key = lambda d: set(zip(d.entry_idx.to_numpy(), d.side.to_numpy()))  # noqa: E731
kr, ka, kb = key(ref), key(e1a), key(e1b)
s_ref, s_a, s_b = stats(ref), stats(e1a), stats(e1b)
e1a_ref_in_a = len(kr & ka) / len(kr)
e1a_a_in_ref = len(kr & ka) / len(ka)
ratio_b = (s_b.R_per_risk / s_ref.R_per_risk)
pass_a = (e1a_ref_in_a >= 0.95) and (e1a_a_in_ref >= 0.95)
pass_b = bool(((ratio_b >= 0.9) & (ratio_b <= 1.1)).all())
md = ["# Engine E1 — sanity vs v1.2 (gold, dev data, walk-forward 2019–2025)\n", __doc__.replace("\n", "  \n"),
      f"Rows: v1.2 {len(t0):,} trades; E1a {len(ta):,}; E1b {len(tb):,} decision points "
      f"(from {len(ev):,} LEVEL break events).\n",
      "## v1.2 (reference)\n", s_ref.round(3).to_markdown(),
      "\n## E1a — plumbing\n", s_a.round(3).to_markdown(),
      f"\nTrade overlap: {e1a_ref_in_a:.1%} of v1.2's trades are in E1a; {e1a_a_in_ref:.1%} of E1a's are in v1.2. "
      f"**E1a {'PASS' if pass_a else 'FAIL'}** (need ≥ 95% both ways).\n",
      "## E1b — engine features, LEVEL only\n", s_b.round(3).to_markdown(),
      f"\nR per risk ÷ v1.2's: " + ", ".join(f"{k} {v:.2f}" for k, v in ratio_b.items()) +
      f". Trade overlap with v1.2: {len(kr & kb) / len(kr):.1%}. **E1b {'PASS' if pass_b else 'FAIL'}** (need 0.90–1.10 in both).\n"]
(config.REPORTS / "engine_e1.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
