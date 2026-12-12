"""Model on the pools, step 3: monthly walk-forward LightGBM (plan MODEL_POOLS_PLAN.md section 5).
Each month: train on the previous W months (W = 12 main; 6 and 24 for information), 3 seeds averaged, fixed settings.
Threshold for the main rule = 80th / 90th percentile of the model's predictions on its own training window.
-> datasets/model_pools/preds.parquet"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..registry import git_commit, log_run, verify
from ..settings import PKG
from .mp_data import OUT, PLAN_FILE

PLAN = PKG / "plans" / PLAN_FILE
PARAMS = dict(objective="regression", n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=200,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1)
SEEDS = (1, 2, 3)
WINDOWS = (12, 6, 24)


def main() -> None:
    sha = verify(PLAN)
    log_run("MODEL_POOLS_TRAIN", "started", plan=sha[:12], commit=git_commit())
    cand = pd.read_parquet(OUT / "cands.parquet")
    X = pd.read_parquet(OUT / "features.parquet")
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    month = pd.to_datetime(cand["tday"]).dt.to_period("M")
    y = cand["label"].to_numpy()
    out = pd.DataFrame(index=cand.index)
    months = pd.period_range("2017-07", month.max(), freq="M")
    for W in WINDOWS:
        pred = np.full(len(cand), np.nan)
        thr80 = np.full(len(cand), np.nan)
        thr90 = np.full(len(cand), np.nan)
        for M in months:
            tr = ((month >= M - W) & (month < M)).to_numpy()
            te = (month == M).to_numpy()
            if tr.sum() < 2000 or not te.any():
                continue
            p_te = np.zeros(te.sum())
            p_tr = np.zeros(tr.sum())
            for sd in SEEDS:
                mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(X[tr], y[tr])
                p_te += mdl.predict(X[te]) / len(SEEDS)
                p_tr += mdl.predict(X[tr]) / len(SEEDS)
            pred[te] = p_te
            thr80[te] = np.quantile(p_tr, 0.8)
            thr90[te] = np.quantile(p_tr, 0.9)
        out[f"pred_W{W}"], out[f"thr80_W{W}"], out[f"thr90_W{W}"] = pred, thr80, thr90
        print("window", W, "done", flush=True)
    out.to_parquet(OUT / "preds.parquet")
    log_run("MODEL_POOLS_TRAIN", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
