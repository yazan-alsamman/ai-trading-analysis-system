"""Batch 3 passers as trades (gold): daily/weekly compression breakouts and wide-range continuation.

Setups (prior completed day/week facts only):
  NR7        prior day narrowest of 7 → first M1 close beyond its range today
  NR7-ID     NR7 and inside day
  NWEEK      prior week narrowest of 4 → first close beyond its range this week
  VOLC       daily ATR5/ATR20 ≤ 0.75 → first close beyond the prior day's range
  WIDE       prior day range ≥ 1.8 ATR, closed in its top/bottom 25% → that direction at 02:59 NY
  COMPRESS   union of NR7, NWEEK and VOLC breakouts (first per day)
Exits: bracket SL 1×H1 ATR with TP 1R or 1.5R; close by 16:55 NY / 5 min before USD high news (day trades),
or hold ≤ 48h with swap. Book: up to 3 positions. Both periods + R per year + correlation with v1.2.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import build_levels, day_end_utc, htf_atr
from tsr.portfolio import run_portfolio

START = pd.Timestamp("2019-01-01", tz="UTC")
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
idx = bars.index
c = bars.close.to_numpy()
ny = idx.tz_convert("America/New_York")
nym = ny.hour * 60 + ny.minute
hours = (mins >= 30) & (mins < 22 * 60)

g = bars.groupby(day)
D = pd.DataFrame({"o": g.open.first(), "h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
D["rng"] = D.h - D.l
pc = D.c.shift()
tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
D["atr14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
D["nr7"] = D.rng == D.rng.rolling(7).min()
D["inside"] = (D.h < D.h.shift()) & (D.l > D.l.shift())
D["volc"] = tr.rolling(5).mean() / tr.rolling(20).mean() <= 0.75
D["clv"] = (D.c - D.l) / D.rng.replace(0, np.nan)
D["wide"] = D.rng >= 1.8 * D.atr14.shift(1)
P = D.shift(1)
pr = lambda col: P[col].reindex(day).to_numpy()  # noqa: E731
gw = bars.groupby(week)
W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
W["nr4"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
PW = W.shift(1)


def breaks(hi, lo, active, group) -> pd.DataFrame:
    up, dn = active & (c > hi), active & (c < lo)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
    ev["g"] = group[ev.i.to_numpy()]
    return ev.sort_values("i").drop_duplicates("g")[["i", "s"]]


EV = {
    "NR7": breaks(pr("h"), pr("l"), hours & (pr("nr7") == True), day),  # noqa: E712
    "NR7-ID": breaks(pr("h"), pr("l"), hours & (pr("nr7") == True) & (pr("inside") == True), day),  # noqa: E712
    "NWEEK": breaks(PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(),
                    hours & (PW.nr4.reindex(week).to_numpy() == True), week),  # noqa: E712
    "VOLC": breaks(pr("h"), pr("l"), hours & (pr("volc") == True), day),  # noqa: E712
}
at = np.flatnonzero(nym == 179)
clv = pr("clv")
ws = np.select([clv >= 0.75, clv <= 0.25], [1, -1], 0)
m = (pr("wide") == True)[at] & (ws[at] != 0)  # noqa: E712
EV["WIDE"] = pd.DataFrame({"i": at[m], "s": ws[at][m]})
comp = pd.concat([EV["NR7"], EV["NWEEK"], EV["VOLC"]]).sort_values("i")
comp["d"] = day[comp.i.to_numpy()]
EV["COMPRESS (NR7∪NWEEK∪VOLC)"] = comp.drop_duplicates("d")[["i", "s"]]

v12 = pd.read_pickle(config.REPORTS / "gold_orb_news.pkl")["v12"]
v12_daily = v12.groupby(v12.entry_time.dt.date).pnl.sum()
rows, yearly, corr = [], {}, {}
for (name, ev), (hold, tp) in itertools.product(EV.items(), [("day", 1.0), ("day", 1.5), ("48h", 1.0), ("48h", 1.5)]):
    si, side = ev.i.to_numpy(), ev.s.to_numpy()
    k = (si < len(bars) - 2) & np.isfinite(atr[si])
    si, side = si[k], side[k]
    fe = day_end_utc(day[si]) if hold == "day" else idx[si] + pd.Timedelta(hours=48)
    o = pd.DataFrame({"ts": idx[si], "side": side, "entry_type": "market", "sl_dist": atr[si], "tp_r": tp,
                      "force_exit_ts": fe})
    if hold == "day":
        nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
        f = pd.DatetimeIndex(o.force_exit_ts)
        o["force_exit_ts"] = f.where(~np.asarray(nxt.notna() & (nxt < f)), nxt)
    t = simulate(bars, o, cost)
    t = apply_swap(t[t.filled], -6.3, 1.6)
    t = t[t.entry_time >= START].copy()
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    p = run_portfolio(t.assign(p_raw=0.0), bars, cost, 3, "any")
    key = (name, hold, f"TP {tp}R")
    yearly[key] = p.groupby(p.entry_time.dt.year).r.sum()
    if hold == "day" and tp == 1.0:
        both = pd.concat([p.groupby(p.entry_time.dt.date).r.sum().rename("x"), v12_daily.rename("v12")], axis=1).fillna(0)
        corr[name] = both.corr().iloc[0, 1]
    for per, gg in p.groupby("period"):
        eq = gg.r.cumsum().to_numpy()
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        rows.append({"setup": name, "hold": hold, "tp": f"{tp}R", "period": per, "trades": len(gg),
                     "per_week": len(gg) / (yrs * 52), "win": (gg.r > 0).mean(), "avg_r": gg.r.mean(),
                     "t": gg.r.mean() / gg.r.std(ddof=1) * np.sqrt(len(gg)), "R_year": gg.r.sum() / yrs, "max_dd": mdd})
res = pd.DataFrame(rows).pivot_table(index=["setup", "hold", "tp"], columns="period", sort=False,
                                     values=["trades", "per_week", "win", "avg_r", "t", "R_year", "max_dd"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# Batch 3 passers as trades (gold)\n", res.round(3).to_markdown(),
      "\n## R per year\n", pd.DataFrame(yearly).T.round(1).to_markdown(),
      "\n## Daily-PnL correlation with v1.2 (day, TP 1R)\n", pd.Series(corr).round(3).to_frame("corr").to_markdown()]
(config.REPORTS / "layer_batch3.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
