"""T02-MACRO M0 — data audit of the Treasury yield store (no gold outcomes are computed here).
Writes research_v3/tracks/macro_intelligence/M0_DATA_AUDIT.md."""
import glob

import numpy as np
import pandas as pd
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar

from tsr import config

ROOT = config.ROOT / "research_v3"
RAW = ROOT / "datasets/raw/treasury/2026-12-02"
NY = "America/New_York"
L = ["# T02 M0 — data audit (2026-12-02)\n", "Spec: research_v3/experiments/registered/T02-MACRO.md. No gold outcome is computed in M0.\n"]


def read(pattern, exclude=()):
    fs = [f for f in glob.glob(str(RAW / pattern)) if not any(e in f for e in exclude)]
    d = pd.concat([pd.read_csv(f).rename(columns=lambda c: c.strip().lower()) for f in fs], ignore_index=True)
    d["date"] = pd.to_datetime(d["date"], format="mixed", errors="coerce")
    return d[d.date.notna()].drop_duplicates("date").set_index("date").sort_index()


T = pd.read_parquet(ROOT / "datasets/point_in_time/treasury_yields.parquet")
T = T[T.index >= "2010-01-01"]

# ---------- 1. coverage vs bond-market business days
L.append("## 1. Coverage\n")
days = pd.bdate_range(T.index.min(), T.index.max())
hol = set(USFederalHolidayCalendar().holidays(days.min(), days.max())) | set(GoodFriday.dates(days.min(), days.max()))
missing = days.difference(T.index)
cat = pd.Series(["federal holiday / Good Friday" if d in hol else "other" for d in missing], index=missing)
L.append(f"Range {T.index.min().date()} → {T.index.max().date()}; {len(T)} observation days; {len(days)} weekdays; missing weekdays "
         f"{len(missing)}: " + ", ".join(f"{k} {v}" for k, v in cat.value_counts().items()) + ".\n")
oth = cat[cat == "other"].index
L.append("Missing 'other' weekdays (bond-market closures such as Columbus/Veterans Day under SIFMA, or gaps): "
         + (", ".join(str(d.date()) for d in oth[:40]) + (" …" if len(oth) > 40 else "")) + "\n")
extra = T.index[T.index.isin(list(hol))]
L.append(f"Observations ON federal holidays/Good Friday: {len(extra)} ({', '.join(str(d.date()) for d in extra[:12])}).\n")
na = T[["real5", "real10", "nom2", "nom5", "nom10", "be10"]].isna().sum()
L.append("Missing values per column: " + ", ".join(f"{k} {v}" for k, v in na.items()) + ". Rows with a missing value: "
         + ", ".join(str(d.date()) for d in T.index[T[["real10", "nom10", "nom2"]].isna().any(axis=1)]) + "\n")
L.append("By year (rows): " + ", ".join(f"{y} {n}" for y, n in T.groupby(T.index.year).size().items()) + "\n")

# ---------- 2. revisions: the same dates in different archive files
L.append("## 2. Revisions (same date, different archive files)\n")
rows = []
for kind, comb, splits in (("real", "par-real-yield-curve-rates-2003-2023.csv", ["par-real-yield-curve-rates-2010-2019.csv", "par-real-yield-curve-rates-2020-2023.csv"]),
                           ("nominal", "par-yield-curve-rates-1990-2023.csv", ["par-yield-curve-rates-2010-2019.csv", "par-yield-curve-rates-2020-2023.csv"])):
    a = read(comb); b = read("__none__") if False else pd.concat([read(s) for s in splits]).sort_index()
    col = "10 yr"
    j = a[[col]].join(b[[col]], lsuffix="_combined", rsuffix="_split", how="inner").dropna()
    j = j[j.index >= "2010-01-01"]
    diff = (j[f"{col}_combined"] - j[f"{col}_split"]).abs()
    rows.append(dict(series=f"{kind} 10Y", overlapping_days=len(j), days_different=int((diff > 1e-9).sum()), max_abs_diff_pct=float(diff.max())))
cm = read("par-real-yield-curve-rates-current-month.csv"); y26 = read("par-real-yield-curve-rates-2026.csv")
jj = cm.join(y26, lsuffix="_cm", rsuffix="_y", how="inner")
rows.append(dict(series="real 10Y current-month vs 2026 file", overlapping_days=len(jj),
                 days_different=int(((jj["10 yr_cm"] - jj["10 yr_y"]).abs() > 1e-9).sum()) if len(jj) else 0, max_abs_diff_pct=np.nan))
L.append(pd.DataFrame(rows).to_markdown(index=False, floatfmt=".4f") + "\n")
L.append("Treasury publishes the par curves once per day and does not issue a vintage history; any later correction would overwrite the "
         "archive. The table checks whether the overlapping archives disagree (a sign of silent revisions).\n")

