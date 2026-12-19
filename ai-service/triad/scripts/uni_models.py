"""UNI-1 stages 2-3 (research_v3/experiments/registered/UNI-1.md): model groups, label choice on DEV, full walk-forward scores.

Overlap step (measured 2016-2021, rule 40 % of the smaller family): COMPRESS -> PREVBAR 0.55, DAYEXT -> PREVBAR 0.51
(also 0.42 IMPULSE, 0.41 PULLBACK). Applied pairwise: a family is absorbed by its most-overlapping partner (not transitively,
which would collapse 5 families into one). Groups: H1BREAK = PREVBAR + DAYEXT + COMPRESS, IMPULSE, PULLBACK, LEVEL.
Every row carries six family flags, so a merged model still knows which family fired.
usage: python scripts/uni_models.py label | full
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
SIXF = ["PULLBACK", "LEVEL", "DAYEXT", "COMPRESS", "IMPULSE", "PREVBAR"]
GROUPS = {"H1BREAK": ["PREVBAR", "DAYEXT", "COMPRESS"], "IMPULSE": ["IMPULSE"], "PULLBACK": ["PULLBACK"], "LEVEL": ["LEVEL"]}
TPLS = ["S05_T1", "S10_T05", "S10_T1", "S10_T2", "S10_N", "S15_T1"]
CONS = [f"{k}_{g}" for g in ["lab", "strat", "levels", "six"] for k in ("same", "opp")]
FEAT = (intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"] + CONS
        + ["m5_a", "m15_a", "m60_a", "hl60_a", "m5bar_rng", "m5bar_body", "session", "dow", "lgroup", "bbefore"]
        + [f"f_{f}" for f in SIXF])
DEV = pd.period_range("2018-01", "2021-12", freq="M")
FULL = pd.period_range("2017-02", "2026-11", freq="M")
SEEDS = (0, 1, 2)


def table():
    R = pd.read_parquet(P / "uni_rows.parquet")
    F = pd.read_parquet(P / "uni_fam.parquet")
    for f in SIXF:
        R[f"f_{f}"] = R.i.isin(F.i[F.family == f]).astype(np.int8)
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
    R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    out = {}
    for g, mem in GROUPS.items():
        G = F[F.family.isin(mem)].sort_values("i").drop_duplicates("i")[["i", "trig", "lgroup", "bbefore"]]
        X = R.merge(G, on="i"); X["with_trigger"] = (X.side == X.trig).astype(np.int8)
        X = X[~X.news_block.to_numpy()].reset_index(drop=True)
        out[g] = X
    return out


def score(X, tpl, months, seeds):
    r = X[f"r_{tpl}"].to_numpy(float); ok = X[f"ok_{tpl}"].to_numpy() & np.isfinite(r)
    xt = X.entry_time.to_numpy()  # exit purge below uses exit index -> time via x column
    xi = X[f"x_{tpl}"].to_numpy()
    ent_i = X.entry_idx.to_numpy()
    ps = []
    for seed in seeds:
        q = np.full(len(X), np.nan)
        for M in months:
            ms = M.start_time.tz_localize("UTC")
            te = (X.m == M).to_numpy() & ok
            tr = ((X.m >= M - 12) & (X.m < M)).to_numpy() & ok
            # purge: drop training rows whose exit bar is at/after the first entry bar of the month
            if te.sum() == 0:
                continue
            first = ent_i[(X.entry_time >= ms).to_numpy()].min() if (X.entry_time >= ms).any() else np.inf
            tr &= xi < first
            if tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, FEAT], np.clip(r[tr], -1.2, 4.0)).predict(X.loc[te, FEAT])
        ps.append(q)
    return np.nanmean(np.vstack(ps), axis=0)


def top_daily(X, p, r, months, per_day):
    """previous-3-month threshold giving per_day picks/trading day; one side per minute; daily R."""
    Z = pd.DataFrame({"i": X.i, "m": X.m, "d": X.d, "p": p, "r": r})[np.isfinite(p) & np.isfinite(r)]
    nd = Z.groupby("m").d.nunique(); keep = []
    for M in months:
        prev = Z.p[Z.m.isin([M - 3, M - 2, M - 1])].to_numpy()
        if len(prev) < 100:
            continue
        n = int(nd.reindex([M - 3, M - 2, M - 1]).fillna(0).sum())
        thr = np.quantile(prev, 1 - min(per_day * n / len(prev), 1.0))
        c = Z[(Z.m == M) & (Z.p >= thr)]
        keep.append(c.sort_values("p", ascending=False).drop_duplicates("i"))
    B = pd.concat(keep)
    return B


def stage_label():
    T = table(); rows = []
    for g, X in T.items():
        for tpl in TPLS:
            t0 = time.time()
            p = score(X, tpl, DEV, (0,))
            B = top_daily(X, p, X[f"r_{tpl}"].to_numpy(float), DEV[3:], 1.5)
            days = pd.Index(sorted(X.d[X.m.isin(DEV[3:])].unique()))
            d = B.groupby("d").r.sum().reindex(days, fill_value=0.0)
            rows.append({"group": g, "template": tpl, "trades": len(B), "R/trade": B.r.mean(), "win%": (B.r > 0).mean() * 100,
                         "totR": d.sum(), "Sharpe": d.mean() / d.std() * np.sqrt(252)})
            print(rows[-1], f"{time.time() - t0:.0f}s", flush=True)
    L = pd.DataFrame(rows); L.to_csv(P / "uni_label_choice.csv", index=False)
    ch = L.loc[L.groupby("group").Sharpe.idxmax()]
    print(L.round(3).to_string()); print("CHOSEN"); print(ch.round(3).to_string())


def stage_full():
    T = table()
    L = pd.read_csv(P / "uni_label_choice.csv"); ch = L.loc[L.groupby("group").Sharpe.idxmax()].set_index("group").template
    out = []
    for g, X in T.items():
        tpl = ch[g]; t0 = time.time()
        p = score(X, tpl, FULL, SEEDS)
        out.append(pd.DataFrame({"group": g, "tpl": tpl, "i": X.i, "side": X.side, "entry_idx": X.entry_idx, "entry_time": X.entry_time,
                                 "m": X.m.astype(str), "d": X.d, "session": X.session, "A": X.A, "p": p,
                                 "r": X[f"r_{tpl}"].to_numpy(float), "x": X[f"x_{tpl}"].to_numpy()}))
        print(g, tpl, "scored", f"{time.time() - t0:.0f}s", flush=True)
    S = pd.concat(out, ignore_index=True); S.to_parquet(P / "uni_scores.parquet")


def stage_alltpl():
    """UNI-1A: every template scored for every group (reuses the UNI-1 scores of the chosen template)."""
    T = table(); S1 = pd.read_parquet(P / "uni_scores.parquet")
    out = []
    for g, X in T.items():
        D = pd.DataFrame({"group": g, "i": X.i, "side": X.side, "entry_idx": X.entry_idx, "entry_time": X.entry_time,
                          "m": X.m.astype(str), "session": X.session, "A": X.A})
        done = S1[S1.group == g]
        for tpl in TPLS:
            t0 = time.time()
            if (done.tpl == tpl).any():
                assert len(done) == len(X) and (done.i.to_numpy() == X.i.to_numpy()).all()
                p = done.p.to_numpy()
            else:
                p = score(X, tpl, FULL, SEEDS)
            D[f"p_{tpl}"] = p; D[f"r_{tpl}"] = X[f"r_{tpl}"].to_numpy(float); D[f"x_{tpl}"] = X[f"x_{tpl}"].to_numpy()
            print(g, tpl, f"{time.time() - t0:.0f}s", flush=True)
        out.append(D)
    pd.concat(out, ignore_index=True).to_parquet(P / "uni_scores_all.parquet")


if __name__ == "__main__":
    {"label": stage_label, "full": stage_full, "alltpl": stage_alltpl}[sys.argv[1]]()
