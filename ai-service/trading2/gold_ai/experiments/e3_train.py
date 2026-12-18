"""E3 data and training for 12 configurations (plan: gold_ai/plans/E3_PLAN.md sections 2-3, 5).

Per configuration (H, m) and fold: mean model (LightGBM A4, seed 0) on the inner split and the full split.
Control (BUY features, random side) only for m = 1.5. H30 m1.5 is reused from E2/E4 after a check.
Run: python -m gold_ai.experiments.e3_train   (resumable)
Output: gold_ai/datasets/e3_preds/{mean|ctrl}_H{H}_m{m}__{fold}__{inner|test}.parquet  (g, side, pred)
"""
from __future__ import annotations

import gc
import shutil
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..features.registry import mirror
from ..registry import git_commit, log_run, verify
from ..settings import PKG, costs
from .common import decisions, labels
from .e2_data import ARMS, FEAT, FOLDS, PREDS as E2_PREDS
from .e4_train import BASE, OUT as E4_PREDS

PLAN = PKG / "plans" / "E3_PLAN.md"
OUT = PKG / "datasets" / "e3_preds"
COLS = ARMS["A4"]                     # same column order as E2/E4 (colsample depends on it)
HS, MS = (15, 30, 60, 120), (1.0, 1.5, 2.0)
CONFIGS = [(h, m) for h in HS for m in MS]


def tag(h: int, m: float) -> str:
    return f"H{h}_m{m}"


def base_frames():
    g = decisions()
    g = g[g["period"].isin(["DEV", "VAL"])]
    F = pd.read_parquet(FEAT / "features.parquet").set_index("g")
    F = F.loc[F.index.isin(g["g"])]
    return g, F, mirror(F)


def config_rows(h: int, m: float, g: pd.DataFrame, F: pd.DataFrame, Fs: pd.DataFrame, with_x: bool = True) -> pd.DataFrame:
    """Rows (decision, side) for configuration (h, m), sorted like e2_data.load_rows."""
    lab = labels(h, g, cols=["g", "side", "m", "r_gross", "r_net", "reason_gross"])
    lab = lab[lab["m"] == m].drop(columns="m")
    comm = costs()["commission_lot_rt"] / costs()["contract_oz"]
    gi = g.set_index("g")
    if with_x:
        df = pd.concat([lab[lab.side == 1].join(F, on="g"), lab[lab.side == -1].join(Fs, on="g")], ignore_index=True)
    else:
        df = lab.join(F[["cost_sigma"]], on="g").reset_index(drop=True)
    meta = gi.reindex(df["g"])
    df["t_dec"] = meta["t_dec"].to_numpy()
    df["sigma15"] = meta["sigma15"].to_numpy()
    df["c_hat"] = ((df["cost_sigma"].astype(np.float64) * df["sigma15"] + comm)
                   / (df["d"].astype(np.float64) + comm)).astype(np.float32)
    df["r_net_x2"] = (df["r_net"] - df["cost_r"]).astype(np.float32)
    df["month"] = pd.DatetimeIndex(df["t_dec"]).tz_localize(None).to_period("M").astype(str)
    df["tday"] = pd.to_datetime(df["tday"])
    df["fold"] = ""
    for name, a, b in FOLDS:
        df.loc[(df.tday >= a) & (df.tday <= b), "fold"] = name
    df["H"], df["m"] = np.int16(h), np.float32(m)
    return df.sort_values(["t_dec", "side"], ascending=[True, False]).reset_index(drop=True)


def splits(df: pd.DataFrame, fold: str, h: int):
    """(train, test, inner_train, inner_hold) masks with purge + 1-day embargo, checked for horizon h."""
    test = (df["fold"] == fold).to_numpy()
    days = pd.DatetimeIndex(np.sort(df["tday"].unique()))
    k = days.searchsorted(df.loc[test, "tday"].min())
    train = (df["tday"] <= days[k - 2]).to_numpy()
    tdays = pd.DatetimeIndex(np.sort(df.loc[train, "tday"].unique()))
    hold_first = tdays[tdays > tdays[-1] - pd.Timedelta(days=365)][0]
    j = tdays.searchsorted(hold_first)
    itr = train & (df["tday"] <= tdays[j - 2]).to_numpy()
    ihd = train & (df["tday"] >= hold_first).to_numpy()
    gap = pd.Timedelta(minutes=h + 1)
    for a, b in ((train, test), (itr, ihd)):
        if df.loc[a, "t_dec"].max() + gap >= df.loc[b, "t_dec"].min():
            raise RuntimeError(f"purge failed {fold} H{h}")
    return train, test, itr, ihd


