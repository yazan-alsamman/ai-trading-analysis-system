"""Regime fingerprint: monthly measures of HOW gold moves, 2016-01 -> 2026-11 (regime factory step 1, docs/REGIME_FACTORY.md).

Per month:
  atr        mean H1 ATR ($)
  cost/atr   mean effective STANDARD spread / H1 ATR
  ac15/60/240  lag-1 autocorrelation of consecutive non-overlapping 15/60/240-min returns (>0 = moves persist, <0 = they revert)
  cont60     P(next 60 min has the same sign as the last 60 min | last 60-min move >= 0.5 x H1 ATR)
  rng/atr    mean daily range / mean H1 ATR in that day
  trendday   mean |day close - day open| / day range (1 = closes at an extreme, 0 = back where it started)
  BOTX R     BOTX (target 1, E2 x2, thr 0.3) monthly R, one setup at a time
Also: each measure's correlation with BOTX R in the SAME month and the NEXT month (is the fingerprint useful as a switch?).
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from bot_sim import cands_thr  # noqa: E402
from factory_common import STD, load  # noqa: E402
from tsr import config  # noqa: E402

D = load()
idx, c, A = D["idx"], D["c"], D["A"]
bars = D["bars"]
mon = idx.tz_convert(None).to_period("M")
allm = pd.period_range("2016-01", "2026-11", freq="M")

rows = {}
f = pd.DataFrame({"m": mon, "A": A, "cost": D["spr"] / A})
rows["atr"] = f.groupby("m").A.mean()
rows["cost/atr"] = f.groupby("m").cost.mean()
for k in (15, 60, 240):
    s = bars.close.resample(f"{k}min").last().dropna()
    a = bars.close.index.searchsorted(s.index)  # noqa: F841
    r = s.diff()
    lag = r.shift(1)
    same_day = (s.index.to_series().diff() <= pd.Timedelta(minutes=k)).to_numpy()
    d = pd.DataFrame({"r": r.to_numpy(), "lag": lag.to_numpy(), "ok": same_day}, index=s.index)
    d = d[d.ok].dropna()
    d["m"] = d.index.tz_convert(None).to_period("M")
    rows[f"ac{k}"] = d.groupby("m").apply(lambda x: x.r.corr(x.lag))
# cont60 on hourly closes, normalised by H1 ATR
s = bars.close.resample("60min").last().dropna()
Ah = pd.Series(A, index=idx).resample("60min").last().reindex(s.index)
r = s.diff(); nxt = r.shift(-1)
ok = ((s.index.to_series().diff() <= pd.Timedelta(minutes=60)) & (s.index.to_series().diff(-1).abs() <= pd.Timedelta(minutes=60))).to_numpy()
d = pd.DataFrame({"r": r, "nxt": nxt, "A": Ah})[ok].dropna()
d = d[d.r.abs() >= 0.5 * d.A]
d["m"] = d.index.tz_convert(None).to_period("M")
rows["cont60"] = d.groupby("m").apply(lambda x: (np.sign(x.r) == np.sign(x.nxt)).mean())
# daily shape
dd = pd.DataFrame({"day": D["day"], "o": D["o"], "h": D["h"], "l": D["l"], "c": c, "A": A})
g = dd.groupby("day").agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), A=("A", "mean"))
g = g[(g.h - g.l) > 0]
g["m"] = pd.DatetimeIndex(g.index).to_period("M")
rows["rng/atr"] = ((g.h - g.l) / g.A).groupby(g.m).mean()
rows["trendday"] = ((g.c - g.o).abs() / (g.h - g.l)).groupby(g.m).mean()
# BOTX monthly R
arr = (D["o"], D["h"], D["l"], c, D["spr"])
C = pd.DataFrame(cands_thr(*arr, A, D["end_i"], D["ok"], STD.slip_market, 1.0, 2.0, 0.3), columns=["i", "R", "j"])
take, busy = [], -1
for rr in C.itertuples():
    if rr.i > busy:
        take.append(rr.Index); busy = rr.j
Bk = C.loc[take]
bm = idx[Bk.i.to_numpy()].tz_convert(None).to_period("M")
rows["BOTX R"] = pd.Series(Bk.R.to_numpy()).groupby(bm).sum()
FP = pd.DataFrame(rows).reindex(allm)
FP.index = FP.index.astype(str)
FP.to_csv(config.REPORTS / "regime_fingerprint.csv")

meas = [k for k in FP.columns if k != "BOTX R"]
hist, last6, prev = FP.iloc[:-6], FP.iloc[-6:], FP.iloc[:-6]
cmp_rows = []
for k in meas:
    pct = (prev[k] < last6[k].mean()).mean() * 100
    cmp_rows.append({"measure": k, "2016-2023 mean": FP.loc[:"2023-12", k].mean(), "2024-25 mean": FP.loc["2024-01":"2025-12", k].mean(),
                     "last 6 m mean": last6[k].mean(), "last 6 m percentile vs history": pct,
                     "corr with BOTX R same month": FP[k].corr(FP["BOTX R"]),
                     "corr with BOTX R next month": FP[k].corr(FP["BOTX R"].shift(-1))})
CMP = pd.DataFrame(cmp_rows)
Y = FP.copy(); Y.index = pd.PeriodIndex(Y.index, freq="M").year
YR = Y.groupby(level=0).agg({**{k: "mean" for k in meas}, "BOTX R": "sum"})
md = [__doc__.replace("\n", "  \n"), "## Now vs history\n", CMP.round(3).to_markdown(index=False),
      "\n## By year (means; BOTX R = sum)\n", YR.round(3).to_markdown(), "\n## Last 12 months\n", FP.tail(12).round(3).to_markdown()]
(config.REPORTS / "regime_fingerprint.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
