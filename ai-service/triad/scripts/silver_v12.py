"""Silver under the v1.2 pipeline: (1) gold model transferred as-is, (2) silver's own model.

Walk-forward everywhere: silver trades in year Y are scored by models trained only on data before Y.
The stop multiple k is varied because silver's spread is large relative to its volatility.
Choices are judged on OOS 2019–22; VALID 2023–26 is read alongside. Silver's lockbox is untouched.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.pipeline import apply_v12, build_trades, period_stats, score_with, walk_forward

DAYS = {"OOS 2019-22": 1040, "VALID 2023-26": 790}
cal = cal_mod.load()

gold = load_bars("XAUUSD")
gi = INSTRUMENTS["XAUUSD"]
tg, Xg = build_trades(gold, cal, gi["cost"], gi["round_step"], k=1.5)
pg, models_g = walk_forward(tg, Xg)
ref_gold = pg[(tg.period == "OOS 2019-22").to_numpy()]
check = period_stats(apply_v12(tg, pg, ref_gold, gold, gi["cost"]), DAYS)

silver = load_bars("XAGUSD")
si = INSTRUMENTS["XAGUSD"]
cs = si["cost"]
rows, unf = [], []
for k in (1.5, 2.5, 4.0):
    ts, Xs = build_trades(silver, cal, cs, si["round_step"], k=k)
    spr = cs.effective_spread(silver["spread"].to_numpy()[ts.entry_idx.to_numpy()])
    ts["cost_r"] = (spr + cs.slip_market + cs.slip_stop + 2 * cs.commission_per_unit_side) / ts.risk
    for per, g in ts[ts.period != "train-only"].groupby("period"):
        unf.append({"k": k, "period": per, "trades": len(g), "avg_r": g.r.mean(), "cost_r": g.cost_r.mean(),
                    "gross_edge_r": (g.r + g.cost_r).mean()})
    oos = (ts.period == "OOS 2019-22").to_numpy()
    p_tr = score_with(models_g, ts, Xs)
    p_own, _ = walk_forward(ts, Xs)
    variants = {
        "gold model, gold thresholds": (p_tr, ref_gold),
        "gold model, silver percentiles": (p_tr, p_tr[oos]),
        "silver own model": (p_own, p_own[oos]),
    }
    for name, (p, ref) in variants.items():
        d = apply_v12(ts, p, ref, silver, cs)
        if d.empty:
            continue
        st = period_stats(d[d.period != "train-only"], DAYS)
        for per, r in st.iterrows():
            rows.append({"k": k, "variant": name, "period": per, **r.to_dict()})

res = pd.DataFrame(rows).pivot_table(index=["k", "variant"], columns="period", sort=False,
                                     values=["R_per_risk", "total_R", "max_dd_R", "per_day", "t_flat"])
res.columns = [f"{a} {b}" for a, b in res.columns]
unf = pd.DataFrame(unf).pivot_table(index="k", columns="period", values=["avg_r", "cost_r", "gross_edge_r", "trades"])
unf.columns = [f"{a} {b}" for a, b in unf.columns]
md = ["# Silver (XAGUSD) under the v1.2 pipeline\n",
      "## Pipeline check: gold reproduces v1.2\n", check.round(3).to_markdown(),
      "\n## All silver breaks, no model (cost_r = average cost per trade in R)\n", unf.round(3).to_markdown(),
      "\n## v1.2 rules on silver (top 5%, top 2% at 2×, up to 3 positions)\n", res.round(3).to_markdown()]
(config.REPORTS / "silver_v12.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
