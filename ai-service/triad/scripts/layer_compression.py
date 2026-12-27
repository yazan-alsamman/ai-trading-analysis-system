"""Compression-day breakout (Toby Crabel family) as a trade on gold.

Setup day d-1 (completed): NR7 (narrowest range of 7 days), NR4, INSIDE (inside day d-2), NR7∪INSIDE, NR4∪INSIDE.
Day d: first M1 close beyond day d-1's high (long) or low (short), from 30 min after the reopen, one per day.
Exits: stop k × H1 ATR from entry (k = 1.5 / 2) or the opposite side of day d-1's range ('range stop'),
no TP, close 5 min before USD high news or 16:55 NY. Costs: FxPro Raw. Raw rules (no model: too few events).
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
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
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
idx = bars.index
c = bars.close.to_numpy()

g = bars.groupby(day)
D = pd.DataFrame({"h": g.high.max(), "l": g.low.min()})
D["rng"] = D.h - D.l
D["NR7"] = D.rng == D.rng.rolling(7).min()
D["NR4"] = D.rng == D.rng.rolling(4).min()
D["INSIDE"] = (D.h < D.h.shift()) & (D.l > D.l.shift())
D["NR7|INSIDE"] = D.NR7 | D.INSIDE
D["NR4|INSIDE"] = D.NR4 | D.INSIDE
prev = D.shift(1)
ph, pl = prev.h.reindex(day).to_numpy(), prev.l.reindex(day).to_numpy()
v12 = pd.read_pickle(config.REPORTS / "gold_orb_news.pkl")["v12"]
v12_daily = v12.groupby(v12.entry_time.dt.date).pnl.sum()

rows, corr, yearly = [], {}, {}
for setup, stop in itertools.product(["NR7", "NR4", "INSIDE", "NR7|INSIDE", "NR4|INSIDE"], ["1.5 ATR", "2 ATR", "range"]):
    pf = prev[setup].reindex(day).to_numpy().astype(bool) & np.isfinite(ph)
    up = pf & (c > ph) & (mins >= 30) & (mins < 22 * 60)
    dn = pf & (c < pl) & (mins >= 30) & (mins < 22 * 60)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
    ev["d"] = day[ev.i.to_numpy()]
    ev = ev.sort_values("i").drop_duplicates("d")
    si, side = ev.i.to_numpy(), ev.s.to_numpy()
    if stop == "range":
        sl_dist = np.where(side > 0, c[si] - pl[si], ph[si] - c[si])
    else:
        sl_dist = float(stop.split()[0]) * atr[si]
    o = pd.DataFrame({"ts": idx[si], "side": side, "entry_type": "market", "sl_dist": sl_dist, "tp_r": np.nan,
                      "force_exit_ts": day_end_utc(day[si])})
    nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = pd.DatetimeIndex(o.force_exit_ts)
    o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, o, cost)
    t = t[t.filled & (t.entry_time >= START)].copy()
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    p = run_portfolio(t.assign(p_raw=0.0), bars, cost, 3, "any")
    key = (setup, stop)
    yearly[key] = p.groupby(p.entry_time.dt.year).r.sum()
    if stop == "2 ATR":
        both = pd.concat([p.groupby(p.entry_time.dt.date).r.sum().rename("x"), v12_daily.rename("v12")], axis=1).fillna(0)
        corr[setup] = both.corr().iloc[0, 1]
    for per, gg in p.groupby("period"):
        eq = gg.r.cumsum().to_numpy()
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        rows.append({"setup": setup, "stop": stop, "period": per, "trades": len(gg), "per_week": len(gg) / (yrs * 52),
                     "win_rate": (gg.r > 0).mean(), "avg_r": gg.r.mean(),
                     "t": gg.r.mean() / gg.r.std(ddof=1) * np.sqrt(len(gg)), "R_year": gg.r.sum() / yrs, "max_dd": mdd})
res = pd.DataFrame(rows).pivot_table(index=["setup", "stop"], columns="period", sort=False,
                                     values=["trades", "per_week", "win_rate", "avg_r", "t", "R_year", "max_dd"])
res.columns = [f"{a} {b}" for a, b in res.columns]
yr = pd.DataFrame(yearly).T
md = ["# Compression-day breakout (NR7 / NR4 / inside day) — gold\n", res.round(3).to_markdown(),
      "\n## R per year\n", yr.round(1).to_markdown(),
      "\n## Daily-PnL correlation with v1.2 (2 ATR stop)\n", pd.Series(corr).round(3).to_frame("corr").to_markdown()]
(config.REPORTS / "layer_compression.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
