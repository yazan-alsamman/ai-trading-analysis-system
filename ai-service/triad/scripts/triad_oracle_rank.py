"""ORACLE-RANK (user idea 2026-12-02): a model that learns from the hindsight oracle WHO WAS BEST INSIDE EACH DAY.
Research only; the live stack is not touched.

Same features, same walk-forward windows (TREND: monthly, trailing 12 months, 3 seeds; SWARM arm F: per family, monthly,
trailing 12 months with exit before the month, 3 seeds, best family per minute/side) and the same live selection rule
(threshold from the previous 3 months' scores for PER_DAY picks/day, one side per minute). Only the LABEL changes:
  ORC-TOP  classifier: was this candidate in its day's best 10% by realised R?
  ORC-PCT  regression: the candidate's within-day percentile of realised R (0 = worst, 1 = best)
  BLEND    mean of the month-ranks of the live score and ORC-TOP
Realised R = what is traded: TREND TP2 R (intra5_dev_tp2_r), SWARM F15 R.
REGISTERED RULE (written before running): a variant replaces the live model only if BOTH R/trade AND daily Sharpe beat
LIVE in BOTH windows: TREND 2017-04..2023 and 2024..end; SWARM 2025-04..12 and 2026-01..11-05.
(Prior art: TREND lambdarank grouped by day with absolute-R relevance FAILED, reports/intra5_memory_rank.md.)
usage: python scripts/triad_oracle_rank.py TREND|SWARM   -> reports/triad_oracle_rank_<brain>.md
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor

sys.path.insert(0, "scripts")
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
SEEDS = (0, 1, 2)
VARS = ("ORC-TOP", "ORC-PCT")


def day_pct(r, d):
    return pd.Series(r).groupby(np.asarray(d)).rank(pct=True).to_numpy()


def fit_predict(kind, Xtr, ytr_r, ytr_pr, Xte, seed):
    if kind == "LIVE":
        return LGBMRegressor(**PARAMS, random_state=seed).fit(Xtr, np.clip(ytr_r, -1.2, 4.0)).predict(Xte)
    if kind == "ORC-TOP":
        return LGBMClassifier(**PARAMS, random_state=seed).fit(Xtr, (ytr_pr > 0.9).astype(int)).predict_proba(Xte)[:, 1]
    return LGBMRegressor(**PARAMS, random_state=seed).fit(Xtr, ytr_pr).predict(Xte)


# ------------------------------------------------------------------ TREND
def trend():
    R = pd.read_parquet(P / "intra5_rows.parquet")
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
    R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    R["r2"] = np.load(P / "intra5_dev_tp2_r.npy")
    R["pr"] = day_pct(R.r2.to_numpy(), R.d)
    live = np.load(P / "intra5_scores_regens.npy")
    X = R[intra5.FEAT]
    months = pd.period_range("2017-01", "2026-11", freq="M")
    sc = {"LIVE": live}
    for v in VARS:
        f = P / f"oracle_rank_trend_{v}.npy"
        if f.exists():
            sc[v] = np.load(f); continue
        ps = []
        for seed in SEEDS:
            p = np.full(len(R), np.nan); t0 = time.time()
            for M in months:
                tr = ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = (R.m == M).to_numpy()
                if te.sum() == 0 or tr.sum() < 2000:
                    continue
                p[te] = fit_predict(v, X[tr], R.r.to_numpy()[tr], R.pr.to_numpy()[tr], X[te], seed)
            ps.append(p); print(f"TREND {v} seed {seed} {time.time() - t0:.0f}s", flush=True)
        sc[v] = np.nanmean(np.vstack(ps), axis=0); np.save(f, sc[v])
    U = R[["entry_idx", "entry_time", "m", "d", "pr"]].assign(r=R.r2)
    return U, sc, intra5.PER_DAY, {"2017-23": ("2017-04", "2023-12"), "2024->end": ("2024-01", "2026-11")}, pd.Period("2017-04", "M")


# ------------------------------------------------------------------ SWARM (arm F, as scripts/intra_fx_armf.py + step3)
def swarm():
    from factory_common import load
    SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
    SCORED = pd.period_range("2025-01", "2026-11", freq="M")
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
    R0["pr"] = day_pct(R0.r.to_numpy(), R0.d)                   # oracle rank over the (minute, side) universe of the day
    S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet")
    tab = open(config.REPORTS / "intra_fx_step1.md", encoding="utf-8").read()
    ok = [f for f in S.family.unique() if f"| {f} " in tab and "feed parity < 70%" not in tab.split(f"| {f} ")[1].split("\n")[0]]
    S = S[S.family.isin(ok)]
    sig_t = (R0.entry_time - pd.Timedelta(minutes=1)).dt.as_unit("ns").astype("int64").to_numpy() + 60_000_000_000
    for g in GROUPS:
        for sd in (1.0, -1.0):
            tt = np.sort(S[(S.group == g) & (S.dir == sd)].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
            R0[f"_c{g}{int(sd)}"] = np.searchsorted(tt, sig_t, "right") - np.searchsorted(tt, sig_t - 30 * 60_000_000_000, "right")
    for g in GROUPS:
        R0[f"same_{g}"] = np.where(R0.side > 0, R0[f"_c{g}1"], R0[f"_c{g}-1"])
        R0[f"opp_{g}"] = np.where(R0.side > 0, R0[f"_c{g}-1"], R0[f"_c{g}1"])
    FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet"); FAM = FAM[FAM.family.isin(SIX)]
    pools = {}
    for v in ("LIVE",) + VARS:
        f = P / f"oracle_rank_swarm_{v}.parquet"
        if f.exists():
            pools[v] = pd.read_parquet(f); continue
        parts = []
        for fam in SIX:
            g = FAM[FAM.family == fam].drop_duplicates("i", keep="first")
            X = R0.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
            ps = []
            for seed in SEEDS:
                q = np.full(len(X), np.nan)
                for M in SCORED:
                    ms = M.start_time.tz_localize("UTC")
                    tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
                    if te.sum() == 0 or tr.sum() < 2000:
                        continue
                    q[te] = fit_predict(v, X.loc[tr, FEATS], X.r.to_numpy()[tr], X.pr.to_numpy()[tr], X.loc[te, FEATS], seed)
                ps.append(q)
            parts.append(X[["i", "side", "entry_idx", "entry_time", "m", "d", "r", "pr"]].assign(score=np.nanmean(np.vstack(ps), axis=0)))
            print(f"SWARM {v} {fam} done", flush=True)
        A = pd.concat(parts, ignore_index=True)
        pools[v] = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).sort_values(["i", "side"]).reset_index(drop=True)
        pools[v].to_parquet(f)
    U = pools["LIVE"].drop(columns="score")
    sc = {}
    for v, pl in pools.items():
        sc[v] = U[["i", "side"]].merge(pl[["i", "side", "score"]], on=["i", "side"], how="left").score.to_numpy()
    st = pd.read_parquet(P / "intra_fx_step3_pool.parquet")
    chk = U[["i", "side"]].assign(a=sc["LIVE"]).merge(st, on=["i", "side"])
    print("parity LIVE vs stored arm F pool: corr", np.corrcoef(chk.a, chk.score)[0, 1], "rows", len(chk), flush=True)
    return U, sc, 7, {"2025-04..12": ("2025-04", "2025-12"), "2026": ("2026-01", "2026-11")}, pd.Period("2025-04", "M")


# ------------------------------------------------------------------ selection + metrics
def book(U, p, per_day, start):
    months = pd.period_range(U.m.min(), U.m.max(), freq="M"); tdays = U.groupby("m").d.nunique()
    thr = np.full(len(U), np.inf)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = U.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        if prev.sum():
            nd = int(tdays.reindex(months[k - 3:k]).fillna(0).sum())
            thr[(U.m == M).to_numpy()] = np.quantile(p[prev], 1 - min(per_day * nd / prev.sum(), 1.0))
    sel = np.isfinite(p) & (p >= thr) & (U.m >= start).to_numpy()
    B = U[sel].assign(score=p[sel])
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def metrics(U, B, lo, hi):
    lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
    days = pd.Index(sorted(U[(U.m >= lo) & (U.m <= hi)].d.unique()))
    g = B[(B.m >= lo) & (B.m <= hi)]
    day = g.r.groupby(g.d).sum().reindex(days, fill_value=0.0); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"picks/day": len(g) / len(days), "R/trade": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))),
            "totR": g.r.sum(), "Sharpe": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd),
            "pick pctl in day": 100 * g.pr.mean(), "in day top25": (g.pr > 0.75).mean(), "in day bot25": (g.pr <= 0.25).mean()}


def main():
    brain = sys.argv[1]
    U, sc, per_day, wins, start = {"TREND": trend, "SWARM": swarm}[brain]()
    mrank = lambda p: pd.Series(p).groupby(U.m.to_numpy()).rank(pct=True).to_numpy()  # noqa: E731
    sc["BLEND"] = (mrank(sc["LIVE"]) + mrank(sc["ORC-TOP"])) / 2
    books = {v: book(U, p, per_day, start) for v, p in sc.items()}
    rows = []
    for v, B in books.items():
        for w, (lo, hi) in wins.items():
            rows.append({"model": v, "window": w, **metrics(U, B, lo, hi)})
    T = pd.DataFrame(rows)
    yr = pd.DataFrame({v: B.groupby(pd.DatetimeIndex(B.d).year).r.mean() for v, B in books.items()})
    live = T[T.model == "LIVE"].set_index("window")
    verdict = []
    for v in [k for k in books if k != "LIVE"]:
        x = T[T.model == v].set_index("window")
        ok = all(x.loc[w, "R/trade"] > live.loc[w, "R/trade"] and x.loc[w, "Sharpe"] > live.loc[w, "Sharpe"] for w in wins)
        share = len(set(books[v].entry_idx) & set(books["LIVE"].entry_idx)) / len(books["LIVE"])
        verdict.append(f"- {v}: {'PASS' if ok else 'FAIL'} (picks shared with LIVE {share:.0%})")
    md = [__doc__, f"## {brain}", T.round(3).to_markdown(index=False), "### R/trade by year", yr.round(3).to_markdown(),
          "### Verdict (registered rule)", "\n".join(verdict)]
    (config.REPORTS / f"triad_oracle_rank_{brain.lower()}.md").write_text("\n\n".join(md), encoding="utf-8")
    pd.set_option("display.width", 250)
    print(T.round(3).to_string(index=False)); print(yr.round(3).to_string()); print("\n".join(verdict))


if __name__ == "__main__":
    main()
