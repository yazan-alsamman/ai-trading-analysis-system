"""Idea 11 on REAL tick spreads (FxPro MT5 GOLD ticks, data/ticks/GOLD/*.parquet).

The M1 bar spread in MT5 is the MINIMUM spread of the minute (checked on 2026-11-13: 99% exact match), so bar data
cannot see short widenings. Here each minute gets tick statistics: max / mean spread, quote count.
Baseline = median of the same statistic at the same NY minute-of-day over the previous 10 trading days (causal).
Spike = a minute whose MAX tick spread ≥ T × baseline (rising edge, ≥ 30 min apart). "Wide minute" = MEAN spread ≥ T ×.
Excluded: 18:00–18:30 NY reopen, 16:00–17:00 NY, ±15 min around high-impact news (news spikes reported separately).
Questions: (1) more movement in the next 15 / 60 min than matched normal minutes (same hour × prior-15-min range
tercile)?  (2) direction: continue (MOMENTUM) or reverse (REVERSAL) the last 5 minutes? (+X before −X ATR, random ≈ 0.50)
(3) event study: average absolute 1-minute move from 5 min before to 10 min after a spike, vs normal (1.00).
Small sample (a few months): any result is a hint, not evidence.
"""
import glob

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.excursion import scan, summarize
from tsr.levels import htf_atr

import sys
PRICE = sys.argv[1] if len(sys.argv) > 1 else "mid"   # candles from mid price (bid+ask)/2 or bid
files = sorted(glob.glob(str(config.DATA / "ticks" / "GOLD" / "*.parquet")))
parts, n_ticks, s_med, s_p99, s_maxall = [], 0, [], [], 0.0
for f in files:  # aggregate day by day (≈1M ticks/day) to keep memory small
    tk = pd.read_parquet(f).sort_index()
    tk = tk[~tk.index.duplicated()]
    tk["px"] = (tk.bid + tk.ask) / 2 if PRICE == "mid" else tk.bid
    g = tk.resample("1min")
    parts.append(pd.DataFrame({"open": g.px.first(), "high": g.px.max(), "low": g.px.min(), "close": g.px.last(),
                               "n": g.px.count(), "s_max": g.spread.max(), "s_mean": g.spread.mean(),
                               "s_min": g.spread.min()}).dropna())
    n_ticks += len(tk)
    s_med.append(tk.spread.median())
    s_p99.append(tk.spread.quantile(.99))
    s_maxall = max(s_maxall, tk.spread.max())
bars = pd.concat(parts).sort_index()
bars = bars[~bars.index.duplicated()]
ny = bars.index.tz_convert("America/New_York")
bars = bars[ny.hour != 17]
ny = bars.index.tz_convert("America/New_York")
mins = ((ny.hour * 60 + ny.minute) - 18 * 60) % 1440
dayk = (ny + pd.Timedelta(hours=6)).normalize().tz_localize(None)       # trading day (18:00 NY roll)
atr = htf_atr(bars, "1h", 24).to_numpy()
N = len(bars)
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()


def baseline(col):
    grid = pd.DataFrame({"d": dayk, "m": mins, "v": bars[col].to_numpy()}).pivot_table(index="d", columns="m", values="v")
    bg = grid.rolling(10, min_periods=5).median().shift(1).stack().rename("b")
    return pd.DataFrame({"d": dayk, "m": mins}).join(bg, on=["d", "m"])["b"].to_numpy()


rel_max = bars.s_max.to_numpy() / baseline("s_max")
rel_mean = bars.s_mean.to_numpy() / baseline("s_mean")

