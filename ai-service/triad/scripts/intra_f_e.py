"""INTRA-F Phase E (docs/INTRA_F.md): the one-shot 2026 test of SEPARATE, TOP-7 and CONSENSUS. Writes reports/intra_f_e.md
and data/processed/intra_f_e_books.parquet (the 2026 picks, for the MT5 tester export)."""
import numpy as np
import pandas as pd

from tsr import config

src = open("scripts/intra_f_b.py", encoding="utf-8").read().split("rows_out, mons = [], []")[0]
src = (src.replace("intra_f_a2_rows.parquet", "intra_f_e_rows.parquet").replace("intra_f_a2_fam.parquet", "intra_f_e_fam.parquet")
       .replace('SCORED = pd.period_range("2025-01", "2025-12", freq="M")', 'SCORED = pd.period_range("2025-10", "2026-11", freq="M")')
       .replace('TRADED = pd.period_range("2025-04", "2025-12", freq="M")', 'TRADED = pd.period_range("2026-01", "2026-11", freq="M")'))
ns = {}
exec(src, ns)
R, FIVE, r_by = ns["R"], ns["FIVE"], ns["r_by"]
TEST = pd.period_range("2026-01", "2026-11", freq="M")
P = config.DATA / "processed"
allrows, parts = [], []
for f in FIVE:
    X, feats = ns["rows"]([f]); p = ns["score"](X, feats)
    allrows.append(X.assign(score=p, fam=f)); parts.append(ns["select"](X, p, 5).assign(fam=f))
    print(f, "scored", flush=True)
ALL = pd.concat(allrows, ignore_index=True)
POOL = ALL.drop_duplicates(["i", "side"])
SEP = ns["one_side"](pd.concat(parts, ignore_index=True))
U = ALL.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
TOP = ns["one_side"](ns["select"](U.drop(columns="score"), U.score.to_numpy(), 7).assign(fam=U.fam))
S = SEP.sort_values("entry_idx").reset_index(drop=True)
allp = pd.concat(parts, ignore_index=True)
ve, vs, vf = allp.entry_idx.to_numpy(), allp.side.to_numpy(), allp.fam.to_numpy()
o_ = np.argsort(ve); ve, vs, vf = ve[o_], vs[o_], vf[o_]
keep = np.array([np.any((vs[np.searchsorted(ve, e - 30, "left"):np.searchsorted(ve, e, "right")] == sd)
                        & (vf[np.searchsorted(ve, e - 30, "left"):np.searchsorted(ve, e, "right")] != fm))
                 for e, sd, fm in zip(S.entry_idx.to_numpy(), S.side.to_numpy(), S.fam.to_numpy())])
CON = S[keep]
SEPV = SEP[SEP.stop_atr >= 0.5]                       # secondary: stop_atr < 0.5 → no entry
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"]
days = sorted(R[R.m.isin(TEST)].d.unique())


def max_open(B):
    ev = np.r_[B.entry_idx.to_numpy(), B.exit_idx.to_numpy() + 0.5]; w = np.r_[np.ones(len(B)), -np.ones(len(B))]
    return int(np.cumsum(w[np.argsort(ev, kind="stable")]).max()) if len(B) else 0


def ev(name, B):
    g = B[B.m.isin(TEST)]; pl = POOL[POOL.m.isin(TEST)]
    ps_, pp_ = [], []
    for seed in range(20):
        rng = np.random.default_rng(seed); flip = rng.random(len(g)) < .5
        sides = np.where(flip, -g.side.to_numpy(), g.side.to_numpy())
        ps_.append(np.nanmean(r_by.reindex(list(zip(g.i.to_numpy(), sides))).to_numpy()))
        pick = []
        for M, gm in g.groupby("m"):
            pm = np.flatnonzero((pl.m == M).to_numpy()); pick += list(rng.choice(pm, size=min(len(gm), len(pm)), replace=False))
        pp_.append(pl.r.to_numpy()[pick].mean())
    day = g.groupby("d").r.sum().reindex(days, fill_value=0.0); eq = day.cumsum(); mdd = (eq - eq.cummax()).min()
    mon = g.groupby("m").r.agg(["size", "mean", "sum"]); tot = g.r.sum(); n = len(g)
    dv = [d for d in days if d <= pd.Timestamp("2026-11-05").date()]
    res = {"book": name, "picks/day": n / len(days), "R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(n)), "totR": tot,
           "P-SIDE q95": np.quantile(ps_, .95), "P-PICK q95": np.quantile(pp_, .95), "skill": g.r.mean() - np.median(ps_),
           "max month share": mon["sum"].max() / tot if tot > 0 else np.nan, "positive months": f"{int((mon['sum'] > 0).sum())}/{len(mon)}",
           "corr INTRA-5": day.corr(I5.reindex(days, fill_value=0.0)),
           "corr v1.2": day.reindex(dv).corr(V12.reindex(dv, fill_value=0.0)), "max open": max_open(g),
           "worst day R": day.min(), "maxDD R": mdd, "ret/DD": tot / abs(mdd) if mdd < 0 else np.nan,
           "$ total (0.01)": 15 * tot, "$ maxDD": 15 * mdd}
    res["PASS"] = bool(res["R"] > 0 and res["t"] >= 2 and res["R"] > res["P-SIDE q95"] and res["R"] > res["P-PICK q95"]
                       and (res["max month share"] <= 0.5))
    return res, mon["mean"].rename(name)


out, mons = [], []
for name, B in (("SEPARATE", SEP), ("TOP-7", TOP), ("CONSENSUS", CON), ("SEPARATE + stop_atr rule (secondary)", SEPV)):
    r_, m_ = ev(name, B); out.append(r_); mons.append(m_)
T = pd.DataFrame(out)
books = pd.concat([B[B.m.isin(TEST)].assign(book=nm)[["book", "i", "side", "entry_idx", "exit_idx", "entry_time", "r", "fam"]]
                   for nm, B in (("SEPARATE", SEP), ("TOP-7", TOP), ("CONSENSUS", CON))])
books.to_parquet(P / "intra_f_e_books.parquet")
md = ["# INTRA-F Phase E — the one-shot 2026 test (2026-01 → 2026-11, $15 stop, no target, no cap)\n",
      "Pre-registration: docs/INTRA_F.md (Phase E). One run.\n", T.round(3).to_markdown(index=False),
      "\n## Mean R by month\n", pd.concat(mons, axis=1).round(3).to_markdown(),
      "\n# Verdict\n" + "\n".join(f"- {r['book']}: **{'PASS' if r['PASS'] else 'FAIL'}**" for r in out[:3])]
(config.REPORTS / "intra_f_e.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
