"""INTRA-REV step 3 (docs/INTRA_REV.md): monthly 3-seed LightGBM regression, 5/day threshold, no cap, placebos, gates and
correlation with INTRA-5 (C+D TP2). One planned run. Writes reports/intra_rev.md."""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import config, intra5
from tsr.pipeline import PARAMS

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra_rev_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
FEAT = ["family", "with_trigger", "side"] + intra5.CTX + ["dev_twap", "to_high", "to_low", "trend_so_far", "twap_cross",
                                                        "failed_so_far", "min_since_high", "min_since_low"]
X = R[FEAT]
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()
SC = P / "intra_rev_scores.npy"
if SC.exists():
    p = np.load(SC)
else:
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(R), np.nan)
        for M in months:
            tr = ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = (R.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], R.r[tr].clip(-1.2, 4.0)).predict(X[te])
        ps.append(q); print("seed", seed, flush=True)
    p = np.nanmean(np.vstack(ps), axis=0); np.save(SC, p)
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    if prev.sum() == 0:
        continue
    sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[k - 3:k]).sum())))
B = R[sel].assign(score=p[sel]).sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
ALLD = pd.Index(sorted(set(R[R.m >= pd.Period("2017-04", "M")].d.unique()) | set(I5.index)))


def daily(x, lo, hi):
    dd_ = pd.Index([d for d in ALLD if pd.Timestamp(lo).date() <= d <= pd.Timestamp(hi).date()])
    return x.groupby(x.d).r.sum().reindex(dd_, fill_value=0.0), dd_


def stats(x, lo, hi):
    g = x[(x.d >= pd.Timestamp(lo).date()) & (x.d <= pd.Timestamp(hi).date())]
    day, dd_ = daily(g, lo, hi)
    eq = day.cumsum(); mdd = (eq - eq.cummax()).min()
    nd = R[(R.d >= pd.Timestamp(lo).date()) & (R.d <= pd.Timestamp(hi).date())].d.nunique()
    return {"R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))) if len(g) > 2 else np.nan, "/day": len(g) / max(nd, 1),
            "totR": day.sum(), "Sharpe(d)": day.mean() / day.std() * np.sqrt(252) if day.std() > 0 else np.nan, "maxDD": mdd,
            "ret/DD": day.sum() / abs(mdd) if mdd < 0 else np.nan}


PER = (("2017-04..23", "2017-04-01", "2023-12-31"), ("2024-26", "2024-01-01", "2026-12-31"), ("2025-26", "2025-01-01", "2026-12-31"))
rows = [{"book": "INTRA-REV", "period": per, **stats(B, lo, hi)} for per, lo, hi in PER]
# placebos (2025-26 and 2024-26 R)
pair = {}
for cid, g in R.groupby("cid"):
    if len(g) == 2:
        a_, b_ = g.index; pair[a_] = b_; pair[b_] = a_
idx_sel = B.index.to_numpy()
pl = {"P-SIDE": [], "P-PICK": []}
for seed in range(20):
    rng = np.random.default_rng(seed)
    flip = rng.random(len(idx_sel)) < .5
    Z = R.loc[[pair.get(i, i) if f else i for i, f in zip(idx_sel, flip)]]
    pl["P-SIDE"].append((Z[Z.d >= pd.Timestamp("2025-01-01").date()].r.mean(), Z[Z.d >= pd.Timestamp("2024-01-01").date()].r.mean()))
    pick = []
    for M, g in B.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    Z = R.loc[pick]
    pl["P-PICK"].append((Z[Z.d >= pd.Timestamp("2025-01-01").date()].r.mean(), Z[Z.d >= pd.Timestamp("2024-01-01").date()].r.mean()))
