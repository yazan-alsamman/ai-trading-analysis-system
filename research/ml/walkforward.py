"""Walk-forward direction prediction.

Usage: python research/ml/walkforward.py
Folds: test each year 2018..2023 (DEV) training on everything before it, then
VAL (2024-01..2025-06) training on 2016..2023. One day of purge between train
and test. HOLDOUT is never loaded.
Models: logistic regression, LightGBM, XGBoost, and LightGBM on shuffled
labels (the noise level). Fixed hyper-parameters, early stopping on the last
15% of each training window (time ordered), never on the test fold.
Writes data/processed/ml_dataset.parquet, research/output/ml_folds.csv,
research/output/ml_oos.parquet (out-of-sample predictions).
"""
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "research"))
os.chdir(ROOT)
from engine.config import LEGACY_VAL, PERIODS, Costs  # noqa: E402
from engine.data import load_bars, news_events  # noqa: E402
from ml.dataset import build  # noqa: E402

import lightgbm as lgb  # noqa: E402
import xgboost as xgb  # noqa: E402

warnings.filterwarnings("ignore")
pd.set_option("display.width", 220)
TARGETS = ["y_1", "y_4", "y_16", "y_bar"]
SEED = 7


def folds():
    out = []
    for y in range(2018, 2024):
        out.append((str(y), pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y}-12-31 23:59")))
    a, b = LEGACY_VAL
    out.append(("VAL", a, b))
    return out


def fit_lgb(X, y, Xv, yv):
    m = lgb.LGBMClassifier(n_estimators=3000, learning_rate=0.02, num_leaves=31, min_child_samples=300,
                           subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0,
                           random_state=SEED, verbose=-1, n_jobs=8)
    m.fit(X, y, eval_set=[(Xv, yv)], callbacks=[lgb.early_stopping(150, verbose=False)])
    return m


def fit_xgb(X, y, Xv, yv):
    m = xgb.XGBClassifier(n_estimators=3000, learning_rate=0.02, max_depth=5, min_child_weight=50,
                          subsample=0.8, colsample_bytree=0.7, reg_lambda=5.0, tree_method="hist",
                          early_stopping_rounds=150, eval_metric="logloss", random_state=SEED, n_jobs=8)
    m.fit(X, y, eval_set=[(Xv, yv)], verbose=False)
    return m


def fit_lr(X, y, Xv, yv):
    m = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.05, max_iter=1000))
    m.fit(X, y)
    return m


def scores(y, p):
    conf = np.abs(p - 0.5)
    top = conf >= np.quantile(conf, 0.9)
    return {"auc": roc_auc_score(y, p), "acc": np.mean((p > 0.5) == y),
            "acc_top10": np.mean((p[top] > 0.5) == y[top]), "base_up": y.mean()}


def main() -> None:
    t0 = time.time()
    path = "data/processed/ml_dataset.parquet"
    if os.path.exists(path):
        ds = pd.read_parquet(path)
    else:
        m1 = load_bars(Costs(), end=LEGACY_VAL[1])          # HOLDOUT never loaded
        ds = build(m1, news_events())
        ds.to_parquet(path)
    feats = [c for c in ds.columns if c not in ("t", "pos", "close", "atr_d")
             and not c.startswith(("fwd_", "y_"))]
    print(f"dataset {len(ds):,} rows, {len(feats)} features, {ds.index[0]} .. {ds.index[-1]} ({time.time()-t0:.0f}s)")
    print("features:", feats)

    rows, oos, imps = [], [], []
    rng = np.random.default_rng(SEED)
    for target in TARGETS:
        for name, a, b in folds():
            tr = ds[(ds["t"] < a - pd.Timedelta(days=1)) & ds[target].notna()]
            te = ds[(ds["t"] >= a) & (ds["t"] <= b) & ds[target].notna()]
            cut = int(len(tr) * 0.85)
            X, y = tr[feats].iloc[:cut], tr[target].iloc[:cut].astype(int)
            Xv, yv = tr[feats].iloc[cut:], tr[target].iloc[cut:].astype(int)
            Xt, yt = te[feats], te[target].astype(int).to_numpy()
            preds = {}
            for mname, fit in (("lr", fit_lr), ("lgb", fit_lgb), ("xgb", fit_xgb)):
                m = fit(X, y, Xv, yv)
                preds[mname] = m.predict_proba(Xt)[:, 1]
                if mname == "lgb":
                    imps.append(pd.Series(m.booster_.feature_importance("gain"), index=feats, name=f"{target}_{name}"))
            ys, yvs = rng.permutation(y.to_numpy()), rng.permutation(yv.to_numpy())
            preds["lgb_shuffled"] = fit_lgb(X, ys, Xv, yvs).predict_proba(Xt)[:, 1]
            for mname, p in preds.items():
                rows.append({"target": target, "fold": name, "model": mname, "n_train": len(tr), "n_test": len(te),
                             **scores(yt, p)})
            o = te[["t", "pos", target] + [c for c in te.columns if c.startswith("fwd_")]].copy()
            for mname, p in preds.items():
                o[f"p_{mname}"] = p
            o["target"], o["fold"] = target, name
            oos.append(o)
            r = [x for x in rows if x["target"] == target and x["fold"] == name]
            print(f"{target:6s} {name:4s} " + "  ".join(f"{x['model']} {x['auc']:.4f}" for x in r)
                  + f"   ({time.time()-t0:.0f}s)", flush=True)

    res = pd.DataFrame(rows)
    res.to_csv("research/output/ml_folds.csv", index=False)
    pd.concat(oos).to_parquet("research/output/ml_oos.parquet")
    pd.concat(imps, axis=1).to_csv("research/output/ml_importance.csv")

    print("\n=== AUC by fold (0.5 = coin flip)")
    print(res.pivot_table(index=["target", "fold"], columns="model", values="auc").round(4).to_string())
    dev = res[res["fold"] != "VAL"]
    print("\n=== DEV mean (2018-2023) and VAL")
    s = dev.groupby(["target", "model"])[["auc", "acc", "acc_top10", "base_up"]].mean()
    s["auc_std_years"] = dev.groupby(["target", "model"])["auc"].std()
    s["years_auc>0.5"] = dev.groupby(["target", "model"])["auc"].apply(lambda x: int((x > 0.5).sum()))
    v = res[res["fold"] == "VAL"].set_index(["target", "model"])[["auc", "acc", "acc_top10"]].add_prefix("VAL_")
    print(s.join(v).round(4).to_string())
    imp = pd.concat(imps, axis=1)
    print("\n=== LightGBM top features (mean gain share across folds, y_4)")
    g = imp[[c for c in imp.columns if c.startswith("y_4_")]]
    print((g / g.sum()).mean(axis=1).sort_values(ascending=False).head(15).round(4).to_string())
    print(f"\ndone in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
