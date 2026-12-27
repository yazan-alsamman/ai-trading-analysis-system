"""ICT entry model on gold: sweep → CHoCH (MSS) → FVG → limit entry. Raw grid, then the AI ranking.

Grid: liquidity source (SWING / EQUAL highs-lows / SESSION: PDH-PDL, Asia high-low) × CHoCH window (1h / 3h)
× entry (FVG edge / FVG midpoint 'CE') × target (2R / 3R / hold to day end) × kill zone (any / London+NY KZ).
Stop: beyond the sweep extreme by 0.1×H1 ATR, at least 0.25×H1 ATR from the entry. Limit valid 1 hour.
Exits also 5 min before USD high-impact news and at 16:55 NY. Costs: FxPro Raw. Both periods shown.
"""
import itertools

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import context_arrays, event_features, next_news_utc
from tsr.ict import sequence, session_sweeps
from tsr.levels import build_levels, day_end_utc, htf_atr
from tsr.pipeline import PARAMS
from tsr.portfolio import run_portfolio
from tsr.smc import resample, sweep_events

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
START = pd.Timestamp("2019-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
arr = context_arrays(bars, lv)
atr = htf_atr(bars, "1h", 24).to_numpy()
day, mins = lv["day"].to_numpy(), lv["mins"].to_numpy()
tf = resample(bars, "5min")
last_m1 = bars.index.searchsorted(pd.DatetimeIndex(tf.close_time), side="left") - 1
ny_min = (tf.close_time.dt.tz_convert("America/New_York").dt.hour * 60
          + tf.close_time.dt.tz_convert("America/New_York").dt.minute).to_numpy()
in_kz = ((ny_min >= 120) & (ny_min <= 300)) | ((ny_min >= 420) & (ny_min <= 600))

SOURCES = {
    "SWING": sweep_events(tf, 2, reclaim=0),
    "EQUAL": sweep_events(tf, 2, reclaim=0, min_pen=0.1, max_pen=1.0, equal_tol=0.15),
    "SESSION": session_sweeps(tf, lv, bars.index),
}
SETUPS = {(src, W): sequence(tf, sw, n=2, window=W) for src, sw in SOURCES.items() for W in (12, 36)}


def build_orders(s: pd.DataFrame, entry: str, tp: float) -> pd.DataFrame:
    si = last_m1[s.t_choch.to_numpy()]
    side = s.side.to_numpy()
    edge = np.where(side > 0, s.fvg_top, s.fvg_bot)
    px = edge if entry == "edge" else (s.fvg_top + s.fvg_bot).to_numpy() / 2
    a = atr[si]
    sl = s.extreme.to_numpy() - side * 0.1 * a
    min_sl = px - side * 0.25 * a
    sl = np.where(side * (min_sl - sl) < 0, min_sl, sl)    # keep the stop at least 0.25 ATR away
    o = pd.DataFrame({"ts": bars.index[si], "side": side, "entry_type": "limit", "entry_price": px,
                      "expiry_bars": 60, "sl": sl, "tp_r": tp, "force_exit_ts": day_end_utc(day[si]),
                      "sig_i": si, "kz": in_kz[s.t_sweep.to_numpy()]})
    nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = pd.DatetimeIndex(o.force_exit_ts)
    o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    keep = (mins[si] >= 30) & (mins[si] < 22 * 60) & np.isfinite(a)
    return o[keep].reset_index(drop=True), s[keep].reset_index(drop=True)


rows, store = [], {}
for (src, W), s in SETUPS.items():
    if s.empty:
        continue
    for entry, tp, kz in itertools.product(["edge", "CE"], [2.0, 3.0, np.nan], ["any", "killzone"]):
        o, ss = build_orders(s, entry, tp)
        if kz == "killzone":
            m = o.kz.to_numpy()
            o, ss = o[m].reset_index(drop=True), ss[m].reset_index(drop=True)
        t = simulate(bars, o, cost)
        f = t.filled.to_numpy()
        t = t[f].copy()
        ss = ss[f].reset_index(drop=True)
        t["period"] = np.where(t.entry_time < START, "train-only",
                               np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26"))
        spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
        t["gross_r"] = t.r + (spr + np.where(t.reason == "sl", cost.slip_stop, 0) + 2 * cost.commission_per_unit_side) / t.risk
        key = (src, W, entry, "day end" if np.isnan(tp) else f"{tp:.0f}R", kz)
        store[key] = (t.reset_index(drop=True), ss)
        fill_rate = f.mean()
        for per, g in t[t.period != "train-only"].groupby("period"):
            rows.append({"source": src, "choch_window": f"{W * 5}m", "entry": entry, "target": key[3], "kz": kz,
                         "period": per, "trades": len(g), "per_day": len(g) / (1040 if per.startswith("OOS") else 790),
                         "fill_rate": fill_rate, "win_rate": (g.r > 0).mean(), "avg_stop_atr": (g.risk / atr[g.sig_i]).mean(),
                         "gross_r": g.gross_r.mean(), "net_r": g.r.mean(),
                         "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)) if len(g) > 2 else np.nan})
    print(src, W, "done", flush=True)

res = pd.DataFrame(rows)
w = res.pivot_table(index=["source", "choch_window", "entry", "target", "kz"], columns="period", sort=False,
                    values=["trades", "per_day", "win_rate", "avg_stop_atr", "gross_r", "net_r", "t"])
w.columns = [f"{a} {b}" for a, b in w.columns]
w["min_net"] = w[["net_r OOS 2019-22", "net_r VALID 2023-26"]].min(axis=1)
w = w.sort_values("min_net", ascending=False)
fam = res.groupby(["source", "period"]).agg(mean_net=("net_r", "mean"), best_net=("net_r", "max"),
                                           mean_gross=("gross_r", "mean"),
                                           share_pos=("net_r", lambda x: (x > 0).mean())).unstack("period")

# AI ranking on the richest pool: all sources together, 3h window, CE entry, hold to day end and 2R
mrows = []
for entry, target in [("CE", "day end"), ("CE", "2R"), ("edge", "day end")]:
    parts = []
    for src in SOURCES:
        k = (src, 36, entry, target, "any")
        if k in store:
            t, ss = store[k]
            parts.append((t.assign(src=src), ss))
    t = pd.concat([p[0] for p in parts], ignore_index=True)
    ss = pd.concat([p[1] for p in parts], ignore_index=True)
    si = t.sig_i.to_numpy()
    X = event_features(arr, si, t.side.to_numpy(), ss.choch_level.to_numpy(), t.src.astype("category").cat.codes.to_numpy(),
                       np.zeros(len(t)))
    X["stop_atr"] = (t.risk / atr[si]).to_numpy()
    X["fvg_atr"] = ((ss.fvg_top - ss.fvg_bot) / atr[si]).to_numpy()
    X["sweep_to_choch"] = (ss.t_choch - ss.t_sweep).to_numpy()
    X["killzone"] = t.kz.astype(int).to_numpy()
    year = t.entry_time.dt.year.clip(upper=2025).to_numpy()
    y = (t.r > 0).astype(int).to_numpy()
    p = np.full(len(t), np.nan)
    for Y in range(2019, 2026):
        tr, te = year < Y, year == Y
        if tr.sum() > 200 and te.any():
            p[te] = LGBMClassifier(**{**PARAMS, "min_child_samples": 80}).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    oos = (t.period == "OOS 2019-22").to_numpy()
    ref = np.sort(p[oos & np.isfinite(p)])
    for top in (100, 30, 15):
        tt = t.assign(p_raw=p).dropna(subset=["p_raw"])
        if top < 100:
            pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
            tt = tt[pct <= top]
        d = run_portfolio(tt, bars, cost, 3, "any")
        for per, g in d[d.period != "train-only"].groupby("period"):
            eq = g.r.cumsum().to_numpy()
            mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
            yrs = 4.0 if per.startswith("OOS") else 3.02
            mrows.append({"entry": entry, "target": target, "top": f"{top}%", "period": per, "trades": len(g),
                          "per_day": len(g) / (yrs * 260), "avg_r": g.r.mean(),
                          "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)), "R_year": g.r.sum() / yrs, "max_dd": mdd})
mod = pd.DataFrame(mrows).pivot_table(index=["entry", "target", "top"], columns="period", sort=False,
                                      values=["trades", "per_day", "avg_r", "t", "R_year", "max_dd"])
mod.columns = [f"{a} {b}" for a, b in mod.columns]
md = ["# ICT entry model on gold: sweep → CHoCH → FVG → limit entry\n",
      "## By liquidity source\n", fam.round(3).to_markdown(),
      "\n## Top 20 configs by the worse period's net R\n", w.head(20).round(3).to_markdown(),
      "\n## AI ranking (all sources, 3h CHoCH window), book up to 3 positions\n", mod.round(3).to_markdown(),
      "\n## All configs\n", w.round(3).to_markdown()]
(config.REPORTS / "ict_combo.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[:6]))
