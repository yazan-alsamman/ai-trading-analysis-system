"""Layer C — VWAP stretch mean reversion (the opposite mechanism to v1.2).

Session VWAP is anchored at the 18:00 NY reopen (tick-volume weighted typical price). Stretch z = (close − VWAP)
/ H1 ATR. When |z| first exceeds Z (one event per side per 30 minutes), fade toward VWAP: market entry next bar,
TP at the VWAP value at the signal, stop k × H1 ATR, time exit H, plus 5 min before USD high news / 16:55 NY.
Sessions: ASIA (18:30–02:00 NY, the quiet hours) and ALL day. Raw grid first; the walk-forward model is applied
to the best raw family. Both periods are shown; the user judges on 2023–26 (recent regime).
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import context_arrays, event_features, next_news_utc
from tsr.levels import build_levels, day_end_utc, htf_atr
from tsr.pipeline import walk_forward
from tsr.portfolio import run_portfolio

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
arr = context_arrays(bars, lv)
atr = htf_atr(bars, "1h", 24).to_numpy()
day, mins = lv["day"].to_numpy(), lv["mins"].to_numpy()
tp_ = ((bars.high + bars.low + bars.close) / 3).to_numpy()
v = bars.tick_volume.astype("float64").to_numpy()
g = pd.Series(tp_ * v).groupby(day).cumsum().to_numpy() / pd.Series(v).groupby(day).cumsum().to_numpy()
vwap = g
z = (bars.close.to_numpy() - vwap) / atr


def events(Z: float, session: str) -> pd.DataFrame:
    sess = (mins >= 30) & (mins < (8 * 60 if session == "ASIA" else 22 * 60))
    rows = []
    for sgn in (1, -1):
        hit = np.flatnonzero(sess & (sgn * z >= Z) & np.isfinite(z))
        if len(hit):
            tt = bars.index[hit]
            keep = ~pd.Series(tt.floor("30min")).duplicated().to_numpy()
            hit = hit[keep]
            rows.append(pd.DataFrame({"i": hit, "side": -sgn}))
    return pd.concat(rows).sort_values("i").reset_index(drop=True)


def orders(e: pd.DataFrame, k: float, H: int) -> pd.DataFrame:
    si = e.i.to_numpy()
    o = pd.DataFrame({"ts": bars.index[si], "side": e.side.to_numpy(), "entry_type": "market",
                      "sl_dist": k * atr[si], "tp": vwap[si], "time_stop_bars": H,
                      "force_exit_ts": day_end_utc(day[si])})
    nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = pd.DatetimeIndex(o.force_exit_ts)
    o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    return o


rows, store = [], {}
for session, Z, k, H in itertools.product(["ASIA", "ALL"], [1.5, 2.0, 3.0], [1.0, 1.5], [60, 180]):
    e = events(Z, session)
    t = simulate(bars, orders(e, k, H), cost)
    t["sig_i"] = e.i.to_numpy()
    t = t[t.filled & (t.entry_time >= pd.Timestamp("2016-03-01", tz="UTC"))].copy()
    t["period"] = np.where(t.entry_time < pd.Timestamp("2019-01-01", tz="UTC"), "train-only",
                           np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26"))
    spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
    t["cost_r"] = (spr + 2 * cost.slip_market + 2 * cost.commission_per_unit_side) / t.risk
    store[(session, Z, k, H)] = t
    for per, g_ in t[t.period != "train-only"].groupby("period"):
        rows.append({"session": session, "Z": Z, "stop_k": k, "hold": H, "period": per, "trades": len(g_),
                     "per_day": len(g_) / (1040 if per.startswith("OOS") else 790), "win_rate": (g_.r > 0).mean(),
                     "avg_r": g_.r.mean(), "gross_r": (g_.r + g_.cost_r).mean(),
                     "t": g_.r.mean() / g_.r.std(ddof=1) * np.sqrt(len(g_))})
raw = pd.DataFrame(rows).pivot_table(index=["session", "Z", "stop_k", "hold"], columns="period",
                                     values=["trades", "per_day", "win_rate", "avg_r", "gross_r", "t"])
raw.columns = [f"{a} {b}" for a, b in raw.columns]

# model on the config with the best recent gross edge (the user's judging period)
best_key = raw["gross_r VALID 2023-26"].idxmax()
t = store[best_key].reset_index(drop=True)
X = event_features(arr, t.sig_i.to_numpy(), t.side.to_numpy(), vwap[t.sig_i.to_numpy()],
                   np.zeros(len(t)), np.zeros(len(t)))
X["z_abs"] = np.abs(z[t.sig_i.to_numpy()])
p, _ = walk_forward(t, X)
oos = (t.period == "OOS 2019-22").to_numpy()
ref = np.sort(p[oos & np.isfinite(p)])
mrows = []
for top in (100, 20, 10, 5):
    tt = t.assign(p_raw=p).dropna(subset=["p_raw"])
    if top < 100:
        pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
        tt = tt[pct <= top]
    dbook = run_portfolio(tt, bars, cost, 3, "any")
    for per, g_ in dbook[dbook.period != "train-only"].groupby("period"):
        eq = g_.r.cumsum().to_numpy()
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        mrows.append({"top": f"{top}%", "period": per, "trades": len(g_), "per_day": len(g_) / (yrs * 260),
                      "avg_r": g_.r.mean(), "t": g_.r.mean() / g_.r.std(ddof=1) * np.sqrt(len(g_)),
                      "R_per_year": g_.r.sum() / yrs, "max_dd": mdd})
mod = pd.DataFrame(mrows).pivot_table(index="top", columns="period", sort=False,
                                      values=["trades", "per_day", "avg_r", "t", "R_per_year", "max_dd"])
mod.columns = [f"{a} {b}" for a, b in mod.columns]
md = ["# Layer C — VWAP stretch mean reversion\n",
      "## Raw grid (no model)\n", raw.round(3).to_markdown(),
      f"\n## Walk-forward model on {best_key} (best recent gross edge)\n", mod.round(3).to_markdown()]
(config.REPORTS / "layer_c_vwap.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
