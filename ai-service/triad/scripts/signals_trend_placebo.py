"""Placebo for signals_trend_filter.py (2026-11-25): random minutes at the channel's own NY hours, side = the trend side, the SAME
filter and management as chosen. If random entries earn as much, the channel adds nothing beyond the trend filter."""
import numpy as np, pandas as pd
from tsr import config, m2r
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.levels import day_end_utc
RAW = INSTRUMENTS["XAUUSD"]["cost"]
D = m2r.load(allow_lockbox=True); bars, arr, idx, lv = D.bars, D.arr, D.idx, D.lv
c, A = arr["close"], arr["atr_h1"]
rng = np.random.default_rng(7)
ok = np.isfinite(A) & np.isfinite(arr["ema50_h1"]) & np.isfinite(arr["ema20_h4_prev"]) & (D.year >= 2022) & (idx < idx[-1] - pd.Timedelta(days=3))
hour = idx.tz_convert("America/New_York").hour.to_numpy()
for slug, T, use_h4, mg in (("safepips", 0.0, True, "W3"), ("wolf", 1.0, True, "W2")):
    df = pd.read_parquet(config.DATA / "signals" / f"{slug}_replay.parquet")
    hh = idx[idx.searchsorted(df.ts.dt.floor("min"), side="right") - 1].tz_convert("America/New_York").hour
    w = pd.Series(hh).value_counts(normalize=True)
    side = np.sign(c - arr["ema50_h1"])
    f = ok & (np.abs(c - arr["ema50_h1"]) / A > T)
    if use_h4:
        f &= side * (arr["ema20_h4"] - arr["ema20_h4_prev"]) > 0
    cand = np.flatnonzero(f)
    p = w.reindex(hour[cand]).fillna(0).to_numpy().copy(); p = p / p.sum()
    pick = np.sort(rng.choice(cand, 6000, replace=False, p=p))
    o = pd.DataFrame({"ts": idx[pick], "side": side[pick].astype(int), "entry_type": "market", "sl_dist": 1.5 * A[pick],
                      "tp_r": 2.0 if mg == "W3" else np.nan, "time_stop_bars": 2880,
                      "force_exit_ts": day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy()[pick]))})
    r = simulate(bars, o, RAW); r = r[r.filled]
    yr = r.ts.dt.year
    for per, m in (("2022-24", yr <= 2024), ("2025-26", yr >= 2025)):
        x = r.r[m]
        print(f"{slug:9s} placebo ({mg}, trend>{T}, H4) {per}: n={len(x)} win {np.mean(x>0):.3f} avg {x.mean():+.3f}R t {x.mean()/(x.std()/np.sqrt(len(x))):.2f}")
