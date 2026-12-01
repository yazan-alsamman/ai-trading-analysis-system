"""Nasdaq v1.2-style tuning, chosen on OOS 2019–22 only (VALID 2023–26 alongside). Same steps that shaped gold v1.2.

Own walk-forward model on all Nasdaq level breaks (stop 1.5×H1 ATR, no TP, news / 16:55 NY exits).
Grid: selection depth (top 2 / 5 / 10 / 20%) × max open positions (1 / 3) × session (all hours / US hours 08:00–16:00 NY)
× sizing (flat / top-2% at 2×). Ranked by OOS return ÷ max drawdown.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.pipeline import build_trades, walk_forward
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
nq = load_bars("NAS100")
ni = INSTRUMENTS["NAS100"]
cost = ni["cost"]
t, X = build_trades(nq, cal, cost, ni["round_step"], k=1.5)
p, _ = walk_forward(t, X)
t["p_raw"] = p
t = t.dropna(subset=["p_raw"])
t = t[t.period != "train-only"]
ref = np.sort(t.loc[t.period == "OOS 2019-22", "p_raw"].to_numpy())
t["pct"] = 100 * (1 - np.searchsorted(ref, t.p_raw.to_numpy(), side="right") / len(ref))
nyh = t.entry_time.dt.tz_convert("America/New_York").dt.hour
t["us_hours"] = (nyh >= 8) & (nyh < 16)

rows = []
for top, mp, sess, sizing in itertools.product([2, 5, 10, 20], [1, 3], ["all", "US"], ["flat", "2x top2"]):
    c = t[t.pct <= top]
    if sess == "US":
        c = c[c.us_hours]
    c = c.assign(w=np.where((sizing == "2x top2") & (c.pct <= 2), 2.0, 1.0))
    d = run_portfolio(c, nq, cost, mp, "any")
    d = d.merge(c[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]), on=["entry_idx", "side"])
    for per, g in d.groupby("period"):
        pnl = (g.w * g.r).to_numpy()
        eq = np.cumsum(pnl)
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        rows.append({"top": top, "max_pos": mp, "session": sess, "sizing": sizing, "period": per, "trades": len(g),
                     "per_day": len(g) / (yrs * 260), "R_per_risk": pnl.sum() / g.w.sum(),
                     "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)), "R_year": pnl.sum() / yrs, "max_dd": mdd,
                     "ret_over_dd": pnl.sum() / abs(mdd) if mdd < 0 else np.inf})
res = pd.DataFrame(rows).pivot_table(index=["top", "max_pos", "session", "sizing"], columns="period",
                                     values=["trades", "per_day", "R_per_risk", "t", "R_year", "max_dd", "ret_over_dd"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res = res.sort_values("ret_over_dd OOS 2019-22", ascending=False)
best = res.index[0]
c = t[t.pct <= best[0]]
if best[2] == "US":
    c = c[c.us_hours]
c = c.assign(w=np.where((best[3] == "2x top2") & (c.pct <= 2), 2.0, 1.0))
d = run_portfolio(c, nq, cost, best[1], "any").merge(c[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]),
                                                    on=["entry_idx", "side"])
yearly = d.assign(pnl=d.w * d.r).groupby(d.entry_time.dt.year).pnl.sum()
md = ["# Nasdaq v1.2-style tuning (chosen on OOS 2019–22)\n", res.head(20).round(3).to_markdown(),
      f"\n## Best on OOS: top {best[0]}%, max {best[1]} positions, session {best[2]}, sizing {best[3]} — R per year\n",
      yearly.round(1).to_frame("R").to_markdown()]
(config.REPORTS / "nasdaq_tune.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
