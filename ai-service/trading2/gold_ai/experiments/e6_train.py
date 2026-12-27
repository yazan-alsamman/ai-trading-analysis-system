"""E6 downstream training (plan: gold_ai/plans/E6_PLAN.md section 4).

Target r_gross of H30 m1.5 (labels_v1), folds F1-F7, LightGBM with E2/E4 params (seed 0), inner + full splits.
Arms: A = features_v1 (reused from E3 after a check), R = embedding only, AR = features_v1 + embedding,
AZ = features_v1 + random-encoder embedding. Calibrated control (BUY view, random side) for AR.
Embeddings: dev encoder for F1-F5, val encoder for F6-F7 (train and test of a fold use the same encoder).
Run: python -m gold_ai.experiments.e6_train   (resumable)
Output: gold_ai/datasets/e6_preds/{mean|ctrl}_{arm}__{fold}__{inner|test}.parquet  (g, side, pred)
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
from .e2_data import FOLDS
from .e3_train import COLS, OUT as E3_PREDS, base_frames, config_rows, fit_pred as e3_fit, splits
from .e4_train import BASE

PLAN = PKG / "plans" / "E6_PLAN.md"
OUT = PKG / "datasets" / "e6_preds"
EMB = PKG / "datasets" / "e6_embed"
K = 32
E = [f"e{k}" for k in range(K)]
Z = [f"z{k}" for k in range(K)]
ARMS = {"R": E, "AR": COLS + E, "AZ": COLS + Z}
ENC = {f: ("dev" if f in ("F1", "F2", "F3", "F4", "F5") else "val") for f, _, _ in FOLDS}


def attach(df: pd.DataFrame, enc: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Adds e* (trained) and z* (random) columns of the row's side view; returns (df, BUY-view frame by g)."""
    buy = df["side"].to_numpy() == 1
    views = {}
    for kind, cols in (("trained", E), ("random", Z)):
        x = pd.read_parquet(EMB / f"{enc}_{kind}.parquet").set_index("g")
        b = x[[f"b{k}" for k in range(K)]].to_numpy()
        s = x[[f"s{k}" for k in range(K)]].to_numpy()
        pos = x.index.get_indexer(df["g"])
        if (pos < 0).any():
            raise RuntimeError(f"missing embeddings for {(pos < 0).sum()} rows")
        v = np.where(buy[:, None], b[pos], s[pos])
        for k, c in enumerate(cols):
            df[c] = v[:, k]
        views[kind] = pd.DataFrame(b, index=x.index, columns=cols)
    return df, views["trained"]


def fit(tr: pd.DataFrame, te: pd.DataFrame, cols: list[str], control: bool, Fb: pd.DataFrame) -> pd.DataFrame:
    if control:
        rng = np.random.default_rng(0)
        gs = tr["g"].unique()
        pick = pd.Series(rng.choice([1, -1], len(gs)), index=gs)
        tr = tr[tr["side"].to_numpy() == pick.reindex(tr["g"]).to_numpy()]
        X, Xte = Fb.loc[tr["g"], cols].to_numpy(np.float32), Fb.loc[te["g"], cols].to_numpy(np.float32)
    else:
        X, Xte = tr[cols].to_numpy(np.float32), te[cols].to_numpy(np.float32)
    mdl = lgb.LGBMRegressor(random_state=0, **BASE).fit(X, tr["r_gross"].to_numpy(np.float64))
    return pd.DataFrame({"g": te["g"].to_numpy(), "side": te["side"].to_numpy(),
                         "pred": mdl.predict(Xte).astype(np.float32)})


def reuse_a(df: pd.DataFrame, F: pd.DataFrame) -> None:
    """Arm A = E3 configuration H30 m1.5 (= E2/E4 A4). Check F1 is reproduced exactly, then copy."""
    tr, te, _, _ = splits(df, "F1", 30)
    new = e3_fit(df[tr], df[te], False, F)["pred"].to_numpy()
    old = pd.read_parquet(E3_PREDS / "mean_H30_m1.5__F1__test.parquet")["pred"].to_numpy()
    diff = float(np.max(np.abs(new - old)))
    print(f"reuse check arm A F1: max |new - E3| = {diff:.2e}", flush=True)
    if diff > 1e-5:
        raise RuntimeError("pipeline does not reproduce arm A")
    for f, _, _ in FOLDS:
        for where in ("inner", "test"):
            shutil.copy(E3_PREDS / f"mean_H30_m1.5__{f}__{where}.parquet", OUT / f"mean_A__{f}__{where}.parquet")


def main() -> None:
    plan_sha = verify(PLAN)
    log_run("E6_train", "started", plan=plan_sha[:12], commit=git_commit())
    OUT.mkdir(parents=True, exist_ok=True)
    g, F, Fs = base_frames()
    df = config_rows(30, 1.5, g, F, Fs)
    if not (OUT / "mean_A__F7__test.parquet").exists():
        reuse_a(df, F)
    for enc in ("dev", "val"):
        d, Eb = attach(df.copy(), enc)
        Fb = F[COLS].join(Eb)
        for f in [f for f, e in ENC.items() if e == enc]:
            tr, te, itr, ihd = splits(d, f, 30)
            jobs = [("mean", a, False) for a in ARMS] + [("ctrl", "AR", True)]
            for kind, arm, ctl in jobs:
                for where, (a, b) in (("inner", (itr, ihd)), ("test", (tr, te))):
                    path = OUT / f"{kind}_{arm}__{f}__{where}.parquet"
                    if path.exists():
                        continue
                    t0 = time.time()
                    fit(d[a], d[b], ARMS[arm], ctl, Fb).to_parquet(path, index=False)
                    print(f"{enc} {f} {kind} {arm} {where}: {a.sum():,} -> {b.sum():,} ({time.time() - t0:.0f}s)",
                          flush=True)
        del d, Fb
        gc.collect()
    log_run("E6_train", "ok", plan=plan_sha[:12])


if __name__ == "__main__":
    main()
