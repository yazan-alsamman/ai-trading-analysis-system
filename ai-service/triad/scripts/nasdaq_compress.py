"""COMPRESS-BO on Nasdaq as a trade (same rules as gold's candidate), plus overlap with NQ v1.

NR7 / narrow week (NR4) / ATR5÷ATR20 ≤ 0.75 → first M1 close beyond the prior day's (week's) range, one per day.
Exits: SL 1×H1 ATR, TP 1R / 1.5R, close by 16:55 NY (day) or ≤ 48h with Nasdaq swap
(FxPro #USNDAQ100: long ≈ −8.5%/yr, short ≈ +1.5%/yr). Book ≤ 3 positions. Both periods.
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
nq = load_bars("NAS100")
ni = INSTRUMENTS["NAS100"]
cost = ni["cost"]
lv = build_levels(nq, round_step=ni["round_step"])
atr = htf_atr(nq, "1h", 24).to_numpy()
mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
idx = nq.index
c = nq.close.to_numpy()
hours = (mins >= 30) & (mins < 22 * 60)
g = nq.groupby(day)
D = pd.DataFrame({"h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
D["rng"] = D.h - D.l
pc = D.c.shift()
tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
D["nr7"] = D.rng == D.rng.rolling(7).min()
D["volc"] = tr.rolling(5).mean() / tr.rolling(20).mean() <= 0.75
P = D.shift(1)
gw = nq.groupby(week)
W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
W["nr4"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
PW = W.shift(1)
ph, pl = P.h.reindex(day).to_numpy(), P.l.reindex(day).to_numpy()


def brk(hi, lo, active, grp):
    up, dn = active & (c > hi), active & (c < lo)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
    ev["g"] = grp[ev.i.to_numpy()]
    return ev.sort_values("i").drop_duplicates("g")[["i", "s"]]


ev = pd.concat([brk(ph, pl, hours & (P.nr7.reindex(day).to_numpy() == True), day),  # noqa: E712
                brk(PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(),
                    hours & (PW.nr4.reindex(week).to_numpy() == True), week),  # noqa: E712
                brk(ph, pl, hours & (P.volc.reindex(day).to_numpy() == True), day)]).sort_values("i")  # noqa: E712
ev["d"] = day[ev.i.to_numpy()]
ev = ev.drop_duplicates("d")
si, side = ev.i.to_numpy(), ev.s.to_numpy()
k = (si < len(c) - 2) & np.isfinite(atr[si])
si, side = si[k], side[k]

rows, yearly = [], {}
for hold, tp in itertools.product(["day", "48h"], [1.0, 1.5]):
    fe = day_end_utc(day[si]) if hold == "day" else idx[si] + pd.Timedelta(hours=48)
    o = pd.DataFrame({"ts": idx[si], "side": side, "entry_type": "market", "sl_dist": atr[si], "tp_r": tp, "force_exit_ts": fe})
    if hold == "day":
        nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
        f = pd.DatetimeIndex(o.force_exit_ts)
        o["force_exit_ts"] = f.where(~np.asarray(nxt.notna() & (nxt < f)), nxt)
    t = simulate(nq, o, cost)
    t = apply_swap(t[t.filled], -8.5, 1.5)
    t = t[t.entry_time >= START].copy()
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    d = run_portfolio(t.assign(p_raw=0.0), nq, cost, 3, "any")
    yearly[(hold, f"TP {tp}R")] = d.groupby(d.entry_time.dt.year).r.sum()
    for per, gg in d.groupby("period"):
        eq = gg.r.cumsum().to_numpy()
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        rows.append({"hold": hold, "tp": f"{tp}R", "period": per, "trades": len(gg), "per_week": len(gg) / (yrs * 52),
                     "win": (gg.r > 0).mean(), "avg_r": gg.r.mean(), "t": gg.r.mean() / gg.r.std(ddof=1) * np.sqrt(len(gg)),
                     "R_year": gg.r.sum() / yrs, "max_dd": mdd})
res = pd.DataFrame(rows).pivot_table(index=["hold", "tp"], columns="period", sort=False,
                                     values=["trades", "per_week", "win", "avg_r", "t", "R_year", "max_dd"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# COMPRESS-BO on Nasdaq\n", res.round(3).to_markdown(), "\n## R per year\n", pd.DataFrame(yearly).T.round(1).to_markdown()]
(config.REPORTS / "nasdaq_compress.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
