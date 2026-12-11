"""ED training (plan: gold_ai/plans/ED_PLAN.md sections 2-3).

Target r_gross of H30 m1.5 (labels_v1), folds F1-F7, LightGBM with E2/E4 params (seed 0), inner + full splits.
Arms: M = mirror view (reused from E3 after a check), MS = mirror view + side, S = raw market view (BUY view for
both sides) + side, SEP = raw view, separate BUY and SELL models, MW = mirror view with uniqueness weights.
Calibrated control reused from E3 (ctrl_H30_m1.5).
Run: python -m gold_ai.experiments.ed_train   (resumable)
Output: gold_ai/datasets/ed_preds/{mean|ctrl}_{arm}__{fold}__{inner|test}.parquet  (g, side, pred)
"""
from __future__ import annotations

import gc
import shutil
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..registry import git_commit, log_run, verify
from ..settings import PKG
from .common import labels
from .e2_data import FOLDS
from .e3_train import COLS, OUT as E3_PREDS, base_frames, config_rows, fit_pred as e3_fit, splits
from .e4_train import BASE

PLAN = PKG / "plans" / "ED_PLAN.md"
OUT = PKG / "datasets" / "ed_preds"
H, M = 30, 1.5
ARMS = ("MS", "S", "SEP", "MW")
VIEW = {"MS": "mirror", "S": "raw", "SEP": "raw", "MW": "mirror"}


def uniq_weights(tr: pd.DataFrame) -> np.ndarray:
    """Uniqueness weight per row: mean of 1/c_t over the row's outcome window [j, k_exit_gross], where c_t counts
    decisions (in this training set) whose window [j, max k_exit_gross over sides] covers bar t."""
    j = tr["j"].to_numpy(np.int64)
    k = tr["k_exit_gross"].to_numpy(np.int64)
    gw = pd.DataFrame({"g": tr["g"].to_numpy(), "j": j, "k": k}).groupby("g").agg(j=("j", "first"), k=("k", "max"))
    lo = int(gw["j"].min())
    n = int(gw["k"].max()) - lo + 2
    cnt = np.zeros(n + 1)
    np.add.at(cnt, gw["j"].to_numpy() - lo, 1)
    np.add.at(cnt, gw["k"].to_numpy() - lo + 1, -1)
    c = np.cumsum(cnt)[:n]
    inv = np.where(c > 0, 1.0 / np.maximum(c, 1), 0.0)
    P = np.r_[0.0, np.cumsum(inv)]
    a, b = j - lo, k - lo
    return (P[b + 1] - P[a]) / (b - a + 1)


def fit(tr: pd.DataFrame, te: pd.DataFrame, arm: str) -> pd.DataFrame:
    y = tr["r_gross"].to_numpy(np.float64)
    if arm in ("MS", "S"):
        cols = COLS + ["side"]
        mdl = lgb.LGBMRegressor(random_state=0, **BASE).fit(tr[cols].to_numpy(np.float32), y)
        pred = mdl.predict(te[cols].to_numpy(np.float32))
    elif arm == "MW":
        w = uniq_weights(tr)
        mdl = lgb.LGBMRegressor(random_state=0, **BASE).fit(tr[COLS].to_numpy(np.float32), y, sample_weight=w)
        pred = mdl.predict(te[COLS].to_numpy(np.float32))
    else:                                                  # SEP
        pred = np.full(len(te), np.nan)
        for s in (1, -1):
            a, b = tr["side"].to_numpy() == s, te["side"].to_numpy() == s
            mdl = lgb.LGBMRegressor(random_state=0, **BASE).fit(tr.loc[a, COLS].to_numpy(np.float32), y[a])
            pred[b] = mdl.predict(te.loc[b, COLS].to_numpy(np.float32))
    return pd.DataFrame({"g": te["g"].to_numpy(), "side": te["side"].to_numpy(), "pred": pred.astype(np.float32)})


def reuse_m(df: pd.DataFrame, F: pd.DataFrame) -> None:
    """Arm M = E3 H30 m1.5 (= E2/E4 A4 = E6 arm A). Check F1 is reproduced exactly, then copy with the control."""
    tr, te, _, _ = splits(df, "F1", H)
    new = e3_fit(df[tr], df[te], False, F)["pred"].to_numpy()
    old = pd.read_parquet(E3_PREDS / "mean_H30_m1.5__F1__test.parquet")["pred"].to_numpy()
    diff = float(np.max(np.abs(new - old)))
    print(f"reuse check arm M F1: max |new - E3| = {diff:.2e}", flush=True)
    if diff > 1e-5:
        raise RuntimeError("pipeline does not reproduce arm M")
    for f, _, _ in FOLDS:
        for where in ("inner", "test"):
            shutil.copy(E3_PREDS / f"mean_H30_m1.5__{f}__{where}.parquet", OUT / f"mean_M__{f}__{where}.parquet")
            shutil.copy(E3_PREDS / f"ctrl_H30_m1.5__{f}__{where}.parquet", OUT / f"ctrl_M__{f}__{where}.parquet")


def main() -> None:
    plan_sha = verify(PLAN)
    log_run("ED_train", "started", plan=plan_sha[:12], commit=git_commit())
    OUT.mkdir(parents=True, exist_ok=True)
    g, F, Fs = base_frames()
    kx = labels(H, g, cols=["g", "side", "m", "k_exit_gross"])
    kx = kx[kx["m"] == M][["g", "side", "k_exit_gross"]]
    for view in ("mirror", "raw"):
        df = config_rows(H, M, g, F, Fs if view == "mirror" else F)
        df = df.merge(kx, on=["g", "side"], how="left", validate="1:1")
        if df["k_exit_gross"].isna().any():
            raise RuntimeError("missing exit index")
        df["side"] = df["side"].astype(np.float32)
        if view == "mirror" and not (OUT / "mean_M__F7__test.parquet").exists():
            reuse_m(df, F)
        for f, _, _ in FOLDS:
            tr, te, itr, ihd = splits(df, f, H)
            for arm in [a for a in ARMS if VIEW[a] == view]:
                for where, (a, b) in (("inner", (itr, ihd)), ("test", (tr, te))):
                    path = OUT / f"mean_{arm}__{f}__{where}.parquet"
                    if path.exists():
                        continue
                    t0 = time.time()
                    fit(df[a], df[b], arm).to_parquet(path, index=False)
                    print(f"{view} {f} {arm} {where}: {a.sum():,} -> {b.sum():,} ({time.time() - t0:.0f}s)", flush=True)
        del df
        gc.collect()
    log_run("ED_train", "ok", plan=plan_sha[:12])


if __name__ == "__main__":
    main()
