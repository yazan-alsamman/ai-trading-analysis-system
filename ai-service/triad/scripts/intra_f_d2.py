"""INTRA-F Phase D2 (docs/INTRA_F.md): TOP-7 and CONSENSUS selection layers vs SEPARATE. One run. Writes reports/intra_f_d2.md."""
import numpy as np
import pandas as pd

from tsr import config

ns = {}
exec(open("scripts/intra_f_b.py", encoding="utf-8").read().split("rows_out, mons = [], []")[0], ns)
R, FIVE, WIN, SCORED, TRADED = ns["R"], ns["FIVE"], ns["WIN"], ns["SCORED"], ns["TRADED"]
r_by = ns["r_by"]
P = config.DATA / "processed"
allrows, parts = [], []
for f in FIVE:
    X, feats = ns["rows"]([f]); p = ns["score"](X, feats)
    allrows.append(X.assign(score=p, fam=f)); parts.append(ns["select"](X, p, 5).assign(fam=f))
    print(f, "scored", flush=True)
ALL = pd.concat(allrows, ignore_index=True)
ALL[["i", "side", "fam", "score"]].to_parquet(P / "intra_f_sep_scores.parquet")
SEP = ns["one_side"](pd.concat(parts, ignore_index=True))

# TOP-7: best family score per (minute, side), 7 picks/day threshold from the previous 3 months
U = ALL.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
TOP = ns["one_side"](ns["select"](U.drop(columns="score"), U.score.to_numpy(), 7).assign(fam=U.fam))
# CONSENSUS: another family, same side, same minute or the 30 minutes before (causal)
S = SEP.sort_values("entry_idx").reset_index(drop=True)
keep = np.zeros(len(S), bool)
ei, sd, fm = S.entry_idx.to_numpy(), S.side.to_numpy(), S.fam.to_numpy()
allp = pd.concat(parts, ignore_index=True)           # all family picks (before one-side dedupe) count as votes
ve, vs, vf = allp.entry_idx.to_numpy(), allp.side.to_numpy(), allp.fam.to_numpy()
order = np.argsort(ve); ve, vs, vf = ve[order], vs[order], vf[order]
for k in range(len(S)):
    lo, hi = np.searchsorted(ve, ei[k] - 30, "left"), np.searchsorted(ve, ei[k], "right")
    keep[k] = np.any((vs[lo:hi] == sd[k]) & (vf[lo:hi] != fm[k]))
CON = S[keep]


def max_open(B):
    ev = np.r_[B.entry_idx.to_numpy(), B.exit_idx.to_numpy() + 0.5]; w = np.r_[np.ones(len(B)), -np.ones(len(B))]
    return int(np.cumsum(w[np.argsort(ev, kind="stable")]).max()) if len(B) else 0


def ev(name, B):
    out = []
    for wn, months in WIN.items():
        g = B[B.m.isin(months)]; days = sorted(R[R.m.isin(months)].d.unique())
        ps_ = []
        for seed in range(20):
            rng = np.random.default_rng(seed); flip = rng.random(len(g)) < .5
            sides = np.where(flip, -g.side.to_numpy(), g.side.to_numpy())
            ps_.append(np.nanmean(r_by.reindex(list(zip(g.i.to_numpy(), sides))).to_numpy()))
        day = g.groupby("d").r.sum().reindex(days, fill_value=0.0); eq = day.cumsum(); mdd = (eq - eq.cummax()).min()
        mon = g.groupby("m").r.sum(); tot = g.r.sum(); n = len(g)
        out.append({"book": name, "window": wn, "picks/day": n / len(days), "R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(n)),
                    "totR": tot, "P-SIDE q95": np.quantile(ps_, .95), "skill": g.r.mean() - np.median(ps_),
                    "max month share": mon.max() / tot if tot > 0 else np.nan, "max open": max_open(g),
                    "worst day R": day.min(), "maxDD R": mdd, "$ total": 15 * tot, "$ maxDD": 15 * mdd,
                    "maxDD % $3k": 100 * 15 * mdd / 3000, "maxDD % $4k": 100 * 15 * mdd / 4000, "worst day % $3k": 100 * 15 * day.min() / 3000})
    return out


T = pd.DataFrame(ev("SEPARATE (reference)", SEP) + ev("TOP-7", TOP) + ev("CONSENSUS", CON))
ref = T[(T.book.str.startswith("SEP")) & (T.window == "MAIN")].iloc[0]
cand = []
for b in ("TOP-7", "CONSENSUS"):
    m = T[(T.book == b) & (T.window == "MAIN")].iloc[0]; r = T[(T.book == b) & (T.window == "ROBUST")].iloc[0]
    ok = m.R >= ref.R and m.t >= 2 and m.skill >= 0.05 and m["max month share"] <= 0.5 and r.R > 0
    cand.append({"variant": b, "2026 candidate": ok})
C = pd.DataFrame(cand)
md = ["# INTRA-F Phase D2 — final selection layer (TOP-7, CONSENSUS) vs SEPARATE\n", "Pre-registration: docs/INTRA_F.md (Phase D2). One run.\n",
      T.round(3).to_markdown(index=False), "\n## Candidates for 2026\n", C.to_markdown(index=False),
      f"\nTOP-7 family mix (MAIN): {TOP[TOP.m.isin(WIN['MAIN'])].fam.value_counts(normalize=True).round(2).to_dict()}"]
(config.REPORTS / "intra_f_d2.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
