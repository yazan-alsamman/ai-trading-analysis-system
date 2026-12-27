"""E2 training: out-of-sample predictions for every job x fold (plan: E2_PLAN.md sections 2, 5, 7).

Run: python -m gold_ai.experiments.e2_train   (resumable: finished job/fold files are skipped)
Output: gold_ai/datasets/e2_preds/<job>__<fold>.parquet with columns g, side, pred
"""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd

from ..registry import git_commit, log_run, verify
from .e2_data import ARMS, FOLDS, PLAN, PREDS, load_rows, split

# job -> (model, arm, seed, variant)
JOBS = {
    "lgbm_A1_s0": ("lgbm", "A1", 0, "normal"),
    "lgbm_A2_s0": ("lgbm", "A2", 0, "normal"),
    "lgbm_A3_s0": ("lgbm", "A3", 0, "normal"),
    "lgbm_A4_s0": ("lgbm", "A4", 0, "normal"),
    "lgbm_A4_s1": ("lgbm", "A4", 1, "normal"),
    "lgbm_A4_s2": ("lgbm", "A4", 2, "normal"),
    "xgb_A4_s0": ("xgb", "A4", 0, "normal"),
    "cat_A4_s0": ("cat", "A4", 0, "normal"),
    "rf_A4_s0": ("rf", "A4", 0, "normal"),
    "ridge_A4": ("ridge", "A4", 0, "normal"),
    "control_A4": ("lgbm", "A4", 0, "control"),
    "shuffled_A4": ("lgbm", "A4", 0, "shuffled"),
    "clf_A4": ("lgbm_clf", "A4", 0, "clf"),
}


def make_model(kind: str, seed: int):
    if kind in ("lgbm", "lgbm_clf"):
        import lightgbm as lgb
        p = dict(n_estimators=400, learning_rate=0.03, num_leaves=31, min_child_samples=2000,
                 subsample=0.5, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0,
                 random_state=seed, verbose=-1, n_jobs=16)
        return lgb.LGBMClassifier(**p) if kind == "lgbm_clf" else lgb.LGBMRegressor(**p)
    if kind == "xgb":
        import xgboost as xgb
        return xgb.XGBRegressor(n_estimators=400, learning_rate=0.03, max_depth=6, min_child_weight=2000,
                                subsample=0.5, colsample_bytree=0.7, reg_lambda=10.0, tree_method="hist",
                                device="cuda", random_state=seed)
    if kind == "cat":
        from catboost import CatBoostRegressor
        return CatBoostRegressor(iterations=400, learning_rate=0.03, depth=6, l2_leaf_reg=10.0,
                                 random_seed=seed, task_type="GPU", verbose=0)
    if kind == "rf":
        from sklearn.ensemble import RandomForestRegressor
        return RandomForestRegressor(n_estimators=200, max_depth=10, min_samples_leaf=2000, max_features=0.3,
                                     max_samples=0.2, n_jobs=16, random_state=seed)
    raise ValueError(kind)


class RidgeModel:
    """Clip at train 1/99 pct, fill with train median, standardise with train stats, then Ridge(1.0)."""

    def fit(self, X: np.ndarray, y: np.ndarray):
        from sklearn.linear_model import Ridge
        self.lo, self.hi = np.nanpercentile(X, 1, axis=0), np.nanpercentile(X, 99, axis=0)
        Z = np.clip(X, self.lo, self.hi)
        self.med = np.nanmedian(Z, axis=0)
        Z = np.where(np.isnan(Z), self.med, Z)
        self.mu, self.sd = Z.mean(axis=0), Z.std(axis=0) + 1e-12
        self.m = Ridge(alpha=1.0).fit((Z - self.mu) / self.sd, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        Z = np.clip(X, self.lo, self.hi)
        Z = np.where(np.isnan(Z), self.med, Z)
        return self.m.predict((Z - self.mu) / self.sd)


def _fill_for_rf(X: np.ndarray, med: np.ndarray) -> np.ndarray:
    return np.where(np.isnan(X), med, X)


def run_job(job: str, df: pd.DataFrame, Fbuy: pd.DataFrame) -> None:
    kind, arm, seed, variant = JOBS[job]
    cols = ARMS[arm]
    for fold, _, _ in FOLDS:
        out = PREDS / f"{job}__{fold}.parquet"
        if out.exists():
            continue
        t0 = time.time()
        tr, te = split(df, fold)
        train, test = df[tr], df[te]
        if variant == "control":
            rng = np.random.default_rng(seed)
            gtr = train["g"].unique()
            pick = pd.Series(rng.choice([1, -1], len(gtr)), index=gtr)
            train = train[train["side"].to_numpy() == pick.reindex(train["g"]).to_numpy()]
            X = Fbuy.loc[train["g"], cols].to_numpy(np.float32)
            Xte = Fbuy.loc[test["g"], cols].to_numpy(np.float32)
        else:
            X, Xte = train[cols].to_numpy(np.float32), test[cols].to_numpy(np.float32)
        if variant == "clf":
            y = train["tp_gross"].to_numpy()
        elif variant == "shuffled":
            rng = np.random.default_rng(seed)
            y = train.groupby("month")["r_gross"].transform(lambda s: rng.permutation(s.to_numpy())).to_numpy()
        else:
            y = train["r_gross"].to_numpy(np.float64)
        if kind == "ridge":
            model = RidgeModel().fit(X, y)
        else:
            model = make_model(kind, seed)
            if kind == "rf":
                med = np.nanmedian(X, axis=0)
                X, Xte = _fill_for_rf(X, med), _fill_for_rf(Xte, med)
            model.fit(X, y)
        pred = model.predict_proba(Xte)[:, 1] if variant == "clf" else model.predict(Xte)
        PREDS.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"g": test["g"].to_numpy(), "side": test["side"].to_numpy(),
                      "pred": pred.astype(np.float32)}).to_parquet(out, index=False)
        if kind == "lgbm" and variant == "normal" and arm == "A4" and seed == 0:
            imp = pd.Series(model.booster_.feature_importance("gain"), index=cols)
            imp.to_frame("gain").to_parquet(PREDS / f"importance__{fold}.parquet")
        msg = f"{job} {fold}: train {len(y):,} test {len(Xte):,} ({time.time() - t0:.0f}s)"
        print(msg, flush=True)


def main(jobs: list[str]) -> None:
    plan_sha = verify(PLAN)
    log_run("E2_train", "started", plan=plan_sha[:12], commit=git_commit(), jobs=jobs)
    df, Fbuy = load_rows()
    for job in jobs:
        run_job(job, df, Fbuy)
    log_run("E2_train", "ok", plan=plan_sha[:12], jobs=jobs)


if __name__ == "__main__":
    main(sys.argv[1:] or list(JOBS))
