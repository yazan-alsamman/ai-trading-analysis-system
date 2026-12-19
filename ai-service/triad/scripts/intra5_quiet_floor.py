"""QUIET-FLOOR step 0 (TREND): on days where the live rule has NOT picked anything yet, what would a lower threshold earn?
Research only; live stack untouched. Rule written before running:
  GO only if the extra trades (taken only while the day has no main pick yet) have TP2 R/trade > 0 with t >= 2 in 2024->end
  AND R/trade in 2017-23 not below the live book's (-0.059). Else STOP.
Also descriptive: zero-pick days split by the day's realised range (high vs low half), to answer "today moved but got nothing".
Writes reports/intra5_quiet_floor.md.
"""
import numpy as np
import pandas as pd

from tsr import config, intra5

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet", columns=["entry_idx", "entry_time", "rng_60", "day_range_rel"])
R["p"] = np.load(P / "intra5_scores_regens.npy"); R["r2"] = np.load(P / "intra5_dev_tp2_r.npy")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
R = R[np.isfinite(R.p)].reset_index(drop=True)
months = pd.period_range(R.m.min(), R.m.max(), freq="M"); tdays = R.groupby("m").d.nunique()


def thr_for(per_day):
    t = np.full(len(R), np.inf)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy()
        q = 1 - min(per_day * int(tdays.reindex(months[k - 3:k]).fillna(0).sum()) / prev.sum(), 1.0)
        t[(R.m == M).to_numpy()] = np.quantile(R.p.to_numpy()[prev], q)
    return t


R["thr"] = thr_for(5)
R = R[R.m >= pd.Period("2017-04", "M")].sort_values(["entry_idx", "p"], ascending=[True, False]).reset_index(drop=True)
main = (R.p >= R.thr).to_numpy()
# first main pick time per day; "no pick yet" = entry strictly before that time
first = R[main].groupby("d").entry_time.min()
R["first_main"] = R.d.map(first)
R["no_pick_yet"] = R.first_main.isna() | (R.entry_time < R.first_main)
daymain = R[main].drop_duplicates("entry_idx").groupby("d").size()
alld = pd.Index(sorted(R.d.unique()))
zero_days = alld[~alld.isin(daymain.index)]
# day "moved": realised day range relative (max of day_range_rel over the day) above the median of all days
moved = R.groupby("d").day_range_rel.max(); med = moved.median()


def stats(x):
    n = len(x)
    if n < 2:
        return {"n": n, "R/trade": np.nan, "t": np.nan, "totR": x.sum()}
    return {"n": n, "R/trade": x.mean(), "t": x.mean() / (x.std() / np.sqrt(n)), "totR": x.sum()}


WIN = {"2017-23": ("2017-04-01", "2023-12-31"), "2024->end": ("2024-01-01", "2026-12-31"), "2025->end": ("2025-01-01", "2026-12-31")}
rows = []
for per in (10, 20):
    R2 = R.copy()
    R2["tl"] = np.nan
    # recompute the low threshold on R2 directly (same rule, previous 3 months, all scored rows since 2017-01)
    full = pd.read_parquet(P / "intra5_rows.parquet", columns=["entry_time"]); full["p"] = np.load(P / "intra5_scores_regens.npy")
    full = full[np.isfinite(full.p)]
    full["m"] = full.entry_time.dt.tz_convert(None).dt.to_period("M")
    tdf = full.assign(d=full.entry_time.dt.tz_convert("America/New_York").dt.date).groupby("m").d.nunique()
    tm = {}
    for k, M in enumerate(pd.period_range(full.m.min(), full.m.max(), freq="M")):
        if k < 3:
            continue
        ms = pd.period_range(full.m.min(), full.m.max(), freq="M")[k - 3:k]
        s = full.p[full.m.isin(ms)].to_numpy(); nd = int(tdf.reindex(ms).fillna(0).sum())
        tm[M] = np.quantile(s, 1 - min(per * nd / len(s), 1.0))
    R2["tl"] = R2.m.map(tm)
    X = R2[(R2.p >= R2.tl) & (R2.p < R2.thr) & R2.no_pick_yet].drop_duplicates("entry_idx")
    for w, (a, b) in WIN.items():
        g = X[(X.d >= pd.Timestamp(a).date()) & (X.d <= pd.Timestamp(b).date())]
        nd = ((alld >= pd.Timestamp(a).date()) & (alld <= pd.Timestamp(b).date())).sum()
        rows.append({"floor": f"{per}/day", "window": w, **stats(g.r2), "/day": len(g) / nd,
                     "on zero-pick days": g.d.isin(zero_days).mean()})
        for lab, msk in (("moved day", g.d.map(moved) > med), ("quiet day", g.d.map(moved) <= med)):
            rows.append({"floor": f"{per}/day", "window": w + " · " + lab, **stats(g.r2[msk.to_numpy()])})
T = pd.DataFrame(rows)
main_b = R[main].drop_duplicates("entry_idx")
ref = {w: main_b[(main_b.d >= pd.Timestamp(a).date()) & (main_b.d <= pd.Timestamp(b).date())].r2.mean() for w, (a, b) in WIN.items()}
zshare = {w: (~pd.Index(alld[(alld >= pd.Timestamp(a).date()) & (alld <= pd.Timestamp(b).date())]).isin(daymain.index)).mean()
          for w, (a, b) in WIN.items()}
zmoved = {w: (moved.reindex(zero_days[(zero_days >= pd.Timestamp(a).date()) & (zero_days <= pd.Timestamp(b).date())]) > med).mean()
          for w, (a, b) in WIN.items()}
verdict = []
for per in (10, 20):
    s = T[(T.floor == f"{per}/day")].set_index("window")
    ok = (s.loc["2024->end", "R/trade"] > 0 and s.loc["2024->end", "t"] >= 2 and s.loc["2017-23", "R/trade"] >= ref["2017-23"])
    verdict.append(f"- floor {per}/day: {'GO' if ok else 'STOP'}")
out = ["# TREND QUIET-FLOOR step 0", "", __doc__.replace("\n", "  \n"), "",
       "Live book R/trade (TP2): " + ", ".join(f"{w} {v:+.3f}" for w, v in ref.items()), "",
       "Zero-pick days share: " + ", ".join(f"{w} {v:.0%}" for w, v in zshare.items()), "",
       "Of zero-pick days, share that MOVED (day range above the all-days median): " + ", ".join(f"{w} {v:.0%}" for w, v in zmoved.items()),
       "", T.round(3).to_markdown(index=False), "", "## Verdict", "", *verdict, ""]
(config.ROOT / "reports" / "intra5_quiet_floor.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out[3:]))