def fit_pred(tr: pd.DataFrame, te: pd.DataFrame, control: bool, Fb: pd.DataFrame) -> pd.DataFrame:
    if control:
        rng = np.random.default_rng(0)
        gs = tr["g"].unique()
        pick = pd.Series(rng.choice([1, -1], len(gs)), index=gs)
        tr = tr[tr["side"].to_numpy() == pick.reindex(tr["g"]).to_numpy()]
        X, Xte = Fb.loc[tr["g"], COLS].to_numpy(np.float32), Fb.loc[te["g"], COLS].to_numpy(np.float32)
    else:
        X, Xte = tr[COLS].to_numpy(np.float32), te[COLS].to_numpy(np.float32)
    mdl = lgb.LGBMRegressor(random_state=0, **BASE).fit(X, tr["r_gross"].to_numpy(np.float64))
    return pd.DataFrame({"g": te["g"].to_numpy(), "side": te["side"].to_numpy(),
                         "pred": mdl.predict(Xte).astype(np.float32)})


def reuse_h30(df: pd.DataFrame, F: pd.DataFrame) -> None:
    """Check the pipeline reproduces E2 on F1, then copy H30 m1.5 predictions from E2/E4."""
    tr, te, _, _ = splits(df, "F1", 30)
    new = fit_pred(df[tr], df[te], False, F)["pred"].to_numpy()
    old = pd.read_parquet(E2_PREDS / "lgbm_A4_s0__F1.parquet")["pred"].to_numpy()
    diff = float(np.max(np.abs(new - old)))
    print(f"reuse check H30 m1.5 F1: max |new - E2| = {diff:.2e}", flush=True)
    if diff > 1e-5:
        raise RuntimeError("pipeline does not reproduce E2")
    t = tag(30, 1.5)
    for f, _, _ in FOLDS:
        shutil.copy(E2_PREDS / f"lgbm_A4_s0__{f}.parquet", OUT / f"mean_{t}__{f}__test.parquet")
        shutil.copy(E2_PREDS / f"control_A4__{f}.parquet", OUT / f"ctrl_{t}__{f}__test.parquet")
        shutil.copy(E4_PREDS / f"mean_s0__{f}__inner.parquet", OUT / f"mean_{t}__{f}__inner.parquet")
        shutil.copy(E4_PREDS / f"control__{f}__inner.parquet", OUT / f"ctrl_{t}__{f}__inner.parquet")


def main() -> None:
    plan_sha = verify(PLAN)
    log_run("E3_train", "started", plan=plan_sha[:12], commit=git_commit())
    OUT.mkdir(parents=True, exist_ok=True)
    g, F, Fs = base_frames()
    for h, m in sorted(CONFIGS, key=lambda c: c != (30, 1.5)):     # reuse check first (fail fast)
        t = tag(h, m)
        df = config_rows(h, m, g, F, Fs)
        if (h, m) == (30, 1.5):
            if not (OUT / f"mean_{t}__F7__inner.parquet").exists():
                reuse_h30(df, F)
            continue
        kinds = [("mean", False)] + ([("ctrl", True)] if m == 1.5 else [])
        for f, _, _ in FOLDS:
            tr, te, itr, ihd = splits(df, f, h)
            for kind, ctl in kinds:
                for where, (a, b) in (("inner", (itr, ihd)), ("test", (tr, te))):
                    path = OUT / f"{kind}_{t}__{f}__{where}.parquet"
                    if path.exists():
                        continue
                    t0 = time.time()
                    fit_pred(df[a], df[b], ctl, F).to_parquet(path, index=False)
                    print(f"{t} {f} {kind} {where}: {a.sum():,} -> {b.sum():,} ({time.time() - t0:.0f}s)", flush=True)
        del df
        gc.collect()
    log_run("E3_train", "ok", plan=plan_sha[:12])


if __name__ == "__main__":
    main()
