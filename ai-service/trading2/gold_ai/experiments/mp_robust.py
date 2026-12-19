"""How solid is the pools model v1? (plan gold_ai/plans/MODEL_POOLS_ROBUST_PLAN.md)
Seed sets, leave-one-pool-out, leave-one-family-out. Candidates are rebuilt from the family membership table so the
'first family', n_agree, crowding and recent-performance features never see the removed family. Exits/labels are the
v1 simulated outcomes (they depend only on minute and side). Predictions for 2024-01..2026-11 only."""
from __future__ import annotations

import os

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .cand_lab import load
from .cand_pool import LAB, X6, load_dip, load_named, load_pool
from .mp_data import CLIP, OUT
from .mp_eval import take
from .mp_features import CAT, crowding, market_context, market_features, recent_perf
from .mp_train import PARAMS

NOTARGET = os.environ.get("MP_EXIT") == "notarget"
PLAN = PKG / "plans" / ("MODEL_POOLS_NOTARGET_ROBUST_PLAN.md" if NOTARGET else "MODEL_POOLS_ROBUST_PLAN.md")
EVAL = pd.period_range("2024-01", "2026-11", freq="M")
SEED_SETS = [(1, 2, 3), (11, 12, 13), (21, 22, 23), (31, 32, 33), (41, 42, 43)]
RES = REPORTS / ("model_pools_robust_notarget.csv" if NOTARGET else "model_pools_robust.csv")


def membership() -> pd.DataFrame:
    parts = [load_pool().assign(pool="POOL16"), load_dip().assign(pool="DIP8"), load_named(X6).assign(pool="X6")]
    r50 = pd.read_parquet(LAB / "r50_retouch_S2T2.parquet", columns=["m", "side"]).drop_duplicates()
    cmp_ = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side"]).drop_duplicates()
    parts += [r50.assign(family="r50_retouch", pool="STRONG"), cmp_.assign(family="composite_macd", pool="STRONG")]
    mem = pd.concat(parts, ignore_index=True)[["m", "side", "family", "pool"]]
    mem["order"] = np.arange(len(mem))
    return mem


def subset(mem: pd.DataFrame, outcomes: pd.DataFrame, drop_fam=None, drop_pool=None) -> pd.DataFrame:
    x = mem
    if drop_fam:
        x = x[x["family"] != drop_fam]
    if drop_pool:
        x = x[x["pool"] != drop_pool]
    x = x.sort_values("order")
    n = x.groupby(["m", "side"])["family"].transform("size")
    c = x.assign(n_agree=n).drop_duplicates(["m", "side"])[["m", "side", "family", "pool", "n_agree"]]
    c = outcomes.merge(c, on=["m", "side"], how="inner").reset_index(drop=True)      # keeps v1 row order
    return c


def features(b, ctx, cand):
    m, sd = cand["m"].to_numpy(), cand["side"].to_numpy()
    X = market_features(ctx, m, sd)
    X["risk_atr"] = cand["risk"].to_numpy() / b["atr"].to_numpy()[m]
    X["cost_risk"] = cand["cost"].to_numpy() / cand["risk"].to_numpy()
    X["tgt_risk"] = cand["tdist"].to_numpy() / cand["risk"].to_numpy()
    X["n_agree"] = cand["n_agree"].to_numpy()
    X = pd.concat([X, crowding(b.index.as_unit("ns").asi8, cand)], axis=1)
    X["fam_recent20"] = recent_perf(cand, "family", 20)
    X["pool_recent50"] = recent_perf(cand, "pool", 50)
    for k in CAT:
        X[k] = pd.Categorical(cand[k])
    return X


def run_one(cand, X, seeds) -> dict:
    month = pd.to_datetime(cand["tday"]).dt.to_period("M")
    y = cand["label"].to_numpy()
    pred = np.full(len(cand), np.nan)
    thr = np.full(len(cand), np.inf)
    for M in EVAL:
        tr = ((month >= M - 12) & (month < M)).to_numpy()
        te = (month == M).to_numpy()
        if tr.sum() < 2000 or not te.any():
            continue
        p_te, p_tr = np.zeros(te.sum()), np.zeros(tr.sum())
        for sd in seeds:
            mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(X[tr], y[tr])
            p_te += mdl.predict(X[te]) / len(seeds)
            p_tr += mdl.predict(X[tr]) / len(seeds)
        pred[te], thr[te] = p_te, np.quantile(p_tr, 0.8)
    ev = (month >= EVAL[0]).to_numpy()
    c = cand[ev].reset_index(drop=True)
    p, t = pred[ev], thr[ev]
    sel = take(c, np.nan_to_num(p, nan=-np.inf), t)
    q = c[sel]
    days = pd.DatetimeIndex(sorted(pd.to_datetime(c["tday"]).unique()))
    d = q.groupby(pd.to_datetime(q["tday"]))["r"].sum().reindex(days, fill_value=0.0)
    mon = month[ev].to_numpy()
    rate = pd.Series((p >= t) & np.isfinite(p)).groupby(mon).mean()
    rr = np.nan_to_num(pd.Series(mon).map(rate).to_numpy().astype(float), nan=0.0)
    rnd = [c[take(c, np.random.default_rng(100 + k).random(len(c)), 1 - rr)]["r"].mean() for k in range(10)]
    yr = q.groupby(pd.to_datetime(q["tday"]).dt.year)["r"].mean()
    return {"n": len(q), "R_model": q["r"].mean(), "R_random": float(np.mean(rnd)), "lift": q["r"].mean() - np.mean(rnd),
            "dSharpe": d.mean() / d.std() * np.sqrt(252), "R_2024": yr.get(2024), "R_2025": yr.get(2025),
            "R_2026": yr.get(2026)}


def main() -> None:
    sha = verify(PLAN)
    log_run("MODEL_POOLS_ROBUST", "started", plan=sha[:12])
    b = load()
    ctx = market_context(b)
    v1 = pd.read_parquet(OUT / "cands.parquet")
    outcomes = v1[["m", "side", "j", "xi", "tday", "risk", "tdist", "cost", "r", "why", "mfe", "label"]].copy()
    if NOTARGET:                      # no-target outcomes from mp_notarget (same row order as v1)
        nt = pd.read_parquet(OUT / "preds_notarget.parquet")
        outcomes["r"], outcomes["xi"] = nt["r"].to_numpy(), nt["xi"].to_numpy()
        outcomes["label"] = outcomes["r"].clip(*CLIP)
    mem = membership()
    mem = mem[mem.set_index(["m", "side"]).index.isin(outcomes.set_index(["m", "side"]).index)]
    done = set(pd.read_csv(RES)["run"]) if RES.exists() else set()
    jobs = [(f"seeds{s[0]}", None, None, s) for s in SEED_SETS]
    jobs += [(f"drop_pool:{p}", None, p, SEED_SETS[0]) for p in ("POOL16", "DIP8", "X6", "STRONG")]
    jobs += [(f"drop_fam:{f}", f, None, SEED_SETS[0]) for f in sorted(mem["family"].unique())]
    for name, df, dp, seeds in jobs:
        if name in done:
            continue
        cand = subset(mem, outcomes, df, dp)
        X = features(b, ctx, cand)
        row = {"run": name, **run_one(cand, X, seeds)}
        pd.DataFrame([row]).to_csv(RES, mode="a", header=not RES.exists(), index=False)
        print(name, {k: round(v, 4) if isinstance(v, float) else v for k, v in row.items() if k != "run"}, flush=True)
    log_run("MODEL_POOLS_ROBUST", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
