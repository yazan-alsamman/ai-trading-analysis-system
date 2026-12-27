"""INTRA-5 DEV 2 — COST-GATE (docs/INTRA5_DEV_COSTGATE.md, pre-registered). Research only. Writes reports/intra5_dev_costgate.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as C  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet"); p = np.load(P / "intra5_scores_regens.npy")
R["r2"] = np.load(P / "intra5_dev_tp2_r.npy")
D = load(); spr = C.effective_spread(D["bars"]["spread"])
R["cost_R"] = (2 * C.commission_per_unit_side + spr[R.i.to_numpy()] + 2 * C.slip_market) / R.risk
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
months = pd.period_range("2017-01", "2026-11", freq="M"); td = R.groupby("m").d.nunique()
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(td.reindex(months[k - 3:k]).sum())))
B = R[sel].assign(s=p[sel]).sort_values(["entry_idx", "s"], ascending=[True, False]).drop_duplicates("entry_idx")
WIN = (("2017-23", "2017-04", "2023-12"), ("2024→end", "2024-01", "2026-11"), ("2025→end", "2025-01", "2026-11"))


def inwin(X, lo, hi):
    return X[(X.m >= pd.Period(lo, "M")) & (X.m <= pd.Period(hi, "M"))]


def metrics(K, lo, hi):
    g = inwin(K, lo, hi); days = pd.Index(sorted(inwin(R, lo, hi).d.unique()))
    day = g.r2.groupby(g.d).sum().reindex(days, fill_value=0.0); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"n": len(g), "R/trade": g.r2.mean(), "t": g.r2.mean() / (g.r2.std() / np.sqrt(len(g))), "/day": len(g) / len(days),
            "totR": day.sum(), "Sharpe(d)": day.mean() / day.std() * np.sqrt(252) if day.std() > 0 else np.nan,
            "maxDD": dd, "ret/DD": day.sum() / abs(dd) if dd < 0 else np.nan, "worst day": day.min()}


books = {"REF": B}
for c in (0.04, 0.06, 0.08, 0.10):
    books[f"G{int(round(c * 100)):02d}"] = B[B.cost_R <= c]
T = pd.DataFrame([{"variant": k, "window": w, **metrics(K, lo, hi)} for k, K in books.items() for w, lo, hi in WIN]).set_index(["variant", "window"])
G = books["G06"]; skipped = B[B.cost_R > 0.06]
# P-SKIP: same number of skips per month, random
ps = []
nskip = skipped.groupby("m").size()
for seed in range(20):
    rng = np.random.default_rng(seed); keep = []
    for M, g in B.groupby("m"):
        k_ = int(nskip.get(M, 0)); ix = g.index.to_numpy()
        keep += list(rng.choice(ix, size=len(ix) - k_, replace=False)) if k_ < len(ix) else []
    Z = inwin(R.loc[keep], "2017-04", "2023-12"); ps.append(Z.r2.mean() if len(Z) else np.nan)
ps = np.array(ps)
# P-SIDE / P-PICK on the kept G06 book
pair = {}
for cid, g in R.groupby("cid"):
    if len(g) == 2:
        a, b = g.index; pair[a] = b; pair[b] = a
pl = {w: {"P-SIDE": [], "P-PICK": []} for w in ("2024→end", "2025→end")}
for seed in range(20):
    rng = np.random.default_rng(seed); ix = G.index.to_numpy(); flip = rng.random(len(ix)) < .5
    ZS = R.loc[[pair.get(i, i) if f else i for i, f in zip(ix, flip)]]; pick = []
    for M, g in G.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    ZP = R.iloc[pick]
    for w, lo, hi in WIN[1:]:
        pl[w]["P-SIDE"].append(inwin(ZS, lo, hi).r2.mean()); pl[w]["P-PICK"].append(inwin(ZP, lo, hi).r2.mean())
PL = pd.DataFrame([{"window": w, "placebo": nm, "median": np.median(v), "q95": np.quantile(v, .95)} for w, d in pl.items() for nm, v in d.items()])
# gate
g_, ref = T.loc["G06"], T.loc["REF"]
k23, s23 = inwin(G, "2017-04", "2023-12").r2, inwin(skipped, "2017-04", "2023-12").r2
diff = k23.mean() - s23.mean(); tw = diff / np.sqrt(k23.var() / len(k23) + s23.var() / len(s23))
q95 = PL.groupby("window").q95.max()
GATE = {"1 current regime not hurt (ret/DD ≥ 0.95×REF, Sharpe ≥ REF−0.05)":
            all(g_.loc[w, "ret/DD"] >= 0.95 * ref.loc[w, "ret/DD"] and g_.loc[w, "Sharpe(d)"] >= ref.loc[w, "Sharpe(d)"] - 0.05 for w in ("2024→end", "2025→end")),
        "2a 2017-23 kept R > P-SKIP q95": k23.mean() > np.nanquantile(ps, .95),
        "2b 2017-23 kept − skipped ≥ 0.05, t ≥ 2": diff >= 0.05 and tw >= 2,
        "3 2017-23 totR and maxDD better than REF": g_.loc["2017-23", "totR"] > ref.loc["2017-23", "totR"] and g_.loc["2017-23", "maxDD"] > ref.loc["2017-23", "maxDD"],
        "4 beats P-SIDE and P-PICK q95 (2024→end, 2025→end)": all(g_.loc[w, "R/trade"] > q95[w] for w in ("2024→end", "2025→end"))}
bins = [0, 0.03, 0.06, 0.10, 0.15, 0.20, 1.0]
B["cb"] = pd.cut(B.cost_R, bins)
CB = pd.concat({w: inwin(B, lo, hi).groupby("cb", observed=True).agg(n=("r2", "size"), R=("r2", "mean"), gross_approx=("r2", lambda x: (x + B.loc[x.index, "cost_R"]).mean()))
                for w, lo, hi in WIN[:2]}, axis=1)
Y = pd.DataFrame({"REF R": B.groupby(B.m.dt.year).r2.mean(), "G06 R": G.groupby(G.m.dt.year).r2.mean(),
                  "kept share": G.groupby(G.m.dt.year).size() / B.groupby(B.m.dt.year).size(),
                  "skipped R": skipped.groupby(skipped.m.dt.year).r2.mean()})
r23 = inwin(B, "2017-04", "2023-12")
md = [open("docs/INTRA5_DEV_COSTGATE.md", encoding="utf-8").read(), "\n# Results (one run, 2026-11-28)\n",
      "## Books (TP2 exit)\n", T.round(3).to_markdown(),
      f"\n2017-23: G06 kept R {k23.mean():+.3f} (n {len(k23)}) vs skipped {s23.mean():+.3f} (n {len(s23)}), diff {diff:+.3f}, Welch t {tw:.2f};"
      f" P-SKIP kept R median {np.nanmedian(ps):+.3f}, q95 {np.nanquantile(ps, .95):+.3f}.",
      f"REF 2017-23 gross ≈ {(r23.r2 + r23.cost_R).mean():+.3f}R before costs (avg cost {r23.cost_R.mean():.3f}R).\n",
      "## Placebos on the kept G06 book\n", PL.round(3).to_markdown(index=False),
      "\n## Gate (G06)\n", "\n".join(f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in GATE.items()),
      f"\n**Verdict: {'PASS → candidate (user decision)' if all(GATE.values()) else 'FAIL'}**\n",
      "## R by cost bucket (REF picks, TP2; gross ≈ R + ex-ante cost)\n", CB.round(3).to_markdown(),
      "\n## By year\n", Y.round(3).to_markdown()]
(config.REPORTS / "intra5_dev_costgate.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
