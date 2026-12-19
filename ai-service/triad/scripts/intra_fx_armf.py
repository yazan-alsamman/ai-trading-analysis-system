"""INTRA-F-X arm F (docs/INTRA_FX.md): INTRA-F-6 F15 with 'consensus' features from the old strategies' moments
(parity ≥ 70% families; count of moments on the same / opposite side in the previous 30 min, per group lab / strat / levels / six).
Scored 2025-01 → 12, design 2025-04 → 12; 2026 not scored. Judged like an extension. Writes reports/intra_fx_armf.md."""
import json
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TRADED = pd.period_range("2025-04", "2025-12", freq="M")
BASEF = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
GROUPS = ["lab", "strat", "levels", "six"]
CONS = [f"{k}_{g}" for g in GROUPS for k in ("same", "opp")]

R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet"); L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
assert (L2.i.to_numpy() == R0.i.to_numpy()).all()
idx = load()["bars"].index
R0["r"] = L2.r_F15.to_numpy(); R0["exit_idx"] = L2.x_F15.to_numpy()
keep = (R0.stop_atr >= 0.6).to_numpy() & ~L2.news_block.to_numpy() & np.isfinite(R0.r.to_numpy()) & (R0.entry_time < "2026-01-01")
R0 = R0[keep].reset_index(drop=True)
R0["exit_time"] = idx[np.clip(R0.exit_idx.to_numpy().astype(np.int64), 0, len(idx) - 1)]
R0["m"] = R0.entry_time.dt.tz_convert(None).dt.to_period("M"); R0["d"] = R0.entry_time.dt.tz_convert("America/New_York").dt.date
# consensus features: moments with time ≤ signal close (entry_time − 0) and > −30 min
step1 = pd.read_csv(config.REPORTS / "intra_fx_overlap_baseline.csv", index_col=0)  # noqa: F841 (families listed in step 1)
S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet")
par = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet", columns=["family"]).family.unique()
tab = open(config.REPORTS / "intra_fx_step1.md", encoding="utf-8").read()
ok_fams = [f for f in par if f"| {f} " in tab and "feed parity < 70%" not in tab.split(f"| {f} ")[1].split("\n")[0]]
S = S[S.family.isin(ok_fams)]
sig_t = (R0.entry_time - pd.Timedelta(minutes=1)).dt.as_unit("ns").astype("int64").to_numpy() + 60_000_000_000  # signal close
for g in GROUPS:
    for sd in (1.0, -1.0):
        tt = np.sort(S[(S.group == g) & (S.dir == sd)].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
        cnt = np.searchsorted(tt, sig_t, "right") - np.searchsorted(tt, sig_t - 30 * 60_000_000_000, "right")
        R0[f"_c{g}{int(sd)}"] = cnt
for g in GROUPS:
    R0[f"same_{g}"] = np.where(R0.side > 0, R0[f"_c{g}1"], R0[f"_c{g}-1"])
    R0[f"opp_{g}"] = np.where(R0.side > 0, R0[f"_c{g}-1"], R0[f"_c{g}1"])
FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet"); FAM = FAM[FAM.family.isin(SIX)]


def score(X, feats):
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(X), np.nan)
        for M in SCORED:
            ms = M.start_time.tz_localize("UTC")
            tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, feats], X.r[tr].clip(-1.2, 4.0)).predict(X.loc[te, feats])
        ps.append(q)
    return np.nanmean(np.vstack(ps), axis=0)


def top7(U, p):
    tdays = R0.groupby("m").d.nunique(); sel = np.zeros(len(U), bool)
    for M in TRADED:
        prevm = [M - 3, M - 2, M - 1]; prev = U.m.isin(prevm).to_numpy() & np.isfinite(p)
        if prev.sum() == 0:
            continue
        nd = int(tdays.reindex(prevm).fillna(0).sum())
        sel |= (U.m == M).to_numpy() & np.isfinite(p) & (p >= np.quantile(p[prev], 1 - min(7 * nd / prev.sum(), 1.0)))
    B = U[sel].assign(score=p[sel])
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def build(feats):
    parts = []
    for f in SIX:
        g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
        X = R0.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        parts.append(X.assign(score=score(X, feats)))
    A = pd.concat(parts, ignore_index=True)
    U = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
    POOLS[len(POOLS)] = U[["i", "side", "entry_idx", "m", "score"]].copy()       # saved for INTRA-F LIVE-EXIT (FLIP)
    return top7(U.drop(columns="score"), U.score.to_numpy())


POOLS = {}
books = {"BASE INTRA-F-6 F15": build(BASEF), "ARM F (+ consensus)": build(BASEF + CONS)}
POOLS[1].to_parquet(P / ("intra_fx_step3_pool.parquet" if "2026-11" in str(SCORED[-1]) else "intra_fx_armf_pool.parquet"))
lab = pd.Series(R0.r.to_numpy(), index=pd.MultiIndex.from_arrays([R0.i, R0.side]))
DATES = sorted(R0[R0.m.isin(TRADED)].d.unique())
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"].reindex(DATES, fill_value=0.0)
I5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet"); I5d = I5.groupby("d").r_tp2.sum().reindex(DATES, fill_value=0.0)


def stats(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return x.mean() / x.std() * np.sqrt(252), x.sum() / abs(mdd), mdd


out = []
for nm, B in books.items():
    g = B[B.m.isin(TRADED)]
    ps = [np.nanmean(lab.reindex(list(zip(g.i, np.where(np.random.default_rng(s).random(len(g)) < .5, -g.side, g.side)))).to_numpy())
          for s in range(20)]
    d = g.groupby("d").r.sum().reindex(DATES, fill_value=0.0)
    sh, rdd, mdd = stats(0.25 * d + 0.5 * I5d + V12)
    out.append({"book": nm, "picks/day": len(g) / len(DATES), "R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))),
                "totR": g.r.sum(), "skill": g.r.mean() - np.median(ps), "book ret/DD": stats(d)[1],
                "portfolio Sharpe": sh, "portfolio ret/DD": rdd, "portfolio maxDD": mdd})
T = pd.DataFrame(out); b, a = T.iloc[0], T.iloc[1]
pd.concat([B.assign(book=nm)[["book", "i", "side", "entry_idx", "entry_time", "d", "m", "r", "score"]] for nm, B in books.items()]
          ).to_parquet(P / ("intra_fx_step3_books.parquet" if "2026-11" in str(SCORED[-1]) else "intra_fx_armf_books.parquet"))
ADOPT = bool(a["portfolio Sharpe"] > b["portfolio Sharpe"] and a["portfolio ret/DD"] > b["portfolio ret/DD"] and a.skill >= 0.05)
md = ["# INTRA-F-X arm F — consensus features from the old strategies (design 2025-04 → 12)\n",
      f"Pre-registration: docs/INTRA_FX.md. One run. {len(ok_fams)} parity-passing families feed {len(CONS)} features. 2026 not scored.\n",
      T.round(3).to_markdown(index=False), f"\n**Arm F {'ADOPTED → one 2026 test' if ADOPT else 'NOT adopted'}**"]
(config.REPORTS / "intra_fx_armf.md").write_text("\n".join(md), encoding="utf-8")
json.dump({"adopt": ADOPT}, open(P / "intra_fx_armf.json", "w"))
print("\n".join(md[1:]))
