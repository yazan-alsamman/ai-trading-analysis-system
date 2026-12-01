"""NQ v1 step 1 — exit plans for the same entries (own model top 2%), chosen on OOS 2019–22.

Grid: stop k × H1 ATR (1.0 / 1.5 / 2.0) × target (none / 2R / 3R) × news (close 5 min before USD high news
vs hold through it; always flat by 16:55 NY). Book: up to 3 positions, 1R each.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import day_end_utc, htf_atr
from tsr.pipeline import build_trades, walk_forward
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
nq = load_bars("NAS100")
ni = INSTRUMENTS["NAS100"]
cost = ni["cost"]
atr = htf_atr(nq, "1h", 24).to_numpy()
t, X = build_trades(nq, cal, cost, ni["round_step"], k=1.5)
p, _ = walk_forward(t, X)
t["p_raw"] = p
t = t.dropna(subset=["p_raw"])
t = t[t.period != "train-only"].reset_index(drop=True)
ref = np.sort(t.loc[t.period == "OOS 2019-22", "p_raw"].to_numpy())
pct = 100 * (1 - np.searchsorted(ref, t.p_raw.to_numpy(), side="right") / len(ref))
sel = t[pct <= 2].reset_index(drop=True)
day_end = day_end_utc(sel.day.to_numpy())

rows, yearly = [], {}
for k, tp, news in itertools.product([1.0, 1.5, 2.0], [np.nan, 2.0, 3.0], ["exit before news", "hold through news"]):
    o = sel[["ts", "side", "entry_type", "sig_i", "period", "p_raw"]].copy()
    o["sl_dist"] = k * atr[sel.sig_i.to_numpy()]
    o["tp_r"] = tp
    o["force_exit_ts"] = sel.force_exit_ts.to_numpy() if news.startswith("exit") else day_end
    tt = simulate(nq, o, cost)
    tt = tt[tt.filled]
    d = run_portfolio(tt, nq, cost, 3, "any")
    key = (k, "none" if np.isnan(tp) else f"{tp:g}R", news)
    yearly[key] = d.groupby(d.entry_time.dt.year).r.sum()
    for per, g in d.groupby("period"):
        eq = g.r.cumsum().to_numpy()
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        rows.append({"stop_k": k, "target": key[1], "news": news, "period": per, "trades": len(g), "avg_r": g.r.mean(),
                     "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)), "R_year": g.r.sum() / yrs, "max_dd": mdd,
                     "ret_over_dd": g.r.sum() / abs(mdd) if mdd < 0 else np.inf})
res = pd.DataFrame(rows).pivot_table(index=["stop_k", "target", "news"], columns="period",
                                     values=["trades", "avg_r", "t", "R_year", "max_dd", "ret_over_dd"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res = res.sort_values("ret_over_dd OOS 2019-22", ascending=False)
marg = []
for col in ("stop_k", "target", "news"):
    r_ = pd.DataFrame(rows)
    m = r_.groupby([col, "period"]).avg_r.mean().unstack("period")
    m.index = [f"{col} = {x}" for x in m.index]
    marg.append(m)
md = ["# NQ v1 — exit plans (same entries: own model top 2%)\n", "## Average effect of each setting (avg R)\n",
      pd.concat(marg).round(3).to_markdown(), "\n## All plans, sorted by OOS return ÷ max DD\n", res.round(3).to_markdown(),
      "\n## R per year, top 5 plans\n", pd.DataFrame(yearly).T.loc[list(res.index[:5])].round(1).to_markdown()]
(config.REPORTS / "nasdaq_exits.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
