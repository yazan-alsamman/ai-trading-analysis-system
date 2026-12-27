"""INTRA-NQ step 2 (docs/INTRA_NQ.md): C+D walk-forward, 5/day threshold, no-cap book, placebos, correlation and combined book
vs INTRA-5 TP2. Writes reports/intra_nq.md."""
import datetime as dt

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import config, intra5
from tsr.pipeline import PARAMS

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra_nq_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
X = R[intra5.FEAT]
months = pd.period_range("2017-01", str(R.m.max()), freq="M")
tdays = R.groupby("m").d.nunique()
END = R.entry_time.max().tz_convert("America/New_York").date()


def reg(seed):
    f = P / f"intra_nq_scores_reg_s{seed}.npy"
    if f.exists():
        return np.load(f)
    p = np.full(len(R), np.nan)
    for M in months:
        tr = ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = (R.m == M).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        p[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], R.r[tr].clip(-1.2, 4.0)).predict(X[te])
    np.save(f, p); print("seed", seed, flush=True)
    return p


p = np.nanmean(np.vstack([reg(0), reg(1), reg(2)]), axis=0)
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    if prev.sum() == 0:
        continue
    sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[k - 3:k]).sum())))
B = R[sel].assign(score=p[sel]).sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def days_between(lo, hi):
    return pd.Index(sorted(d for d in R.d.unique() if lo <= d <= hi))


def stats(g, col, lo, hi):
    g = g[(g.d >= lo) & (g.d <= hi)]
    days = days_between(lo, hi)
    day = g[col].groupby(g.d).sum().reindex(days, fill_value=0.0)
    eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    x = g[col]
    return {"R": x.mean(), "t": x.mean() / (x.std() / np.sqrt(len(x))), "/day": len(x) / len(days), "totR": day.sum(),
            "Sharpe(d)": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd) if dd < 0 else np.nan}, day


PER = (("2017-04..23", dt.date(2017, 4, 1), dt.date(2023, 12, 31)), ("2024→end", dt.date(2024, 1, 1), END),
       ("2025→end", dt.date(2025, 1, 1), END))
rows, daily = [], {}
for col, lab in (("r", "MAIN no target"), ("r_tp2", "SECONDARY TP2")):
    for per, lo, hi in PER:
        s, d = stats(B, col, lo, hi)
        rows.append({"variant": lab, "period": per, **s})
        daily[(lab, per)] = d
pair = {}
for cid, g in R.groupby("cid"):
    if len(g) == 2:
        a, b_ = g.index; pair[a] = b_; pair[b_] = a
lo25 = dt.date(2025, 1, 1)
PL = {("P-SIDE", "r"): [], ("P-PICK", "r"): [], ("P-SIDE", "r_tp2"): [], ("P-PICK", "r_tp2"): []}
idx_sel = B.index.to_numpy()
for seed in range(20):
    rng = np.random.default_rng(seed)
    flip = rng.random(len(idx_sel)) < 0.5
    Z = R.loc[[pair.get(i, i) if f else i for i, f in zip(idx_sel, flip)]]
    Z = Z[Z.d >= lo25]
    for col in ("r", "r_tp2"):
        PL[("P-SIDE", col)].append(Z[col].mean())
    pick = []
    for M, g in B.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    Z = R.loc[pick]; Z = Z[Z.d >= lo25]
    for col in ("r", "r_tp2"):
        PL[("P-PICK", col)].append(Z[col].mean())
PLt = pd.DataFrame({f"{k[0]} {k[1]}": {"median": np.median(v), "q95": np.quantile(v, .95)} for k, v in PL.items()})

# correlation and combined book vs INTRA-5 TP2, 2024 → end (common dates)
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
I5.index = pd.Index([pd.Timestamp(x).date() for x in I5.index])
lo24 = dt.date(2024, 1, 1); hi = min(END, max(I5.index))
days = pd.Index(sorted(set(days_between(lo24, hi)) | set(d for d in I5.index if lo24 <= d <= hi)))
i5 = I5.reindex(days, fill_value=0.0)
comb_rows, gates_by = [], {}
for col, lab in (("r", "MAIN no target"), ("r_tp2", "SECONDARY TP2")):
    nq = B[(B.d >= lo24) & (B.d <= hi)][col].groupby(B[(B.d >= lo24) & (B.d <= hi)].d).sum().reindex(days, fill_value=0.0)
    both = (i5 != 0) | (nq != 0)
    corr_all, corr_active = i5.corr(nq), i5[both].corr(nq[both])
    res = {}
    for w in (0.0, 0.5, 1.0):
        s = i5 + w * nq; eq = s.cumsum(); dd = (eq - eq.cummax()).min()
        res[w] = s.sum() / abs(dd)
        comb_rows.append({"variant": lab, "NQ weight": w, "totR": s.sum(), "maxDD": dd, "ret/DD": s.sum() / abs(dd),
                          "Sharpe(d)": s.mean() / s.std() * np.sqrt(252)})
    T = pd.DataFrame([r for r in rows if r["variant"] == lab]).set_index("period")
    g1 = T.loc["2025→end", "R"] > 0 and T.loc["2025→end", "t"] >= 2
    g2 = T.loc["2025→end", "R"] > PLt.loc["q95", f"P-SIDE {col}"] and T.loc["2025→end", "R"] > PLt.loc["q95", f"P-PICK {col}"]
    g3 = T.loc["2024→end", "R"] > 0
    g4 = corr_all <= 0.10
    g5 = res[0.5] > res[0.0] and res[1.0] > res[0.0]
    gates_by[lab] = {"G1 R>0 & t≥2": g1, "G2 > placebo q95": g2, "G3 2024→ positive": g3, f"G4 corr ≤ 0.10 ({corr_all:+.3f}; active days {corr_active:+.3f})": g4,
                     "G5 combined ret/DD up at 0.5 & 1.0": g5, "VERDICT": "PASS" if all((g1, g2, g3, g4, g5)) else "FAIL"}
T = pd.DataFrame(rows)
piv = T.pivot(index="variant", columns="period")
Y = pd.DataFrame({"no target": B.groupby(B.m.dt.year).r.mean(), "TP2": B.groupby(B.m.dt.year).r_tp2.mean(), "n": B.groupby(B.m.dt.year).size()})
md = [open("docs/INTRA_NQ.md", encoding="utf-8").read(), "\n# Results\n", piv.round(3).to_markdown(),
      "\n## Placebos 2025 → end (avg R)\n", PLt.round(3).to_markdown(),
      "\n## Combined with INTRA-5 TP2, 2024-01 → %s (daily R)\n" % hi, pd.DataFrame(comb_rows).round(3).to_markdown(index=False),
      "\n## Gates\n"] + [f"- **{lab}**: " + "; ".join(f"{k} {'✓' if v is True else ('✗' if v is False else v)}" for k, v in g.items()) for lab, g in gates_by.items()] + \
     ["\n## R by year\n", Y.round(3).to_markdown()]
(config.REPORTS / "intra_nq.md").write_text("\n".join(md), encoding="utf-8")
B.drop(columns=[c for c in B.columns if c in intra5.FEAT and c not in ("side", "ctype", "with_trigger")]).to_parquet(P / "intra_nq_book.parquet")
print("\n".join(md[1:]).encode("ascii", "replace").decode())