PL = {k: np.array(v) for k, v in pl.items()}
# correlation and combined book (2024 → end)
rev_d, dd24 = daily(B[B.d >= pd.Timestamp("2024-01-01").date()], "2024-01-01", "2026-12-31")
i5_d = I5.reindex(dd24, fill_value=0.0)
corr = rev_d.corr(i5_d)
corr25 = rev_d[rev_d.index >= pd.Timestamp("2025-01-01").date()].corr(i5_d[i5_d.index >= pd.Timestamp("2025-01-01").date()])
comb = []
for w in (0.0, 0.5, 1.0):
    s = i5_d + w * rev_d
    eq = s.cumsum(); mdd = (eq - eq.cummax()).min()
    comb.append({"INTRA-REV weight": w, "totR": s.sum(), "Sharpe(d)": s.mean() / s.std() * np.sqrt(252), "maxDD": mdd, "ret/DD": s.sum() / abs(mdd)})
CB = pd.DataFrame(comb)
# INTRA-REV on INTRA-5 losing / winning days (2024 → end)
lose = i5_d < 0; win = i5_d > 0
onl = pd.DataFrame({"INTRA-5 day": ["losing", "winning", "no INTRA-5 trade"],
                    "days": [int(lose.sum()), int(win.sum()), int((i5_d == 0).sum())],
                    "INTRA-REV R sum": [rev_d[lose].sum(), rev_d[win].sum(), rev_d[i5_d == 0].sum()],
                    "INTRA-REV R per day": [rev_d[lose].mean(), rev_d[win].mean(), rev_d[i5_d == 0].mean()]})
m = pd.DataFrame(rows).set_index("period")
g1 = m.loc["2025-26", "R"] > 0 and m.loc["2025-26", "t"] >= 2
g2 = m.loc["2025-26", "R"] > np.quantile(PL["P-SIDE"][:, 0], .95) and m.loc["2025-26", "R"] > np.quantile(PL["P-PICK"][:, 0], .95)
g3 = m.loc["2024-26", "totR"] > 0
g4 = corr <= 0.10
g5 = CB.loc[CB["INTRA-REV weight"] > 0, "ret/DD"].max() > CB.loc[0, "ret/DD"]
gates = {"G1 R>0 & t>=2 (2025-26)": g1, "G2 > placebo q95": g2, "G3 2024-26 positive": g3, "G4 corr <= 0.10": g4, "G5 combined ret/DD up": g5}
verdict = "PASS" if all(gates.values()) else "FAIL"
Y = B.groupby(B.entry_time.dt.year).agg(trades=("r", "size"), avgR=("r", "mean"), totR=("r", "sum"))
FAM = B[B.d >= pd.Timestamp("2024-01-01").date()].groupby("family").agg(trades=("r", "size"), avgR=("r", "mean"))
md = [open("docs/INTRA_REV.md", encoding="utf-8").read(), "\n# Results (one run)\n", m.round(3).to_markdown(),
      f"\nPlacebos (20 seeds) avg R 2025-26 / 2024-26: P-SIDE median {np.median(PL['P-SIDE'][:,0]):+.3f} q95 {np.quantile(PL['P-SIDE'][:,0],.95):+.3f} / "
      f"{np.median(PL['P-SIDE'][:,1]):+.3f} q95 {np.quantile(PL['P-SIDE'][:,1],.95):+.3f}; P-PICK median {np.median(PL['P-PICK'][:,0]):+.3f} "
      f"q95 {np.quantile(PL['P-PICK'][:,0],.95):+.3f} / {np.median(PL['P-PICK'][:,1]):+.3f} q95 {np.quantile(PL['P-PICK'][:,1],.95):+.3f}",
      f"\nDaily correlation with INTRA-5 (C+D TP2): 2024 → end {corr:+.3f}; 2025 → end {corr25:+.3f}",
      "\n## Combined daily book 2024 → end (INTRA-5 TP2 at 1R + INTRA-REV at weight)\n", CB.round(3).to_markdown(index=False),
      "\n## INTRA-REV on INTRA-5's losing / winning days (2024 → end)\n", onl.round(3).to_markdown(index=False),
      "\n## By year\n", Y.round(3).to_markdown(), "\n## By family (2024 → end)\n", FAM.round(3).to_markdown(),
      "\n## Gates\n" + "\n".join(f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in gates.items()) + f"\n\n**Verdict: {verdict}**"]
(config.REPORTS / "intra_rev.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]).encode("ascii", "replace").decode())
