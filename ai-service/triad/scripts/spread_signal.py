"""Idea 11: does an abnormal SPREAD widening on gold tell us something about the next move?

Spread of each M1 bar (MT5 bar field; FxPro Raw) compared with its normal level at the SAME minute of the
trading day over the previous 20 trading days (causal: today's own values are not in the baseline).
spread_rel = spread / that baseline. A "spike" = spread_rel crosses ≥ T (rising edge), at least 30 min apart.

Excluded: the first 30 min after the 18:00 NY reopen and the last hour (rollover), and ±15 min around
high-impact news of any currency (reported separately as a reference group: spreads widen there by design).

Questions:
 1. VOLATILITY: is the range of the next 15 / 60 minutes bigger than normal? Baseline = all bars at the same
    half-hour of the day with a similar range in the 15 minutes before (so we don't just rediscover that
    busy markets stay busy).
 2. DIRECTION: does price continue the last 5 minutes' move (MOMENTUM) or reverse it (REVERSAL)?
    Screen = +X ATR before −X ATR from the next bar's open (random ≈ 0.50).
Development data only (before the lockbox).
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.excursion import scan, summarize
from tsr.levels import build_levels, htf_atr

gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
bars = bars[bars.index >= pd.Timestamp("2018-01-01", tz="UTC")]
lv = build_levels(bars, round_step=gi["round_step"])
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
atr = htf_atr(bars, "1h", 24).to_numpy()
spr = bars.spread.to_numpy()
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()
N = len(bars)
year = bars.index.year.to_numpy()

# --- causal baseline: median spread at the same minute-of-day over the previous 20 trading days
grid = pd.DataFrame({"day": day, "mins": mins, "spr": spr}).pivot_table(index="day", columns="mins", values="spr",
                                                                         aggfunc="last")
base_grid = grid.rolling(20, min_periods=10).median().shift(1)
base = base_grid.stack().rename("base")
base = pd.DataFrame({"day": day, "mins": mins}).join(base, on=["day", "mins"])["base"].to_numpy()
rel = spr / base

# --- news windows (±15 min of any high-impact release)
cal = cal_mod.load()
ev = cal[cal.importance >= 3]
nt = np.sort(ev.ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[ns]"))
bt = bars.index.tz_localize(None).to_numpy("datetime64[ns]")
k = np.searchsorted(nt, bt)
d_next = (nt[np.clip(k, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m")
d_prev = (bt - nt[np.clip(k - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m")
near_news = ((d_next >= 0) & (d_next <= 15)) | ((d_prev >= 0) & (d_prev <= 15))

# --- forward / backward ranges (in H1 ATR)


def fwd_range(n):
    hh = pd.Series(h[::-1]).rolling(n, min_periods=n).max().to_numpy()[::-1]
    ll = pd.Series(l[::-1]).rolling(n, min_periods=n).min().to_numpy()[::-1]
    out = np.full(N, np.nan)
    out[:-1] = (hh[1:] - ll[1:])      # bars i+1 .. i+n
    return out / atr


pre15 = (pd.Series(h).rolling(15).max() - pd.Series(l).rolling(15).min()).to_numpy() / atr
f15, f60 = fwd_range(15), fwd_range(60)
mom = np.sign(c - np.r_[np.full(5, np.nan), c[:-5]])
hours = (mins >= 30) & (mins < 22 * 60) & np.isfinite(atr) & np.isfinite(rel)

# matched baseline: half-hour of day × decile of the prior-15-min range, per year
half = mins // 30
dec = pd.Series(pre15).groupby(year).transform(lambda x: pd.qcut(x.rank(method="first"), 10, labels=False)).to_numpy()
key = pd.MultiIndex.from_arrays([year, half, dec])
allb = pd.DataFrame({"f15": f15, "f60": f60}, index=key)[hours & ~near_news & np.isfinite(dec)]
bl = allb.groupby(level=[0, 1, 2]).mean()


def spikes(T, mask):
    prev = np.r_[np.nan, rel[:-1]]
    i = np.flatnonzero(mask & (rel >= T) & ~(prev >= T) & (np.arange(N) < N - 61))
    keep, last = [], -10 ** 9
    for x in i:
        if x - last >= 30:
            keep.append(x)
            last = x
    return np.array(keep, dtype=int)


rows, dir_rows = [], []
groups = {f"spike ≥{T}× (no news)": spikes(T, hours & ~near_news) for T in (1.5, 2.0, 3.0, 5.0)}
groups["spike ≥2× at news (reference)"] = spikes(2.0, hours & near_news)
for name, i in groups.items():
    i = i[np.isfinite(dec[i])]
    kb = pd.MultiIndex.from_arrays([year[i], half[i], dec[i]])
    b = bl.reindex(kb)
    rows.append({"group": name, "events": len(i), "per_week": len(i) / (len(np.unique(day)) / 5),
                 "range_next15_vs_normal": np.nanmean(f15[i]) / np.nanmean(b.f15.to_numpy()),
                 "range_next60_vs_normal": np.nanmean(f60[i]) / np.nanmean(b.f60.to_numpy()),
                 "share_2024_25": np.isin(year[i], [2024, 2025]).mean()})
    ok = mom[i] != 0
    for lab, sd in (("MOMENTUM", mom[i][ok]), ("REVERSAL", -mom[i][ok])):
        s = summarize(scan(bars, i[ok] + 1, sd.astype(int), atr[i[ok]], max_bars=1440))
        dir_rows.append({"group": name, "side": lab, "n": s["n"], "+0.5_before_-0.5": s["+0.5_before_-0.5"],
                         "+1_before_-1": s["+1_before_-1"], "drift_15m": s["drift_15m"], "t_15m": s["t_15m"],
                         "drift_60m": s["drift_60m"], "t_60m": s["t_60m"]})

vol = pd.DataFrame(rows)
dire = pd.DataFrame(dir_rows)
# per-year volatility effect for the main group
i = groups["spike ≥2.0× (no news)"]
i = i[np.isfinite(dec[i])]
b = bl.reindex(pd.MultiIndex.from_arrays([year[i], half[i], dec[i]]))
py = pd.DataFrame({"year": year[i], "f60": f60[i], "b60": b.f60.to_numpy()}).groupby("year").agg(
    events=("f60", "size"), range_next60_vs_normal=("f60", lambda x: np.nan))
for y in py.index:
    m = year[i] == y
    py.loc[y, "range_next60_vs_normal"] = np.nanmean(f60[i][m]) / np.nanmean(b.f60.to_numpy()[m])

yr = pd.DataFrame({"year": np.unique(year)})
yr["bars_spread_changes"] = [(np.diff(spr[year == y]) != 0).mean() for y in yr.year]
md = ["# Idea 11 — abnormal spread widening on gold (dev data 2018 → 2026-01-09)\n", __doc__.replace("\n", "  \n"),
      "## Data check: share of M1 bars where the recorded spread changes\n", yr.round(3).to_markdown(index=False),
      "\n## 1. Volatility after a spike (1.00 = normal for that time of day and prior activity)\n",
      vol.round(3).to_markdown(index=False),
      "\n### per year, spike ≥2× (no news)\n", py.round(3).to_markdown(),
      "\n## 2. Direction after a spike (random ≈ 0.50)\n", dire.round(3).to_markdown(index=False)]
(config.REPORTS / "spread_signal.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[3:]))
