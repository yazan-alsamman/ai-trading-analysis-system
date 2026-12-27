"""INTRA-REV step 1: what do INTRA-5's losing days look like? (INTRA-5 C+D TP2 daily R, by New York calendar date of entry)
Writes reports/intra_rev_diagnosis.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.setups import level_events  # noqa: E402

D = load(); bars = D["bars"]; idx = bars.index; A = D["A"]
b = intra5.base(bars)
ny = idx.tz_convert("America/New_York")
date = np.asarray(ny.date)
c, h, l, o = bars.close.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.open.to_numpy()
df = pd.DataFrame({"date": date, "o": o, "h": h, "l": l, "c": c, "A": A, "hour": ny.hour})
g = df.groupby("date")
day = pd.DataFrame({"O": g.o.first(), "H": g.h.max(), "L": g.l.min(), "C": g.c.last(), "A": g.A.mean(), "n": g.c.size()})
day = day[day.n > 300]
# daily ATR proxy: mean of H1 ATR × 5.3 is crude; use the 14-day mean of the daily range instead (previous days only)
day["rng"] = day.H - day.L
day["atr_d"] = day.rng.rolling(14, min_periods=5).mean().shift(1)
day["range_atr"] = day.rng / day.atr_d
day["trend_ratio"] = (day.C - day.O).abs() / day.rng
# TWAP crosses: running mean of closes within the date, count sign changes of (close - twap)
cs = pd.Series(c)
twap = cs.groupby(date).cumsum().to_numpy() / (cs.groupby(date).cumcount().to_numpy() + 1)
sgn = np.sign(c - twap)
chg = np.r_[0, (sgn[1:] != sgn[:-1]) & (date[1:] == date[:-1])]
day["twap_cross"] = pd.Series(chg).groupby(date).sum().reindex(day.index)
# where the extremes happened: hour (NY) of the day high and the day low, and whether the last extreme was late
hi_hr = df.loc[df.groupby("date").h.idxmax(), ["date", "hour"]].set_index("date").hour
lo_hr = df.loc[df.groupby("date").l.idxmin(), ["date", "hour"]].set_index("date").hour
day["hi_hour"], day["lo_hour"] = hi_hr, lo_hr
# failed level breaks: v1.2 first close-through breaks that close back inside the level within 15 minutes
ev = level_events(bars, b["lv"])
ev = ev[ev.kind.str.startswith("break")]
ii = ev.i.to_numpy(); lvl = ev.level.to_numpy(); up = (ev.kind == "break_up").to_numpy()
fail = np.zeros(len(ev), bool)
for k in range(len(ev)):
    w = c[ii[k] + 1: ii[k] + 16]
    fail[k] = (w < lvl[k]).any() if up[k] else (w > lvl[k]).any()
ev_date = date[ii]
day["breaks"] = pd.Series(1, index=ev_date).groupby(level=0).sum().reindex(day.index).fillna(0)
day["failed_breaks"] = pd.Series(fail.astype(int), index=ev_date).groupby(level=0).sum().reindex(day.index).fillna(0)
day["fail_share"] = day.failed_breaks / day.breaks.replace(0, np.nan)
I5 = pd.read_parquet(config.DATA / "processed" / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
day = day.join(I5.rename("i5R"), how="inner")
day.index = pd.to_datetime(day.index)
FEAT = ["range_atr", "trend_ratio", "twap_cross", "breaks", "failed_breaks", "fail_share", "hi_hour", "lo_hour"]
out = ["# INTRA-REV diagnosis: INTRA-5 (C+D, TP 2R) losing vs winning days\n",
       "Day = New York calendar date of entry (same key as data/processed/intra5_daily_R.parquet). Days with no INTRA-5 trade are excluded.\n"]
for per, lo, hi in (("2024 → end", "2024-01-01", "2026-12-31"), ("2017-04 → 2023", "2017-04-01", "2023-12-31")):
    d = day[(day.index >= lo) & (day.index <= hi) & (day.i5R != 0)].copy()
    d["group"] = np.select([d.i5R <= -1, d.i5R < 0, d.i5R < 1], ["loss ≤ −1R", "small loss", "small win"], "win ≥ 1R")
    t = d.groupby("group")[FEAT + ["i5R"]].median().reindex(["loss ≤ −1R", "small loss", "small win", "win ≥ 1R"])
    t["days"] = d.groupby("group").size()
    out += [f"\n## {per}: medians by INTRA-5 day result\n", t.round(2).to_markdown()]
    corr = d[FEAT].corrwith(d.i5R, method="spearman")
    out += ["\nSpearman correlation of each day feature with INTRA-5 day R:\n", corr.round(3).to_frame("rho").to_markdown()]
    # INTRA-5 R by trend-ratio and twap-cross terciles
    d["trend_q"] = pd.qcut(d.trend_ratio, 3, labels=["low", "mid", "high"])
    d["cross_q"] = pd.qcut(d.twap_cross.rank(method="first"), 3, labels=["few", "mid", "many"])
    out += ["\nINTRA-5 mean day R by trend-ratio tercile × TWAP-cross tercile:\n",
            d.pivot_table(index="trend_q", columns="cross_q", values="i5R", aggfunc="mean", observed=False).round(2).to_markdown()]
(config.REPORTS / "intra_rev_diagnosis.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
