"""Regime factory walk-forward (docs/REGIME_FACTORY.md, pre-registered 2026-11-27). Writes reports/regime_factory.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import E2S, STD, TARGETS, botx_book, families, load, monthly, run_cfg  # noqa: E402
from tsr import config  # noqa: E402

NREP = 20
D = load(); F = families(D)
allm = pd.period_range("2016-01", "2026-11", freq="M")
tdays = pd.Series(pd.bdate_range("2016-01-01", "2026-11-30")).dt.to_period("M").value_counts().reindex(allm)


def grid(fam_sigs, rng=None):
    N, S = {}, {}
    for p, s in fam_sigs.items():
        if rng is not None:
            s = (s != 0).astype(np.int8) * rng.choice(np.array([-1, 1], np.int8), len(s))
        for t in TARGETS:
            for e in E2S:
                n_, s_ = monthly(D, run_cfg(D, s, t, e), allm)
                N[(p, t, e)], S[(p, t, e)] = n_, s_
    return pd.DataFrame(N), pd.DataFrame(S)


def procedure(N, S):
    rows = []
    for k in range(6, len(allm)):
        n6, s6 = N.iloc[k - 6:k].sum(), S.iloc[k - 6:k].sum()
        avg6 = (s6 / n6.replace(0, np.nan)).where(n6 / tdays.iloc[k - 6:k].sum() >= 1)
        if avg6.notna().any() and avg6.max() > 0:
            b = avg6.idxmax(); rows.append((allm[k], N[b].iloc[k], S[b].iloc[k], str(b), avg6.max()))
        else:
            rows.append((allm[k], 0, 0.0, "", np.nan))
    return pd.DataFrame(rows, columns=["m", "n", "R", "pick", "avg6"])


def stats(P):
    eq = P.R.cumsum().to_numpy(); dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    on = P[P.n > 0]
    t = on.R.mean() / (on.R.std() / np.sqrt(len(on))) if len(on) > 2 else np.nan
    return {"months ON": len(on), "trades": int(P.n.sum()), "total R": P.R.sum(), "avg R/trade": P.R.sum() / max(P.n.sum(), 1),
            "t (monthly)": t, "max DD": dd, "ret/DD": P.R.sum() / abs(dd) if dd < 0 else np.nan,
            "R 2016-23": P[P.m.astype(str) < "2024-01"].R.sum(), "R 2024-26": P[P.m.astype(str) >= "2024-01"].R.sum()}


# BOTX reference (its own 18-config grid, same procedure)
arr = (D["o"], D["h"], D["l"], D["c"], D["spr"])
BN, BS = {}, {}
for tpm in (0.4, 0.6, 1.0):
    for e2m in (1.0, 2.0):
        for thr in (0.2, 0.3, 0.5):
            C = pd.DataFrame(botx_book(*arr, D["A"], D["end_i"], D["ok"], STD.slip_market, tpm, e2m, thr), columns=["i", "R", "j"])
            BN[(thr, tpm, e2m)], BS[(thr, tpm, e2m)] = monthly(D, C, allm)
botx = procedure(pd.DataFrame(BN), pd.DataFrame(BS))

real, rows, yr = {}, [], {"BOTX (ref)": botx.groupby(botx.m.dt.year).R.sum()}
for fam, sigs in F.items():
    real[fam] = procedure(*grid(sigs))
    yr[fam] = real[fam].groupby(real[fam].m.dt.year).R.sum()
    print(fam, round(real[fam].R.sum(), 1), flush=True)
plc_max, plc_all = [], []
for rep in range(NREP):
    tots = []
    for fi, (fam, sigs) in enumerate(F.items()):
        P = procedure(*grid(sigs, np.random.default_rng(1000 * rep + fi)))
        tots.append(P.R.sum()); plc_all.append((rep, fam, P.R.sum()))
    plc_max.append(max(tots))
    print("placebo rep", rep, round(max(tots), 1), flush=True)
q95 = float(np.quantile(plc_max, 0.95))
for fam, P in real.items():
    s = stats(P)
    g1 = s["total R"] > 0 and s["t (monthly)"] >= 2
    g2 = s["total R"] > q95
    g3 = (s["ret/DD"] or 0) >= 2
    corr = P.set_index("m").R.corr(botx.set_index("m").R)
    rows.append({"family": fam, **s, "corr BOTX (monthly)": corr, "G1": g1, "G2 > placebo q95": g2, "G3": g3,
                 "verdict": "PASS" if (g1 and g2 and g3) else "FAIL"})
rows.append({"family": "BOTX (ref)", **stats(botx)})
T = pd.DataFrame(rows)
PL = pd.DataFrame(plc_all, columns=["rep", "family", "total R"])
Y = pd.DataFrame(yr).fillna(0)
recent = {fam: P.tail(12).set_index(P.tail(12).m.astype(str))[["pick", "avg6", "n", "R"]] for fam, P in real.items()}
md = [open("docs/REGIME_FACTORY.md", encoding="utf-8").read().split("## Gates")[0].split("## Step 2")[0],
      "# Results (walk-forward 2016-07 → 2026-11)\n", T.round(3).to_markdown(index=False),
      f"\nPlacebo (same minutes, random side, {NREP} replicates): family-wise max total R median {np.median(plc_max):.1f}, "
      f"q95 **{q95:.1f}**, max {max(plc_max):.1f}. Per-family placebo mean total R:\n",
      PL.groupby("family")["total R"].describe()[["mean", "50%", "max"]].round(1).to_markdown(),
      "\n## R by year\n", Y.round(1).to_markdown()]
for fam, R_ in recent.items():
    md += [f"\n### {fam}: last 12 months (pick = param, target, E2)\n", R_.round(3).to_markdown()]
(config.REPORTS / "regime_factory.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:6]))
