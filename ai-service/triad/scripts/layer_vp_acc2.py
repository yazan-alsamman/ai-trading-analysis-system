"""VP acceptance with the better definitions from the screen: composite profiles (P1/P3/P5) and k = 2/3
consecutive M30 closes outside value → continuation. Exits: stop 2×H1 ATR, no TP, news / 16:55 NY.
Raw and walk-forward-model books (up to 3 positions). Both periods; daily correlation with v1.2.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels
from tsr.pipeline import trades_from_events, walk_forward
from tsr.portfolio import run_portfolio
from tsr.profile import day_profiles

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
day = lv["day"].to_numpy()
idx = bars.index
PROF = {L: day_profiles(bars, day, L) for L in (1, 3, 5)}
m30 = bars.resample("30min", label="left", closed="left").agg({"close": "last"}).dropna()
li = idx.searchsorted(m30.index + pd.Timedelta(minutes=30)) - 1
ok = (li > 0) & (li < len(bars) - 2)
m30, li = m30[ok], li[ok]
d30, c30 = day[li], m30.close.to_numpy()
v12 = pd.read_pickle(config.REPORTS / "gold_orb_news.pkl")["v12"]
v12_daily = v12.groupby(v12.entry_time.dt.date).pnl.sum()

rows, corr = [], {}
for L, k in itertools.product([1, 3, 5], [2, 3]):
    P = PROF[L]
    vah = np.array([P[d]["vah"] if d in P else np.nan for d in d30])
    val = np.array([P[d]["val"] if d in P else np.nan for d in d30])
    poc = np.array([P[d]["poc"] if d in P else np.nan for d in d30])
    width = vah - val
    pos = np.select([c30 > vah, c30 < val], [1, -1], 0)
    run = pos != 0
    for j in range(1, k):
        run &= np.r_[[False] * j, (pos[j:] == pos[:-j]) & (d30[j:] == d30[:-j])]
    df = pd.DataFrame({"j": np.flatnonzero(run), "s": pos[run], "d": d30[run]}).drop_duplicates(["d", "s"])
    j = df.j.to_numpy()
    ev = pd.DataFrame({"i": li[j], "kind": np.where(df.s > 0, "break_up", "break_down"),
                       "level": np.where(df.s > 0, vah[j], val[j]), "group": "VPACC", "level_col": "VPACC",
                       "va_width": width[j], "dist_poc": np.abs(c30[j] - poc[j])})
    t, X = trades_from_events(bars, cal, cost, ev, lv=lv, k=2.0)
    a_sig = t.sl_dist.to_numpy() / 2.0
    X["va_width_atr"] = t.va_width.to_numpy() / a_sig
    X["dist_poc_atr"] = t.dist_poc.to_numpy() / a_sig
    p, _ = walk_forward(t, X)
    oos = (t.period == "OOS 2019-22").to_numpy()
    ref = np.sort(p[oos & np.isfinite(p)])
    for top in (100, 50, 25):
        tt = t.assign(p_raw=p if top < 100 else 0.0)
        if top < 100:
            tt = tt.dropna(subset=["p_raw"])
            pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
            tt = tt[pct <= top]
        d = run_portfolio(tt, bars, cost, 3, "any")
        if top == 25:
            both = pd.concat([d.groupby(d.entry_time.dt.date).r.sum().rename("vp"), v12_daily.rename("v12")], axis=1).fillna(0)
            corr[f"P{L} k{k}"] = both.corr().iloc[0, 1]
        for per, g in d[d.period != "train-only"].groupby("period"):
            eq = g.r.cumsum().to_numpy()
            mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
            yrs = 4.0 if per.startswith("OOS") else 3.02
            rows.append({"profile": f"P{L}", "k": k, "top": f"{top}%", "period": per, "trades": len(g),
                         "per_day": len(g) / (yrs * 260), "avg_r": g.r.mean(),
                         "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)), "R_year": g.r.sum() / yrs, "max_dd": mdd})
res = pd.DataFrame(rows).pivot_table(index=["profile", "k", "top"], columns="period", sort=False,
                                     values=["trades", "per_day", "avg_r", "t", "R_year", "max_dd"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# VP acceptance, better definitions — trade + model (gold)\n", res.round(3).to_markdown(),
      "\n## Daily-PnL correlation with v1.2 (top 25%)\n", pd.Series(corr).round(3).to_frame("corr").to_markdown()]
(config.REPORTS / "layer_vp_acc2.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
