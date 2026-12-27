"""SWARM WIN/LOSS LABEL (user 2026-12-08): train SWARM on "trade won or not" instead of net R. Research only; live stack untouched.

Same pipeline as scripts/intra_fx_armf.py / intra_fx_step3.py (arm F = INTRA-F-6 F15 + consensus features, six families,
3 seeds, monthly walk-forward on the previous 12 months with exit purge, score = best family score, TOP-7/day threshold from the
previous 3 months' scores, one side per entry minute). Only the model/label changes:
  REG  = LGBMRegressor on net R clipped [-1.2, 4]   (the live arm F, rebuilt here for parity)
  CLF  = LGBMClassifier on (net R > 0), score = P(win)
Outcome for both = F15 net R. Scored 2025-01 -> 2026-11, traded 2025-04 -> 2026-11-05.

Registered rule (written before running): CLF replaces REG only if CLF beats REG on R/trade AND Sharpe AND ret/DD in BOTH
2025 (04-12) and 2026. 2026 has been seen before (arm F chosen with it), so a PASS would still be probation only.
Writes reports/intraf_winloss_label.md and data/processed/intraf_winloss_books.parquet.
"""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2025-04", "2026-11", freq="M")
BASEF = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
GROUPS = ["lab", "strat", "levels", "six"]
CONS = [f"{k}_{g}" for g in GROUPS for k in ("same", "opp")]
FEATS = BASEF + CONS

R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet"); L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
assert (L2.i.to_numpy() == R0.i.to_numpy()).all()
idx = load()["bars"].index
R0["r"] = L2.r_F15.to_numpy(); R0["exit_idx"] = L2.x_F15.to_numpy()
keep = (R0.stop_atr >= 0.6).to_numpy() & ~L2.news_block.to_numpy() & np.isfinite(R0.r.to_numpy()) & (R0.entry_time < "2026-11-06")
R0 = R0[keep].reset_index(drop=True)
R0["exit_time"] = idx[np.clip(R0.exit_idx.to_numpy().astype(np.int64), 0, len(idx) - 1)]
R0["m"] = R0.entry_time.dt.tz_convert(None).dt.to_period("M"); R0["d"] = R0.entry_time.dt.tz_convert("America/New_York").dt.date
S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet")
par = S.family.unique()
tab = open(config.REPORTS / "intra_fx_step1.md", encoding="utf-8").read()
ok_fams = [f for f in par if f"| {f} " in tab and "feed parity < 70%" not in tab.split(f"| {f} ")[1].split("\n")[0]]
S = S[S.family.isin(ok_fams)]
sig_t = (R0.entry_time - pd.Timedelta(minutes=1)).dt.as_unit("ns").astype("int64").to_numpy() + 60_000_000_000
for g in GROUPS:
    for sd in (1.0, -1.0):
        tt = np.sort(S[(S.group == g) & (S.dir == sd)].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
        R0[f"_c{g}{int(sd)}"] = np.searchsorted(tt, sig_t, "right") - np.searchsorted(tt, sig_t - 30 * 60_000_000_000, "right")
for g in GROUPS:
    R0[f"same_{g}"] = np.where(R0.side > 0, R0[f"_c{g}1"], R0[f"_c{g}-1"])
    R0[f"opp_{g}"] = np.where(R0.side > 0, R0[f"_c{g}-1"], R0[f"_c{g}1"])
FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet"); FAM = FAM[FAM.family.isin(SIX)]


def score(X, kind):
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(X), np.nan)
        for M in SCORED:
            ms = M.start_time.tz_localize("UTC")
            tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            if kind == "REG":
                q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, FEATS], X.r[tr].clip(-1.2, 4.0)).predict(X.loc[te, FEATS])
            else:
                q[te] = LGBMClassifier(**PARAMS, random_state=seed).fit(X.loc[tr, FEATS], (X.r[tr] > 0).astype(int)).predict_proba(X.loc[te, FEATS])[:, 1]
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


def build(kind):
    parts = []
    for f in SIX:
        g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
        X = R0.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        parts.append(X.assign(score=score(X, kind)))
        print(kind, f, "done", flush=True)
    A = pd.concat(parts, ignore_index=True)
    U = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
    return top7(U.drop(columns="score"), U.score.to_numpy())


books = {k: build(k) for k in ("REG", "CLF")}
pd.concat([B.assign(book=k)[["book", "i", "side", "entry_idx", "entry_time", "d", "m", "r", "score"]] for k, B in books.items()]
          ).to_parquet(P / "intraf_winloss_books.parquet")
ref = pd.read_parquet(P / "intra_fx_step3_books.parquet"); ref = ref[ref.book.str.startswith("ARM F")]
mine26 = books["REG"][books["REG"].entry_time >= "2026-01-01"]
common = len(set(zip(mine26.i, mine26.side)) & set(zip(ref.i, ref.side)))
DAYS = sorted(R0[R0.m.isin(TRADED)].d.unique())
WIN = {"2025 (04-12)": ("2025-04-01", "2025-12-31"), "2026": ("2026-01-01", "2026-12-31")}


def metrics(B, lo, hi):
    lo_, hi_ = pd.Timestamp(lo).date(), pd.Timestamp(hi).date()
    days = [d for d in DAYS if lo_ <= d <= hi_]
    g = B[(B.d >= lo_) & (B.d <= hi_)]
    day = g.r.groupby(g.d).sum().reindex(days, fill_value=0.0)
    eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    side = {f"R/trade {n}": g.r[g.side == s].mean() for s, n in ((1, "BUY"), (-1, "SELL"))}
    return {"trades": len(g), "win%": (g.r > 0).mean() * 100, "median R": g.r.median(), "R/trade": g.r.mean(),
            "totR": day.sum(), "day t": day.mean() / day.std() * np.sqrt(len(day)), "Sharpe": day.mean() / day.std() * np.sqrt(252),
            "maxDD": dd, "ret/DD": day.sum() / abs(dd), "worst day": day.min(), **side}


T = pd.DataFrame([{"model": k, "window": w, **metrics(B, *rng)} for k, B in books.items() for w, rng in WIN.items()])
ok = all(T[(T.model == "CLF") & (T.window == w)][c].iloc[0] > T[(T.model == "REG") & (T.window == w)][c].iloc[0]
         for w in WIN for c in ("R/trade", "Sharpe", "ret/DD"))
ov = {w: len(set(zip(*[books[k][(books[k].d >= pd.Timestamp(a).date()) & (books[k].d <= pd.Timestamp(b).date())][c]
                        for c in ("i", "side")])) & set(zip(*[books["REG" if k == "CLF" else "CLF"][
                            (books["REG" if k == "CLF" else "CLF"].d >= pd.Timestamp(a).date()) &
                            (books["REG" if k == "CLF" else "CLF"].d <= pd.Timestamp(b).date())][c] for c in ("i", "side")])))
      for w, (a, b) in WIN.items() for k in ("CLF",)}
out = [__doc__.replace("\n", "  \n"), "",
       f"Parity: rebuilt REG 2026 {len(mine26)} trades vs stored ARM F book {len(ref)} (common {common}).", "",
       T.round(3).to_markdown(index=False), "",
       "Common trades CLF ∩ REG: " + ", ".join(f"{w} {n}" for w, n in ov.items()), "",
       f"## Verdict\n\n- CLF (win/loss label): **{'PASS (probation)' if ok else 'FAIL'}**", ""]
(config.ROOT / "reports" / "intraf_winloss_label.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out[2:]))
