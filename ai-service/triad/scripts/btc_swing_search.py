"""Bitcoin swing search, step 1: broad baseline of rule families (no model).

Families: time-series momentum, Donchian breakout, large-day reversal. Decided at the trading-day
close, market entry next bar, stop s × daily ATR, exit after `hold` days. Costs: BTC CFD spread ×1.5
plus swap (long −30%/yr, short −10%/yr of price, per calendar night).
A config is "consistent" if avg R > 0 in BOTH OOS 2019–22 and VALID 2023–26. BTC lockbox untouched.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels
from tsr.swing import day_closes, donchian, momentum, reversal

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
bars = load_bars("BTCUSD")
cost = INSTRUMENTS["BTCUSD"]["cost"]
lv = build_levels(bars, round_step="pct:0.01")
d = day_closes(bars, lv)

GRID = []
GRID += [("MOM", momentum, p, h, s) for p, h, s in itertools.product([3, 7, 20, 60], [1, 3, 7], [2.0, 3.0])]
GRID += [("DON", donchian, p, h, s) for p, h, s in itertools.product([10, 20, 55], [3, 7, 15], [2.0, 3.0])]
GRID += [("REV", reversal, p, h, s) for p, h, s in itertools.product([1.5, 2.5], [1, 3], [2.0, 3.0])]

rows = []
for fam, fn, p, hold, s in GRID:
    o = fn(d, p, hold, s)
    t = simulate(bars, o, cost)
    t = t[t.filled]
    spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
    t = apply_swap(t, -30.0, -10.0)
    t["cost_r"] = spr / t.risk
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    t = t[t.entry_time >= pd.Timestamp("2019-01-01", tz="UTC")]
    for per, g in t.groupby("period"):
        rows.append({"family": fam, "param": p, "hold_d": hold, "stop_atr": s, "period": per, "trades": len(g),
                     "avg_r": g.r.mean(), "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)),
                     "gross_r": (g.r + g.cost_r + g.swap_r).mean(), "cost_r": g.cost_r.mean(), "swap_r": g.swap_r.mean(),
                     "long_avg_r": g.r[g.side > 0].mean(), "short_avg_r": g.r[g.side < 0].mean(),
                     "share_long": (g.side > 0).mean()})
res = pd.DataFrame(rows)
w = res.pivot_table(index=["family", "param", "hold_d", "stop_atr"], columns="period",
                    values=["trades", "avg_r", "t", "gross_r", "cost_r", "swap_r", "long_avg_r", "short_avg_r"])
w.columns = [f"{a} {b}" for a, b in w.columns]
w["consistent"] = (w["avg_r OOS 2019-22"] > 0) & (w["avg_r VALID 2023-26"] > 0)
fam_summary = res.groupby(["family", "period"]).agg(configs=("avg_r", "size"), mean_avg_r=("avg_r", "mean"),
                                                   share_positive=("avg_r", lambda x: (x > 0).mean())).unstack("period")
bh = d[d.ts >= pd.Timestamp("2019-01-01", tz="UTC")]
drift = {per: float(np.log(g.c.iloc[-1] / g.c.iloc[0])) for per, g in
         bh.groupby(np.where(bh.ts < SEL_END, "OOS 2019-22", "VALID 2023-26"))}
md = ["# Bitcoin swing search — step 1: rule families (no model)\n",
      f"Buy-and-hold log return: {', '.join(f'{k} {v:+.2f}' for k, v in drift.items())} (context for long-biased rules).\n",
      "## Family summary\n", fam_summary.round(3).to_markdown(),
      "\n## Configs positive in BOTH periods\n", w[w.consistent].round(3).to_markdown(),
      "\n## All configs\n", w.round(3).to_markdown()]
(config.REPORTS / "btc_swing_search.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[:5]))
