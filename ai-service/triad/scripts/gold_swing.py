"""Idea 2 — gold multi-day trend following (Donchian), the classic CTA edge on commodities.

Decided at the trading-day close, market entry next bar, stop s × daily ATR, exit after `hold` days.
Costs: FxPro Raw (v1.2 model) + swap (GOLD: long ≈ −$0.69/oz/night ≈ −6.3%/yr; short ≈ +$0.17 ≈ +1.6%/yr credit).
Compared with entering EVERY day in the same direction with the same exits (is it more than drift?).
Book: up to 3 open positions. Both periods shown; daily correlation with v1.2.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels
from tsr.portfolio import run_portfolio
from tsr.swing import _orders, day_closes, donchian_regime

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
START = pd.Timestamp("2019-01-01", tz="UTC")
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
d = day_closes(bars, build_levels(bars, round_step=gi["round_step"]))
v12 = pd.read_pickle(config.REPORTS / "gold_orb_news.pkl")["v12"]
v12_daily = v12.groupby(v12.entry_time.dt.date).pnl.sum()


def run(o: pd.DataFrame) -> pd.DataFrame:
    t = simulate(bars, o, cost)
    t = apply_swap(t[t.filled], -6.3, 1.6)
    t = t[t.entry_time >= START].copy()
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    t["p_raw"] = 0.0
    return t


rows, corr = [], {}
for n, hold, s, regime, sides in itertools.product([10, 20, 55], [7, 15], [2.0, 3.0], ["none", "cross"], ["long+short", "long"]):
    t = run(donchian_regime(d, n, hold, s, regime, sides == "long+short"))
    base = {sd: run(_orders(d, np.full(len(d), sd), s, hold, "ALL")).groupby("period").r.mean() for sd in (1, -1)}
    p = run_portfolio(t, bars, cost, 3, "any")
    key = (n, hold, s, regime, sides)
    if (n, hold, s) == (20, 15, 2.0) and regime == "none":
        both = pd.concat([p.groupby(p.entry_time.dt.date).r.sum().rename("swing"), v12_daily.rename("v12")], axis=1).fillna(0)
        corr[sides] = both.corr().iloc[0, 1]
    for per, g in p.groupby("period"):
        eq = g.r.cumsum().to_numpy()
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        raw = t[t.period == per]
        excess = np.mean([raw[raw.side == sd].r.mean() - base[sd][per] for sd in (1, -1) if (raw.side == sd).any()])
        rows.append({"N": n, "hold": hold, "stop": s, "regime": regime, "sides": sides, "period": per,
                     "trades": len(g), "avg_r": g.r.mean(), "R_year": g.r.sum() / yrs, "max_dd": mdd,
                     "ret_over_dd": g.r.sum() / abs(mdd) if mdd < 0 else np.inf,
                     "excess_vs_everyday": excess, "short_R": g.r[g.side < 0].sum()})
res = pd.DataFrame(rows)
w = res.pivot_table(index=["N", "hold", "stop", "regime", "sides"], columns="period",
                    values=["trades", "avg_r", "R_year", "max_dd", "ret_over_dd", "excess_vs_everyday", "short_R"])
w.columns = [f"{a} {b}" for a, b in w.columns]
w["both_pos"] = (w["avg_r OOS 2019-22"] > 0) & (w["avg_r VALID 2023-26"] > 0)
fam = res.groupby(["sides", "period"]).agg(configs=("avg_r", "size"), mean_avg_r=("avg_r", "mean"),
                                          share_pos=("avg_r", lambda x: (x > 0).mean()),
                                          mean_excess=("excess_vs_everyday", "mean")).unstack("period")
md = ["# Idea 2 — gold multi-day trend (Donchian), with swap\n",
      "## Family summary\n", fam.round(3).to_markdown(),
      "\n## Configs (sorted by OOS return ÷ max DD)\n", w.sort_values("ret_over_dd OOS 2019-22", ascending=False).round(2).to_markdown(),
      "\n## Daily-PnL correlation with v1.2 (N20, hold 15, stop 2)\n", pd.Series(corr).round(3).to_frame("corr").to_markdown()]
(config.REPORTS / "gold_swing.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[:2]))
print(w.sort_values("ret_over_dd OOS 2019-22", ascending=False).head(15).round(2).to_markdown())
print(md[-1])