# ---------- 3. methodology / outliers
L.append("## 3. Methodology breaks and outliers (daily changes in bp)\n")
d = T[["real10", "nom10", "be10", "nom2"]].diff() * 100
sd = d.groupby(d.index.year).std()
L.append("Daily-change standard deviation by year (bp):\n\n" + sd.to_markdown(floatfmt=".1f") + "\n")
brk = pd.Timestamp("2021-12-06")
win = d[(d.index >= brk - pd.Timedelta(days=90)) & (d.index < brk + pd.Timedelta(days=90))]
L.append(f"Treasury moved the par curves to a monotone-convex method on 2021-12-06. Change on that day (bp): "
         + ", ".join(f"{c} {d.loc[brk, c]:+.1f}" for c in d.columns if brk in d.index)
         + f"; sd 90 days before / after: real10 {win[win.index < brk].real10.std():.1f} / {win[win.index >= brk].real10.std():.1f}.\n")
z = (d - d.rolling(250, min_periods=120).mean().shift(1)) / d.rolling(250, min_periods=120).std().shift(1)
big = z[(z.abs() > 5).any(axis=1)]
L.append(f"Changes beyond 5 past-only sd: {len(big)} days.\n\n" + (d.loc[big.index].round(1).to_markdown() if len(big) else "") + "\n")
L.append(f"Breakeven 10Y range {T.be10.min():.2f}% → {T.be10.max():.2f}%; real10 range {T.real10.min():.2f}% → {T.real10.max():.2f}%.\n")
shock = (z.real10.abs() >= 1.0)
L.append(f"Shock days with |z(Δreal10)| ≥ 1.0 (the M1 event rule): {int(shock.sum())} of {int(z.real10.notna().sum())} "
         f"({shock.mean():.0%}); by year: " + ", ".join(f"{y} {n}" for y, n in shock.groupby(shock.index.year).sum().items()) + ".\n")

# ---------- 4. publication timing and alignment with gold
L.append("## 4. Publication timing and decision-time alignment\n")
L.append("Evidence: the Treasury states the par curves are based on indicative closing quotes around 3:30 PM New York. The "
         "current-month file fetched on 2026-12-02 05:23 UTC (00:23 New York) already contained 2026-12-01 → D's value was public "
         "before D+1 00:30 New York. The registered rule (usable from D+1 08:00 New York) is at least 7.5 hours later than that. "
         "No historical posting log exists, so the conservative rule is KEPT.\n")
from factory_common import load  # noqa: E402  (scripts on path when run from the project root)
D = load(); idx = D["idx"]
T = T[T.publication_time > idx.min()]
pub = T.publication_time
j = idx.searchsorted(pd.DatetimeIndex(pub), side="left")
okj = j < len(idx)
dec = pd.Series(pd.NaT, index=T.index, dtype="datetime64[ns, UTC]")
dec[okj] = idx[j[okj]]
gap = (dec - pub).dt.total_seconds() / 3600
L.append(f"Decision bar = first GOLD M1 bar at/after publication. Gold data covers {idx.min().date()} → {idx.max().date()}; observations "
         f"with a decision bar: {int(okj.sum())}. Gap publication → decision (hours): median {gap.median():.2f}, "
         f"90% {gap.quantile(0.9):.1f}, max {gap.max():.1f} (weekends: Friday's value → Sunday evening open).\n")
dow = pd.DatetimeIndex(dec[okj]).tz_convert(NY).day_name().value_counts()
L.append("Decision weekday (New York): " + ", ".join(f"{k} {v}" for k, v in dow.items()) + ".\n")
L.append("Overlap note: with daily events and a 72-hour horizon, up to 3 trades overlap; M4 uses day-block bootstrap for this reason.\n")

# ---------- 5. issues found and corrections registered BEFORE any gold result
L.append("## 5. Corrections to the T02 spec found by M0 (applied before any gold outcome is computed)\n")
L.append("- **M3 start year:** the spec says 'expanding from 2013', but our FxPro GOLD M1 starts 2016-01-03. M3 therefore trains first on "
         "2016–2018 (the exploration period) and scores from 2019. Yield z-scores still use history from 2010.\n"
         "- Publication rule unchanged (D+1 08:00 New York).\n"
         "- Holiday handling: days without a Treasury observation produce no event; a missing value (1 day) is dropped, never filled.\n")
(ROOT / "tracks/macro_intelligence").mkdir(parents=True, exist_ok=True)
(ROOT / "tracks/macro_intelligence/M0_DATA_AUDIT.md").write_text("\n".join(L), encoding="utf-8")
print("\n".join(L))
