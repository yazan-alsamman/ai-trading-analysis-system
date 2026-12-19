"""Do the SMC / ICT signals predict DIRECTION at all, independent of trade rules?

For each signal type: drift in the predicted direction at 15m…1 day (minus gold's own average drift),
share of times it is right, which comes first (+X or −X ATR, up to 2 days), how long +X takes, and how far
price goes against the prediction before reaching +X (MAE). Benchmarks: random entries (same session
hours, random direction) and the v1.2 picks (a known edge). Unit = H1 ATR. Dev data 2019 → 2026-01-09.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.excursion import HORIZONS, scan, summarize
from tsr.ict import sequence, session_sweeps
from tsr.levels import build_levels, htf_atr
from tsr.smc import resample, structure_events, sweep_events

START = pd.Timestamp("2019-01-01", tz="UTC")
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
mins = lv["mins"].to_numpy()
idx = bars.index
c = bars.close.to_numpy()
o = bars.open.to_numpy()


def m1_of(tf: pd.DataFrame, t: np.ndarray) -> np.ndarray:
    return idx.searchsorted(pd.DatetimeIndex(tf.close_time.to_numpy()[t]), side="left") - 1


SIG = {}
tf5, tf15 = resample(bars, "5min"), resample(bars, "15min")
e = sweep_events(tf5, 2, 0, 0.1, 1.0, 0.15)
SIG["SWEEP equal H/L (M5, same-bar, 0.1–1 ATR)"] = (m1_of(tf5, e.t.to_numpy()), e.side.to_numpy())
e = sweep_events(tf5, 2, 0)
SIG["SWEEP any swing (M5, same-bar)"] = (m1_of(tf5, e.t.to_numpy()), e.side.to_numpy())
e = structure_events(tf15, 5, "wick", 1.0)
b = e[e.kind == "BOS"]
SIG["BOS wick + displacement (M15, n5)"] = (m1_of(tf15, b.t.to_numpy()), b.side.to_numpy())
e = structure_events(tf5, 2, "close")
ch = e[e.kind == "CHoCH"]
SIG["CHoCH close (M5, n2)"] = (m1_of(tf5, ch.t.to_numpy()), ch.side.to_numpy())
bo = e[e.kind == "BOS"]
SIG["BOS close (M5, n2)"] = (m1_of(tf5, bo.t.to_numpy()), bo.side.to_numpy())
for src, sw in {"SWING": sweep_events(tf5, 2, 0), "EQUAL": sweep_events(tf5, 2, 0, 0.1, 1.0, 0.15),
                "SESSION": session_sweeps(tf5, lv, idx)}.items():
    s = sequence(tf5, sw, n=2, window=36)
    SIG[f"ICT full model, {src} liquidity (at CHoCH close)"] = (m1_of(tf5, s.t_choch.to_numpy()), s.side.to_numpy())

v = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
thr = v.loc[v.period == "OOS 2019-22", "p_raw"].quantile(0.95)
v = v[v.p_raw >= thr]
SIG["v1.2 picks (reference edge)"] = (v.sig_i.to_numpy(), v.side.to_numpy())

rng = np.random.default_rng(1)
pool = np.flatnonzero((mins >= 30) & (mins < 22 * 60) & (idx >= START) & (idx < pd.Timestamp("2026-01-09", tz="UTC")))
ri = np.sort(rng.choice(pool, 30000, replace=False))
SIG["RANDOM (same hours, random side)"] = (ri, rng.choice([-1, 1], len(ri)))

# gold's own drift per horizon, in ATR units (from the random sample, long direction)
res_long = scan(bars, ri + 1, np.ones(len(ri)), atr[ri])
drift = np.nanmean(res_long[0], axis=0)

rows = []
for name, (si, side) in SIG.items():
    si, side = np.asarray(si), np.asarray(side)
    ok = (si >= 0) & (si < len(bars) - 2)
    si, side = si[ok], side[ok]
    keep = (mins[si] >= 30) & (mins[si] < 22 * 60) & (idx[si] >= START) & np.isfinite(atr[si])
    si, side = si[keep], side[keep]
    for per, m in (("2019-26 all", np.ones(len(si), bool)), ("2019-22", idx[si] < SEL_END), ("2023-26", idx[si] >= SEL_END)):
        r = scan(bars, si[m] + 1, side[m], atr[si[m]])
        rows.append({"signal": name, "period": per, "per_day": m.sum() / (1830 if per.startswith("2019-26") else
                                                                            (1040 if per == "2019-22" else 790)),
                     **summarize(r, drift, side[m])})
res = pd.DataFrame(rows)
allp = res[res.period == "2019-26 all"].set_index("signal")
drift_cols = [f"drift_{h}m" for h in HORIZONS]
right_cols = [f"right_{h}m" for h in (60, 240, 1440)]
fp_cols = ["+1_before_-1", "+2_before_-2", "+3_before_-3"]
time_cols = ["reach_+1_2d", "median_min_to_+1", "MAE_before_+1_median", "MAE_before_+1_p75",
             "reach_+2_2d", "median_min_to_+2", "MAE_before_+2_median", "MAE_before_+2_p75"]
per = res.pivot_table(index="signal", columns="period", values=["drift_240m", "t_240m", "+1_before_-1", "+2_before_-2"],
                      sort=False)
per.columns = [f"{a} {b}" for a, b in per.columns]
md = ["# Do SMC / ICT signals predict direction? (no trade rules)\n",
      "Unit = H1 ATR at the signal. Drift = average move in the predicted direction minus gold's own average drift. "
      "Random = 0 drift and ≈50% for '+X before −X'.\n",
      f"Gold's own drift (long), ATR: {', '.join(f'{h}m {d:+.3f}' for h, d in zip(HORIZONS, drift))}\n",
      "## 1) Drift in the predicted direction (ATR) and its t-stat\n",
      allp[["n", "per_day"] + drift_cols + ["t_240m", "t_1440m"]].round(3).to_markdown(),
      "\n## 2) Share of times the direction is right at 1h / 4h / 1 day\n", allp[right_cols].round(3).to_markdown(),
      "\n## 3) Which comes first, +X or −X ATR (up to 2 days)? 0.50 = no information\n", allp[fp_cols].round(3).to_markdown(),
      "\n## 4) Time to +1 / +2 ATR and the adverse move suffered before it (ATR)\n", allp[time_cols].round(2).to_markdown(),
      "\n## 5) Stability: 2019–22 vs 2023–26\n", per.round(3).to_markdown()]
(config.REPORTS / "smc_direction.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
