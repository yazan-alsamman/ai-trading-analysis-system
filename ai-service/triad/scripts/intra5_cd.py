"""INTRA-5 C+D = 3-seed ensemble of LightGBM REGRESSION on net R (clipped [−1.2, 4]), mean prediction; 5/day threshold from the
previous 3 months' OOS scores; no cap; one side per minute. One planned test after reports/intra5_improve.md.
Compared with V0, C, D; placebos P-SIDE / P-PICK (20 seeds). Saves data/processed/intra5_scores_regens.npy, reports/intra5_cd.md."""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import config, intra5
from tsr.pipeline import PARAMS

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
X = R[intra5.FEAT]
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()


def reg(seed):
    f = P / f"intra5_scores_reg_s{seed}.npy"
    if f.exists():
        return np.load(f)
    p = np.full(len(R), np.nan)
    for M in months:
        tr = ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = (R.m == M).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        p[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], R.r[tr].clip(-1.2, 4.0)).predict(X[te])
    np.save(f, p); print("reg seed", seed, flush=True)
    return p


pE = np.nanmean(np.vstack([reg(0), reg(1), reg(2)]), axis=0)
np.save(P / "intra5_scores_regens.npy", pE)
p0 = np.load(P / "intra5_scores_trail12.npy")
pC = np.nanmean(np.vstack([p0, np.load(P / "intra5_scores_clf_s1.npy"), np.load(P / "intra5_scores_clf_s2.npy")]), axis=0)
pD = reg(0)


def book(p, per_day=5.0):
    sel = np.zeros(len(R), bool)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        nd = int(tdays.reindex(months[k - 3:k]).sum())
        sel |= (R.m == M).to_numpy() & (p >= np.quantile(p[prev], 1 - min(per_day * nd / prev.sum(), 1.0)))
    return R[sel].assign(score=p[sel]).sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def metrics(B, lo, hi):
    g = B[(B.m >= pd.Period(lo, "M")) & (B.m <= pd.Period(hi, "M"))]
    nd = tdays[(tdays.index >= pd.Period(lo, "M")) & (tdays.index <= pd.Period(hi, "M"))]
    days = pd.Index(sorted(R[R.m.isin(nd.index)].d.unique()))
    day = g.r.groupby(g.d).sum().reindex(days, fill_value=0.0); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))), "/day": len(g) / nd.sum(), "totR": day.sum(),
            "Sharpe(d)": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd), "worst day": day.min()}


pair = {}
for cid, g in R.groupby("cid"):
    if len(g) == 2:
        a, b = g.index; pair[a] = b; pair[b] = a
rows, books = [], {}
for name, p in (("V0", p0), ("C ens-clf", pC), ("D reg", pD), ("C+D ens-reg", pE)):
    B = book(p); books[name] = B
    for per, lo, hi in (("2017-23", "2017-04", "2023-12"), ("2024-26", "2024-01", "2026-12"), ("2025-26", "2025-01", "2026-12")):
        rows.append({"variant": name, "period": per, **metrics(B, lo, hi)})
B = books["C+D ens-reg"]; ps, pp = [], []
for seed in range(20):
    rng = np.random.default_rng(seed)
    idx = B.index.to_numpy(); flip = rng.random(len(idx)) < .5
    Z = R.loc[[pair.get(i, i) if f else i for i, f in zip(idx, flip)]]; ps.append(Z[Z.m >= pd.Period("2024-01", "M")].r.mean())
    pick = []
    for M, g in B.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    Z = R.loc[pick]; pp.append(Z[Z.m >= pd.Period("2024-01", "M")].r.mean())
T = pd.DataFrame(rows)
piv = T.pivot(index="variant", columns="period").reindex(["V0", "C ens-clf", "D reg", "C+D ens-reg"])
Y = pd.DataFrame({k: b.groupby(b.m.dt.year).r.mean() for k, b in books.items()})
M2 = B[B.m >= pd.Period("2025-01", "M")].groupby("m").r.agg(["size", "sum", "mean"])
md = [__doc__.replace("\n", "  \n"), "## Results\n", piv.round(3).to_markdown(),
      f"\nC+D placebos 2024-26: P-SIDE median {np.median(ps):+.3f} q95 {np.quantile(ps, .95):+.3f}; P-PICK median {np.median(pp):+.3f} q95 {np.quantile(pp, .95):+.3f}",
      "\n## Avg R by year\n", Y.round(3).to_markdown(), "\n## C+D monthly 2025-26\n", M2.round(3).to_markdown()]
(config.REPORTS / "intra5_cd.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[1:]))
