"""Diagnosis (owner question 2026-12-12): is the weak result the model layer's fault, or do the candidates (with these
features) simply hold little learnable edge?

All on the pools-model v1 data (same candidates, features, label). IC = Spearman(pred, outcome) per month, averaged.
  T1 walk-forward as used (existing preds W12)            -> what we actually get
  T2 planted edge: add a random column z and label + b*z with true IC 0.03 / 0.05; walk-forward W12
                                                           -> can the model layer find an edge of that size in this noise?
  T3 ceiling: 5-fold CV inside one period, folds = whole weeks (sees the future of the same period)
                                                           -> best case if the market did not change over time
  T4 another model: ridge (linear) walk-forward           -> is LightGBM the problem?
  T5 cleaner target: signed move 60 min after entry in ATR (no stop/target noise), walk-forward
                                                           -> does the trade label's noise hide predictable direction?
  T6 single features: monthly IC of each feature vs the label in 2018-23 and 2024-26, same sign in both
Run: python -m gold_ai.experiments.mp_diag -> reports/mp_diag.txt
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from ..settings import PKG, REPORTS
from .cand_lab import load
from .mp_train import PARAMS

SRC = PKG / "datasets" / "model_pools"
W = 12
P24 = ("2024-01-01", "2026-12-31")
P18 = ("2018-01-01", "2023-12-31")


def ic(t: pd.Series, p: np.ndarray, y: np.ndarray, per: tuple) -> tuple[float, float, float]:
    """Mean monthly Spearman IC, share of positive months, and R of the top 20% (by month) minus all."""
    d = pd.DataFrame({"m": t.dt.to_period("M"), "p": p, "y": y, "t": t})
    d = d[(d["t"] >= per[0]) & (d["t"] <= per[1]) & np.isfinite(d["p"])]
    s = d.groupby("m").apply(lambda g: g["p"].corr(g["y"], method="spearman"), include_groups=False)
    q = d.groupby("m")["p"].transform(lambda x: x >= x.quantile(0.8))
    return s.mean(), (s > 0).mean(), d.loc[q, "y"].mean() - d["y"].mean()


def walk(X: pd.DataFrame, y: np.ndarray, month: pd.Series, start: str = "2023-01", model: str = "lgb") -> np.ndarray:
    pred = np.full(len(y), np.nan)
    for M in pd.period_range(start, month.max(), freq="M"):
        tr = ((month >= M - W) & (month < M)).to_numpy()
        te = (month == M).to_numpy()
        if tr.sum() < 2000 or not te.any():
            continue
        if model == "lgb":
            mdl = lgb.LGBMRegressor(random_state=1, **PARAMS).fit(X[tr], y[tr])
            pred[te] = mdl.predict(X[te])
        else:
            mu, sd = X[tr].mean(), X[tr].std().replace(0, 1)
            mdl = Ridge(alpha=10.0).fit(((X[tr] - mu) / sd).fillna(0), y[tr])
            pred[te] = mdl.predict(((X[te] - mu) / sd).fillna(0))
    return pred


def main() -> None:
    cand = pd.read_parquet(SRC / "cands.parquet")
    X = pd.read_parquet(SRC / "features.parquet")
    P = pd.read_parquet(SRC / "preds.parquet")
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    t = pd.to_datetime(cand["tday"])
    month = t.dt.to_period("M")
    y = cand["label"].to_numpy()
    r = cand["r"].to_numpy()
    out = []

    def add(name: str, p: np.ndarray, target: np.ndarray, per: tuple = P24, label: str = "R") -> None:
        a, b, c = ic(t, p, target, per)
        out.append({"test": name, "period": f"{per[0][:4]}-{per[1][2:4]}", "vs": label, "IC": a, "IC>0 months": b,
                    "top20 lift": c})
        print(out[-1], flush=True)

    # T1
    add("T1 walk-forward as used (LGBM W12, 3 seeds)", P["pred_W12"].to_numpy(), r)
    add("T1 walk-forward as used (LGBM W12, 3 seeds)", P["pred_W12"].to_numpy(), r, P18)

    # T2 planted edge
    rng = np.random.default_rng(11)
    z = rng.standard_normal(len(y))
    for rho in (0.03, 0.05):
        b = rho * y.std() / np.sqrt(1 - rho ** 2)
        yp = y + b * z
        Xp = X.assign(plant=z)
        p = walk(Xp, yp, month)
        add(f"T2 planted edge, true IC {rho}", p, yp, label="label+plant")
        add(f"T2 planted edge, true IC {rho}", p, z, label="plant only")

    # T3 ceiling: CV inside a period with whole-week folds
    for per in (P24, P18):
        m = ((t >= per[0]) & (t <= per[1])).to_numpy()
        wk = t[m].dt.to_period("W").astype(str).to_numpy()
        uw = np.unique(wk)
        fold_of = dict(zip(rng.permutation(uw), np.arange(len(uw)) % 5))
        f = np.array([fold_of[w] for w in wk])
        idx = np.flatnonzero(m)
        p = np.full(len(y), np.nan)
        for k in range(5):
            tr, te = idx[f != k], idx[f == k]
            p[te] = lgb.LGBMRegressor(random_state=1, **PARAMS).fit(X.iloc[tr], y[tr]).predict(X.iloc[te])
        add("T3 ceiling: CV by weeks inside the period", p, r, per)

    # T4 ridge
    Xn = pd.get_dummies(X, columns=["family", "pool"], dtype=float)
    add("T4 ridge (linear) walk-forward", walk(Xn, y, month, model="ridge"), r)

    # T5 cleaner target: signed 60-min move after entry, in ATR
    b = load()
    o, c, atr = b["open"].to_numpy(), b["close"].to_numpy(), b["atr"].to_numpy()
    tday = b["tday"].to_numpy()
    j = cand["j"].to_numpy()
    k = np.minimum(j + 60, len(b) - 1)
    same = tday[k] == tday[j]
    mv = np.where(same, cand["side"].to_numpy() * (c[k] - o[j]) / atr[j], np.nan)
    mv = np.clip(mv, -3, 3)
    ok = np.isfinite(mv)
    p5 = np.full(len(y), np.nan)
    p5[ok] = walk(X[ok].reset_index(drop=True), mv[ok], month[ok].reset_index(drop=True))
    add("T5 cleaner target: 60-min signed move (model on it)", p5, mv, label="60m move")
    add("T1 model trained on trade R, judged on 60-min move", P["pred_W12"].to_numpy(), mv, label="60m move")
    add("T5 model trained on 60-min move, judged on trade R", p5, r)

    # T6 single features
    rows = []
    num = [col for col in X.columns if col not in ("family", "pool")]
    for col in num:
        v = X[col].to_numpy(dtype=float)
        a18 = ic(t, v, r, P18)[0]
        a24 = ic(t, v, r, P24)[0]
        rows.append({"feature": col, "IC 2018-23": a18, "IC 2024-26": a24})
    F = pd.DataFrame(rows)
    F["stable"] = (np.sign(F["IC 2018-23"]) == np.sign(F["IC 2024-26"])) & (F[["IC 2018-23", "IC 2024-26"]].abs().min(axis=1) > 0.01)
    F = F.reindex(F["IC 2024-26"].abs().sort_values(ascending=False).index)

    R = pd.DataFrame(out)
    pd.set_option("display.width", 220)
    txt = R.round(4).to_string(index=False) + "\n\nT6 single features (monthly IC vs trade R):\n" + F.round(4).to_string(index=False)
    (REPORTS / "mp_diag.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