cal = cal_mod.load()
nt = np.sort(cal[cal.importance >= 3].ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[ns]"))
bt = bars.index.tz_localize(None).to_numpy("datetime64[ns]")
k = np.searchsorted(nt, bt)
dn = (nt[np.clip(k, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m")
dp = (bt - nt[np.clip(k - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m")
near_news = ((dn >= 0) & (dn <= 15)) | ((dp >= 0) & (dp <= 15))
ok_time = (mins >= 30) & (mins < 22 * 60) & np.isfinite(atr)


def fwd_range(n):
    hh = pd.Series(h[::-1]).rolling(n, min_periods=n).max().to_numpy()[::-1]
    ll = pd.Series(l[::-1]).rolling(n, min_periods=n).min().to_numpy()[::-1]
    out = np.full(N, np.nan)
    out[:-1] = hh[1:] - ll[1:]
    return out / atr


f15, f60 = fwd_range(15), fwd_range(60)
pre15 = (pd.Series(h).rolling(15).max() - pd.Series(l).rolling(15).min()).to_numpy() / atr
terc = pd.qcut(pd.Series(pre15).rank(method="first"), 3, labels=False).to_numpy()
hour = mins // 60
absmove = np.abs(np.r_[np.nan, np.diff(c)]) / atr
normal = ok_time & ~near_news & np.isfinite(terc)
key = pd.MultiIndex.from_arrays([hour, terc])
bl = pd.DataFrame({"f15": f15, "f60": f60}, index=key)[normal].groupby(level=[0, 1]).mean()
abs_norm = np.nanmean(absmove[normal])


def spikes(rel, T, mask):
    prev = np.r_[np.nan, rel[:-1]]
    i = np.flatnonzero(mask & (rel >= T) & ~(prev >= T) & (np.arange(N) < N - 61) & np.isfinite(terc))
    keep, last = [], -10 ** 9
    for x in i:
        if x - last >= 30:
            keep.append(x)
            last = x
    return np.array(keep, dtype=int)


groups = {}
for T in (1.5, 2.0, 3.0):
    groups[f"max spread ≥{T}× (no news)"] = spikes(rel_max, T, ok_time & ~near_news)
    groups[f"mean spread ≥{T}× (no news)"] = spikes(rel_mean, T, ok_time & ~near_news)
groups["max spread ≥2× at news (reference)"] = spikes(rel_max, 2.0, ok_time & near_news)
mom = np.sign(c - np.r_[np.full(5, np.nan), c[:-5]])
rows, drows, ev_rows = [], [], []
days = len(np.unique(dayk))
for name, i in groups.items():
    if len(i) < 5:
        rows.append({"group": name, "events": len(i)})
        continue
    b = bl.reindex(pd.MultiIndex.from_arrays([hour[i], terc[i]]))
    rows.append({"group": name, "events": len(i), "per_day": len(i) / days,
                 "range_next15_vs_normal": np.nanmean(f15[i]) / np.nanmean(b.f15.to_numpy()),
                 "range_next60_vs_normal": np.nanmean(f60[i]) / np.nanmean(b.f60.to_numpy())})
    prof = {f"{k:+d}m": np.nanmean(absmove[np.clip(i + k, 0, N - 1)]) / abs_norm for k in range(-5, 11)}
    ev_rows.append({"group": name, **prof})
    okm = mom[i] != 0
    for lab, sd in (("MOMENTUM", mom[i][okm]), ("REVERSAL", -mom[i][okm])):
        s = summarize(scan(bars, i[okm] + 1, sd.astype(int), atr[i[okm]], max_bars=1440))
        drows.append({"group": name, "side": lab, "n": s["n"], "+0.5_before_-0.5": s["+0.5_before_-0.5"],
                      "+1_before_-1": s["+1_before_-1"], "drift_15m": s["drift_15m"], "t_15m": s["t_15m"],
                      "drift_60m": s["drift_60m"], "t_60m": s["t_60m"]})

stats = pd.DataFrame({"what": ["days", "minutes", "ticks", "median spread (median of days)", "p99 spread (median of days)", "max spread",
                               "minutes where max ≥ 2× min (inside the minute)"],
                      "value": [days, N, n_ticks, np.median(s_med), np.median(s_p99), s_maxall,
                                (bars.s_max >= 2 * bars.s_min).mean()]})
md = ["# Idea 11 on real tick spreads (FxPro GOLD ticks)\n", __doc__.replace("\n", "  \n"),
      f"Period: {bars.index.min()} → {bars.index.max()}\n", stats.round(3).to_markdown(index=False),
      "\n## 1. Movement after a spike (1.00 = normal)\n", pd.DataFrame(rows).round(3).to_markdown(index=False),
      "\n## 2. Direction (random ≈ 0.50)\n", pd.DataFrame(drows).round(3).to_markdown(index=False),
      "\n## 3. Event study: average |1-min move| around the spike minute (1.00 = normal)\n",
      pd.DataFrame(ev_rows).round(2).to_markdown(index=False)]
(config.REPORTS / f"tick_spread_signal_{PRICE}.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
