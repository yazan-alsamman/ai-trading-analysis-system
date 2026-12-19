"""Bitcoin (FxPro BITCOIN CFD) under the v1.2 pipeline: gold model transferred and BTC's own model.

Same levels (round levels ≈1% of price), stop k×H1 ATR, no TP, exit 5 min before USD high news or
16:55 NY (every day, weekends included). Walk-forward; judged on OOS 2019–22, VALID 2023–26 alongside.
The BTC lockbox (2026-01-10 →) is untouched.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import build_from_driver, load_bars
from tsr.levels import htf_atr
from tsr.pipeline import apply_v12, build_trades, period_stats, score_with, walk_forward

DAYS = {"OOS 2019-22": 1461, "VALID 2023-26": 1105}   # calendar days: BTC trades every day
cal = cal_mod.load()

gi = INSTRUMENTS["XAUUSD"]
gold = load_bars("XAUUSD")
tg, Xg = build_trades(gold, cal, gi["cost"], gi["round_step"], k=1.5)
pg, models_g = walk_forward(tg, Xg)
ref_gold = pg[(tg.period == "OOS 2019-22").to_numpy()]

print(build_from_driver("BTCUSD", "BITCOIN"), flush=True)
bars = load_bars("BTCUSD")
bi = INSTRUMENTS["BTCUSD"]
c = bi["cost"]
a = htf_atr(bars, "1h", 24)
regime = pd.DataFrame({"price": bars.close.groupby(bars.index.year).median(),
                       "spread": bars.spread.groupby(bars.index.year).median(),
                       "h1_atr": a.groupby(a.index.year).median()})
regime["spread_vs_atr_%"] = 100 * regime.spread / regime.h1_atr

rows, unf, yearly = [], [], {}
for k in (1.5, 2.5):
    ts, Xs = build_trades(bars, cal, c, bi["round_step"], k=k)
    ts["cost_r"] = c.effective_spread(bars.spread.to_numpy()[ts.entry_idx.to_numpy()]) / ts.risk
    for per, g in ts[ts.period != "train-only"].groupby("period"):
        unf.append({"k": k, "period": per, "breaks": len(g), "avg_r": g.r.mean(), "cost_r": g.cost_r.mean(),
                    "gross_edge_r": (g.r + g.cost_r).mean()})
    oos = (ts.period == "OOS 2019-22").to_numpy()
    p_tr = score_with(models_g, ts, Xs)
    p_own, _ = walk_forward(ts, Xs)
    for name, (p, ref) in {"gold model": (p_tr, ref_gold), "BTC own model": (p_own, p_own[oos])}.items():
        d = apply_v12(ts, p, ref, bars, c)
        yearly[(k, name)] = d.groupby(d.entry_time.dt.year).pnl.sum()
        for per, r in period_stats(d[d.period != "train-only"], DAYS).iterrows():
            rows.append({"k": k, "model": name, "period": per, **r.to_dict()})
    print("k", k, "done", flush=True)

res = pd.DataFrame(rows).pivot_table(index=["k", "model"], columns="period", sort=False,
                                     values=["R_per_risk", "total_R", "max_dd_R", "per_day", "t_flat"])
res.columns = [f"{a_} {b_}" for a_, b_ in res.columns]
unf = pd.DataFrame(unf).pivot_table(index="k", columns="period", values=["breaks", "avg_r", "cost_r", "gross_edge_r"])
unf.columns = [f"{a_} {b_}" for a_, b_ in unf.columns]
yr = pd.DataFrame(yearly)
yr.columns = [f"k{k_} {m}" for k_, m in yr.columns]
md = ["# Bitcoin under the v1.2 pipeline\n",
      "## Market regime by year (dev)\n", regime.round(2).to_markdown(),
      "\n## All breaks, no model\n", unf.round(3).to_markdown(),
      "\n## v1.2 rules (top 5%, top 2% at 2×, up to 3 positions)\n", res.round(3).to_markdown(),
      "\n## Total R per year (v1.2 rules)\n", yr.round(1).to_markdown()]
(config.REPORTS / "btc_v12.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
