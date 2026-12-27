"""Plan MODEL_POOLS_PLAN_v2.md: v1 + setup features. Build + leakage test, train W12 with 3 seed sets, evaluate."""
from __future__ import annotations

import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .cand_lab import load
from .mp_data import OUT
from .mp_eval import stats, take
from .mp_setup import setup_context, setup_features
from .mp_train import PARAMS
from .zones_build import wilder_atr_h1

PLAN = PKG / "plans" / "MODEL_POOLS_PLAN_v2.md"
SEED_SETS = [(1, 2, 3), (11, 12, 13), (21, 22, 23)]
OUT2 = OUT.parent / "model_pools_v2"


def build() -> None:
    b = load()
    cand = pd.read_parquet(OUT / "cands.parquet")
    S = setup_features(setup_context(b), cand["m"].to_numpy(), cand["side"].to_numpy())
    OUT2.mkdir(parents=True, exist_ok=True)
    S.to_parquet(OUT2 / "setup.parquet")
    print(S.describe().T[["mean", "std", "min", "max"]].round(3).to_string())
    print("missing:", S.isna().mean().round(3)[S.isna().mean() > 0].to_dict())
    # cut test
    k = b.index.searchsorted(pd.Timestamp("2025-03-14 12:00", tz="UTC"))
    bc = b.iloc[:k].copy()
    bc["atr"] = wilder_atr_h1(bc).reindex(bc.index, method="ffill").to_numpy()
    sel = cand[(cand["m"] < k - 1) & (cand["m"] > k - 1440 * 30)]
    x1 = S.loc[sel.index].reset_index(drop=True)
    x2 = setup_features(setup_context(bc), sel["m"].to_numpy(), sel["side"].to_numpy())
    diff = (x1 - x2).abs().max()
    bad = diff[diff > 1e-9]
    print("cut test:", len(sel), "candidates | changed:", dict(bad.round(6)) if len(bad) else "none")
    assert not len(bad), "LEAK"


def train_eval() -> None:
    sha = verify(PLAN)
    log_run("MODEL_POOLS_V2", "started", plan=sha[:12])
    cand = pd.read_parquet(OUT / "cands.parquet")
    cand["t"] = pd.to_datetime(cand["tday"])
    X1 = pd.read_parquet(OUT / "features.parquet")
    for k in ("family", "pool"):
        X1[k] = X1[k].astype("category")
    X = pd.concat([X1, pd.read_parquet(OUT2 / "setup.parquet")], axis=1)
    month = cand["t"].dt.to_period("M")
    y = cand["label"].to_numpy()
    alld = pd.DatetimeIndex(sorted(cand["t"].unique()))
    win = {"2024-26": ("2024-01-01", "2026-12-31"), "2018-23": ("2018-01-01", "2023-12-31")}
    rows, imp = [], []
    for arm, XX in (("v1", X1), ("v2", X)):
        for seeds in SEED_SETS:
            if arm == "v1" and seeds == SEED_SETS[0]:
                P = pd.read_parquet(OUT / "preds.parquet")
                pred, thr = P["pred_W12"].to_numpy(), P["thr80_W12"].to_numpy()
            else:
                pred = np.full(len(cand), np.nan); thr = np.full(len(cand), np.nan)
                for M in pd.period_range("2017-07", month.max(), freq="M"):
                    tr = ((month >= M - 12) & (month < M)).to_numpy(); te = (month == M).to_numpy()
                    if tr.sum() < 2000 or not te.any():
                        continue
                    pt, pr = np.zeros(te.sum()), np.zeros(tr.sum())
                    for sd in seeds:
                        mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(XX[tr], y[tr])
                        pt += mdl.predict(XX[te]) / 3; pr += mdl.predict(XX[tr]) / 3
                        if arm == "v2" and M.month == 1:
                            imp.append(pd.Series(mdl.booster_.feature_importance("gain"), index=XX.columns))
                    pred[te], thr[te] = pt, np.quantile(pr, 0.8)
            t_ = np.where(np.isfinite(pred), thr, np.inf)
            sel = take(cand, np.nan_to_num(pred, nan=-np.inf), t_)
            passed = pd.Series((pred >= t_) & np.isfinite(pred)).groupby(month.to_numpy()).mean()
            rate = np.nan_to_num(month.map(passed).to_numpy().astype(float), nan=0.0)
            rnd = [take(cand, np.random.default_rng(100 + k).random(len(cand)), 1 - rate) for k in range(20)]
            for wn, (a, z) in win.items():
                w = ((cand["t"] >= a) & (cand["t"] <= z)).to_numpy()
                dd = alld[(alld >= a) & (alld <= z)]
                st = stats(cand[sel & w], dd)
                rr = [cand[r & w]["r"].mean() for r in rnd]
                q = cand[sel & w]
                yr = q.groupby(q["t"].dt.year)["r"].mean().round(3).to_dict()
                pool = q.groupby("pool")["r"].mean().round(3).to_dict()
                rows.append({"arm": arm, "seeds": seeds[0], "window": wn, **st, "R_random": np.mean(rr),
                             "lift": st["R/trade"] - np.mean(rr), "beat_all_random": float(np.mean([st["R/trade"] > x for x in rr])),
                             "by_year": yr, "by_pool": pool})
            print(arm, seeds, "done", flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "model_pools_v2.csv", index=False)
    pd.set_option("display.width", 250)
    print(R[["arm", "seeds", "window", "per_day", "R/trade", "R_random", "lift", "beat_all_random", "days+%", "top10%",
             "dSharpe", "total_R", "buy%", "R_buy", "R_sell"]].round(3).to_string(index=False))
    for _, r in R[R["window"] == "2024-26"].iterrows():
        print(r["arm"], r["seeds"], r["by_year"], r["by_pool"])
    I = pd.concat(imp, axis=1).mean(axis=1)
    I = (I / I.sum() * 100).sort_values(ascending=False)
    I.round(2).to_csv(REPORTS / "model_pools_v2_importance.csv")
    print("\nimportance % (top 20):\n", I.head(20).round(2).to_string())
    new = [c for c in X.columns if c not in X1.columns]
    print("share of importance from new setup features: %.1f%%" % I[new].sum())
    log_run("MODEL_POOLS_V2", "finished", plan=sha[:12])


if __name__ == "__main__":
    build() if sys.argv[1:] == ["build"] else train_eval()
