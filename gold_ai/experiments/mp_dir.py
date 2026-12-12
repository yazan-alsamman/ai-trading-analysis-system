"""Plan MODEL_POOLS_DIR_PLAN.md: freedom to learn direction on the v1 candidates (arms M, D, R) vs a trend rule T."""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .mp_data import OUT
from .mp_eval import stats, take
from .mp_train import PARAMS

PLAN = PKG / "plans" / "MODEL_POOLS_DIR_PLAN.md"
SEEDS = (1, 2, 3)
SIGNED = ["vwap_signed", "slope_h1", "slope_h4", "slope_d1", "ret15", "ret60", "ret240", "ret_day"]
PAIRS = [("day_ahead", "day_behind"), ("pd_ahead", "pd_behind"), ("r50_ahead", "r50_behind")]


def raw_features(X: pd.DataFrame, side: np.ndarray) -> pd.DataFrame:
    R = X.copy()
    buy = side > 0
    for c in SIGNED:
        R[c] = X[c] * side
    for a, b in PAIRS:
        base = a.split("_")[0]
        R[f"{base}_to_top"] = np.where(buy, X[a], X[b])
        R[f"{base}_to_bottom"] = np.where(buy, X[b], X[a])
        R = R.drop(columns=[a, b])
    R["side"] = side
    return R


def walk(X, y, month):
    pred = np.full(len(y), np.nan); thr = np.full(len(y), np.nan)
    for M in pd.period_range("2017-07", month.max(), freq="M"):
        tr = ((month >= M - 12) & (month < M)).to_numpy(); te = (month == M).to_numpy()
        if tr.sum() < 2000 or not te.any():
            continue
        pt, pr = np.zeros(te.sum()), np.zeros(tr.sum())
        for sd in SEEDS:
            mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(X[tr], y[tr])
            pt += mdl.predict(X[te]) / 3; pr += mdl.predict(X[tr]) / 3
        pred[te], thr[te] = pt, np.quantile(pr, 0.8)
    return pred, thr


def main() -> None:
    sha = verify(PLAN)
    log_run("MODEL_POOLS_DIR", "started", plan=sha[:12])
    cand = pd.read_parquet(OUT / "cands.parquet")
    cand["t"] = pd.to_datetime(cand["tday"])
    X = pd.read_parquet(OUT / "features.parquet")
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    side = cand["side"].to_numpy().astype(float)
    month = cand["t"].dt.to_period("M")
    y = cand["label"].to_numpy()
    alld = pd.DatetimeIndex(sorted(cand["t"].unique()))
    P = pd.read_parquet(OUT / "preds.parquet")
    arms = {"M": (P["pred_W12"].to_numpy(), P["thr80_W12"].to_numpy())}
    arms["D"] = walk(X.assign(side=side), y, month); print("D done", flush=True)
    arms["R"] = walk(raw_features(X, side), y, month); print("R done", flush=True)
    win = {"2024-26": ("2024-01-01", "2026-12-31"), "2018-23": ("2018-01-01", "2023-12-31")}
    rows, sels = [], {}
    for name, (p, t) in arms.items():
        t_ = np.where(np.isfinite(p), t, np.inf)
        sels[name] = take(cand, np.nan_to_num(p, nan=-np.inf), t_)
    # T: with the daily trend (slope_d1 signed > 0), random at M's monthly rate, same cap
    pM, tM = arms["M"]
    rate = pd.Series((pM >= tM) & np.isfinite(pM)).groupby(month.to_numpy()).mean()
    trend_ok = (X["slope_d1"].to_numpy() > 0)
    share = pd.Series(trend_ok).groupby(month.to_numpy()).mean()
    r_in = np.nan_to_num((month.map(rate) / month.map(share)).to_numpy().astype(float), nan=0.0).clip(0, 1)
    T_draws = []
    for k in range(20):
        u = np.random.default_rng(300 + k).random(len(cand))
        u[~trend_ok] = -1.0
        T_draws.append(take(cand, u, 1 - r_in))
    for wn, (a, z) in win.items():
        w = ((cand["t"] >= a) & (cand["t"] <= z)).to_numpy()
        dd = alld[(alld >= a) & (alld <= z)]
        for name, sel in sels.items():
            q = cand[sel & w]
            rows.append({"arm": name, "window": wn, **stats(q, dd),
                         "by_year": q.groupby(q["t"].dt.year)["r"].mean().round(3).to_dict(),
                         "buy%_by_year": (100 * q.groupby(q["t"].dt.year)["side"].apply(lambda s: (s > 0).mean())).round(0).to_dict()})
        tt = pd.DataFrame([stats(cand[s & w], dd) for s in T_draws])
        rows.append({"arm": "T trend rule + random (mean 20)", "window": wn, **tt.mean().to_dict(),
                     "by_year": pd.concat([cand[s & w] for s in T_draws]).pipe(lambda q: q.groupby(q["t"].dt.year)["r"].mean().round(3).to_dict())})
        q = cand[trend_ok & w]
        rows.append({"arm": "T all with-trend candidates raw", "window": wn, **stats(q, dd),
                     "by_year": q.groupby(q["t"].dt.year)["r"].mean().round(3).to_dict()})
    Rr = pd.DataFrame(rows)
    Rr.to_csv(REPORTS / "model_pools_dir.csv", index=False)
    pd.set_option("display.width", 260)
    print(Rr[["arm", "window", "per_day", "R/trade", "days+%", "top10%", "dSharpe", "total_R", "maxDD", "buy%", "R_buy", "R_sell"]].round(3).to_string(index=False))
    for _, r in Rr.iterrows():
        print(r["arm"], r["window"], r["by_year"], r.get("buy%_by_year", ""))
    log_run("MODEL_POOLS_DIR", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
