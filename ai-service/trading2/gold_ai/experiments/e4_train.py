"""E4 training (plan: gold_ai/plans/E4_PLAN.md sections 3-4).

Per fold:
  inner: fit on the fold's train minus its last 12 months (1-day embargo), predict that last 12 months
         -> mean (seeds 0-2), q25, q75, control   (used for calibration and the IQR threshold)
  test : fit on the full train, predict the test fold
         -> q25, q50, q75, cls3, rtime            (mean and control are reused from E2)
Run: python -m gold_ai.experiments.e4_train   (resumable)
Output: gold_ai/datasets/e4_preds/<model>__<fold>__<inner|test>.parquet
"""
from __future__ import annotations

import json
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..registry import git_commit, log_run, verify
from ..settings import PKG
from .e2_data import ARMS, FOLDS, PREDS as E2_PREDS, load_rows, split

PLAN = PKG / "plans" / "E4_PLAN.md"
OUT = PKG / "datasets" / "e4_preds"
COLS = ARMS["A4"]
BASE = dict(n_estimators=400, learning_rate=0.03, num_leaves=31, min_child_samples=2000, subsample=0.5,
            subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1, n_jobs=16)


def model(kind: str, seed: int = 0):
    if kind in ("mean", "control", "rtime"):
        return lgb.LGBMRegressor(random_state=seed, **BASE)
    if kind.startswith("q"):
        return lgb.LGBMRegressor(objective="quantile", alpha=int(kind[1:]) / 100, random_state=seed, **BASE)
    if kind == "cls3":
        return lgb.LGBMClassifier(objective="multiclass", random_state=seed, **BASE)
    raise ValueError(kind)


def inner_split(df: pd.DataFrame, train: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    days = pd.DatetimeIndex(np.sort(df.loc[train, "tday"].unique()))
    hold_first = days[days > days[-1] - pd.Timedelta(days=365)][0]
    k = days.searchsorted(hold_first)
    inner_train = train & (df["tday"] <= days[k - 2]).to_numpy()
    inner_hold = train & (df["tday"] >= hold_first).to_numpy()
    assert df.loc[inner_train, "t_dec"].max() + pd.Timedelta(minutes=31) < df.loc[inner_hold, "t_dec"].min()
    return inner_train, inner_hold


def control_rows(sub: pd.DataFrame, Fbuy: pd.DataFrame, seed: int = 0):
    rng = np.random.default_rng(seed)
    gs = sub["g"].unique()
    pick = pd.Series(rng.choice([1, -1], len(gs)), index=gs)
    sub = sub[sub["side"].to_numpy() == pick.reindex(sub["g"]).to_numpy()]
    return Fbuy.loc[sub["g"], COLS].to_numpy(np.float32), sub["r_gross"].to_numpy(np.float64)


def fit_predict(kind, seed, tr: pd.DataFrame, te: pd.DataFrame, Fbuy) -> pd.DataFrame:
    if kind == "control":
        X, y = control_rows(tr, Fbuy, seed)
        Xte = Fbuy.loc[te["g"], COLS].to_numpy(np.float32)
    elif kind == "rtime":
        oth = tr[~tr["reason_gross"].isin([0, 1, 2])]
        X, y = oth[COLS].to_numpy(np.float32), oth["r_gross"].to_numpy(np.float64)
        Xte = te[COLS].to_numpy(np.float32)
    elif kind == "cls3":
        X = tr[COLS].to_numpy(np.float32)
        y = np.where(tr["reason_gross"].isin([0, 1]), 0, np.where(tr["reason_gross"] == 2, 1, 2))
        Xte = te[COLS].to_numpy(np.float32)
    else:
        X, y = tr[COLS].to_numpy(np.float32), tr["r_gross"].to_numpy(np.float64)
        Xte = te[COLS].to_numpy(np.float32)
    m = model(kind, seed).fit(X, y)
    out = pd.DataFrame({"g": te["g"].to_numpy(), "side": te["side"].to_numpy()})
    if kind == "cls3":
        p = m.predict_proba(Xte)
        out["p_sl"], out["p_tp"], out["p_oth"] = p[:, 0], p[:, 1], p[:, 2]
    else:
        out["pred"] = m.predict(Xte).astype(np.float32)
    return out


def check_reuse(df, Fbuy) -> None:
    """Refit E2's lgbm_A4_s0 on F1 and require identical test predictions (plan section 3)."""
    tr, te = split(df, "F1")
    new = fit_predict("mean", 0, df[tr], df[te], Fbuy)["pred"].to_numpy()
    old = pd.read_parquet(E2_PREDS / "lgbm_A4_s0__F1.parquet")["pred"].to_numpy()
    diff = float(np.max(np.abs(new - old)))
    print(f"reuse check F1: max |new - E2| = {diff:.2e}", flush=True)
    if diff > 1e-5:
        raise RuntimeError("E2 mean predictions are not reproducible: cannot reuse them")


def main() -> None:
    plan_sha = verify(PLAN)
    log_run("E4_train", "started", plan=plan_sha[:12], commit=git_commit())
    df, Fbuy = load_rows()
    OUT.mkdir(parents=True, exist_ok=True)
    check_reuse(df, Fbuy)
    consts = {}
    for fold, _, _ in FOLDS:
        tr, te = split(df, fold)
        itr, ihd = inner_split(df, tr)
        jobs = [(f"mean_s{s}", "mean", s, "inner") for s in (0, 1, 2)] + \
               [("q25", "q25", 0, "inner"), ("q75", "q75", 0, "inner"), ("control", "control", 0, "inner")] + \
               [(k, k, 0, "test") for k in ("q25", "q50", "q75", "cls3", "rtime")]
        for name, kind, seed, where in jobs:
            path = OUT / f"{name}__{fold}__{where}.parquet"
            if path.exists():
                continue
            t0 = time.time()
            a, b = (df[itr], df[ihd]) if where == "inner" else (df[tr], df[te])
            fit_predict(kind, seed, a, b, Fbuy).to_parquet(path, index=False)
            print(f"{fold} {where} {name}: train {len(a):,} -> {len(b):,} ({time.time() - t0:.0f}s)", flush=True)
        full = df[tr]
        consts[fold] = {"m_tp": float(full.loc[full.reason_gross == 2, "r_gross"].mean()),
                        "m_sl": float(full.loc[full.reason_gross.isin([0, 1]), "r_gross"].mean()),
                        "inner_hold": [str(df.loc[ihd, "tday"].min().date()), str(df.loc[ihd, "tday"].max().date())]}
    (OUT / "constants.json").write_text(json.dumps(consts, indent=2), encoding="utf-8")
    log_run("E4_train", "ok", plan=plan_sha[:12])


if __name__ == "__main__":
    main()
