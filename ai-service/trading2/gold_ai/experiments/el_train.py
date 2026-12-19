"""EL training (plan: gold_ai/plans/EL_PLAN.md sections 2-4).

Configs: target m in {2, 3, inf} x arm in {A (features_v1), B (features_v1 + features_brk_v1)}.
Per config and fold: LightGBM (E2 params, seed 0) on the inner split and on the full split; control
(BUY-view features, random side) for m=inf arm B. Purge: last exit of the training rows < first test decision.
Run: python -m gold_ai.experiments.el_train   (resumable)
Output: gold_ai/datasets/el_preds/{mean|ctrl}_{cfg}__{fold}__{inner|test}.parquet  (g, side, pred)
"""
from __future__ import annotations

import gc
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..features import breaks
from ..features.registry import mirror
from ..registry import git_commit, log_run, verify
from ..settings import PKG, costs
from .common import decisions
from .e2_data import ARMS, FEAT, FOLDS
from .e4_train import BASE

PLAN = PKG / "plans" / "EL_PLAN.md"
LAB = PKG / "datasets" / "labels_long_v1" / "labels.parquet"
BRK = PKG / "datasets" / breaks.VERSION / "features.parquet"
OUT = PKG / "datasets" / "el_preds"
COLS = {"A": ARMS["A4"], "B": ARMS["A4"] + breaks.NAMES}
CONFIGS = [(m, arm) for m in (np.inf, 3.0, 2.0) for arm in ("B", "A")]


def tag(m: float, arm: str) -> str:
    return f"L{'inf' if not np.isfinite(m) else int(m)}-{arm}"


def frames():
    g = decisions()
    g = g[g["period"].isin(["DEV", "VAL"])]
    F = pd.read_parquet(FEAT / "features.parquet").set_index("g")
    Fb = pd.read_parquet(BRK).set_index("g")
    F = F.join(Fb)
    F = F.loc[F.index.isin(g["g"])]
    Fs = breaks.mirror(mirror(F))
    return g, F, Fs


def rows(m: float, g: pd.DataFrame, F=None, Fs=None) -> pd.DataFrame:
    """Rows (decision, side) for target m, sorted by (t_dec, BUY first). With features if F is given."""
    lab = pd.read_parquet(LAB, columns=["g", "side", "m", "r_net", "r_gross", "reason", "k_exit", "held"])
    lab = lab[(lab["m"] == m) if np.isfinite(m) else ~np.isfinite(lab["m"])].drop(columns="m")
    gi = g.set_index("g")
    if F is not None:
        df = pd.concat([lab[lab.side == 1].join(F, on="g"), lab[lab.side == -1].join(Fs, on="g")], ignore_index=True)
    else:
        df = lab.join(pd.read_parquet(FEAT / "features.parquet", columns=["g", "cost_sigma"]).set_index("g"), on="g")
        df = df.reset_index(drop=True)
    meta = gi.reindex(df["g"])
    comm = costs()["commission_lot_rt"] / costs()["contract_oz"]
    df["t_dec"] = meta["t_dec"].to_numpy()
    df["tday"] = pd.to_datetime(meta["tday"].to_numpy())
    d = meta["d_120"].to_numpy(np.float64)
    df["cost_r"] = meta["cost_r_120"].to_numpy(np.float32)
    df["c_hat"] = ((df["cost_sigma"].astype(np.float64) * meta["sigma15"].to_numpy() + comm) / (d + comm)).astype(np.float32)
    df["r_net_x2"] = (df["r_net"] - df["cost_r"]).astype(np.float32)
    df["t_exit"] = df["t_dec"] + pd.to_timedelta(df["held"].astype(np.int64), unit="m")
    df["month"] = pd.DatetimeIndex(df["t_dec"]).tz_localize(None).to_period("M").astype(str)
    df["fold"] = ""
    for name, a, b in FOLDS:
        df.loc[(df.tday >= a) & (df.tday <= b), "fold"] = name
    return df.sort_values(["t_dec", "side"], ascending=[True, False]).reset_index(drop=True)


def splits(df: pd.DataFrame, fold: str):
    """(train, test, inner_train, inner_hold): expanding window, 1-trading-day embargo, exit-time purge check."""
    test = (df["fold"] == fold).to_numpy()
    days = pd.DatetimeIndex(np.sort(df["tday"].unique()))
    k = days.searchsorted(df.loc[test, "tday"].min())
    train = (df["tday"] <= days[k - 2]).to_numpy()
    tdays = pd.DatetimeIndex(np.sort(df.loc[train, "tday"].unique()))
    hold_first = tdays[tdays > tdays[-1] - pd.Timedelta(days=365)][0]
    j = tdays.searchsorted(hold_first)
    itr = train & (df["tday"] <= tdays[j - 2]).to_numpy()
    ihd = train & (df["tday"] >= hold_first).to_numpy()
    for a, b in ((train, test), (itr, ihd)):
        if df.loc[a, "t_exit"].max() >= df.loc[b, "t_dec"].min():
            raise RuntimeError(f"purge failed {fold}")
    return train, test, itr, ihd


def fit_pred(tr, te, cols, control: bool, F) -> pd.DataFrame:
    if control:
        rng = np.random.default_rng(0)
        gs = tr["g"].unique()
        pick = pd.Series(rng.choice([1, -1], len(gs)), index=gs)
        tr = tr[tr["side"].to_numpy() == pick.reindex(tr["g"]).to_numpy()]
        X, Xte = F.loc[tr["g"], cols].to_numpy(np.float32), F.loc[te["g"], cols].to_numpy(np.float32)
    else:
        X, Xte = tr[cols].to_numpy(np.float32), te[cols].to_numpy(np.float32)
    mdl = lgb.LGBMRegressor(random_state=0, **BASE).fit(X, tr["r_gross"].to_numpy(np.float64))
    out = pd.DataFrame({"g": te["g"].to_numpy(), "side": te["side"].to_numpy(),
                        "pred": mdl.predict(Xte).astype(np.float32)})
    return out, mdl


def main() -> None:
    plan_sha = verify(PLAN)
    log_run("EL_train", "started", plan=plan_sha[:12], commit=git_commit())
    OUT.mkdir(parents=True, exist_ok=True)
    g, F, Fs = frames()
    imp = []
    for m in (np.inf, 3.0, 2.0):
        df = rows(m, g, F, Fs)
        for arm in ("B", "A"):
            t, cols = tag(m, arm), COLS[arm]
            kinds = [("mean", False)] + ([("ctrl", True)] if (not np.isfinite(m) and arm == "B") else [])
            for f, _, _ in FOLDS:
                tr, te, itr, ihd = splits(df, f)
                for kind, ctl in kinds:
                    for where, (a, b) in (("inner", (itr, ihd)), ("test", (tr, te))):
                        path = OUT / f"{kind}_{t}__{f}__{where}.parquet"
                        if path.exists():
                            continue
                        t0 = time.time()
                        out, mdl = fit_pred(df[a], df[b], cols, ctl, F)
                        out.to_parquet(path, index=False)
                        if kind == "mean" and where == "test" and arm == "B":
                            imp.append(pd.Series(mdl.booster_.feature_importance("gain"), index=cols, name=f"{t}_{f}"))
                        print(f"{t} {f} {kind} {where}: {a.sum():,} -> {b.sum():,} ({time.time() - t0:.0f}s)", flush=True)
        del df
        gc.collect()
    if imp:
        pd.concat(imp, axis=1).to_parquet(OUT / "importance_B.parquet")
    log_run("EL_train", "ok", plan=plan_sha[:12])


if __name__ == "__main__":
    main()
