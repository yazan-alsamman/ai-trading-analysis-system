"""Plan MODEL_POOLS_NOTARGET_PLAN.md: v1 candidates with the no-target exit (same banded 1.25 ATR stop, hold to flat)."""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from .cand_lab import load
from .mp_data import CLIP, OUT
from .mp_eval import stats, take
from .mp_features import recent_perf
from .mp_train import PARAMS
from .exit_lab import sim_dyn

PLAN = PKG / "plans" / "MODEL_POOLS_NOTARGET_PLAN.md"
SEEDS = (1, 2, 3)


def main() -> None:
    sha = verify(PLAN)
    log_run("MODEL_POOLS_NOTARGET", "started", plan=sha[:12])
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = load()
    cand = pd.read_parquet(OUT / "cands.parquet")
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    r, why, mfe, xi = sim_dyn(o, h, l, b["spread_px"].to_numpy(np.float64), b.index.as_unit("ns").asi8,
                              b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy(), cand["j"].to_numpy().astype(np.int64),
                              cand["side"].to_numpy().astype(np.int64), cand["risk"].to_numpy().astype(np.float64),
                              np.full(len(cand), np.nan), 0, comm)
    nt = cand.copy()
    nt["r"], nt["why"], nt["mfe"], nt["xi"] = r, why, mfe, xi
    nt["label"] = nt["r"].clip(*CLIP)
    print("no-target sim: missing", int(np.isnan(r).sum()), "| reasons", pd.Series(why).value_counts().to_dict())
    nt["t"] = pd.to_datetime(nt["tday"]); cand["t"] = nt["t"]
    X = pd.read_parquet(OUT / "features.parquet")
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    X["fam_recent20"] = recent_perf(nt, "family", 20)
    X["pool_recent50"] = recent_perf(nt, "pool", 50)
    month = nt["t"].dt.to_period("M")
    y = nt["label"].to_numpy()
    pred = np.full(len(nt), np.nan); thr = np.full(len(nt), np.nan)
    for M in pd.period_range("2017-07", month.max(), freq="M"):
        tr = ((month >= M - 12) & (month < M)).to_numpy(); te = (month == M).to_numpy()
        if tr.sum() < 2000 or not te.any():
            continue
        pt, pr = np.zeros(te.sum()), np.zeros(tr.sum())
        for sd in SEEDS:
            mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(X[tr], y[tr])
            pt += mdl.predict(X[te]) / 3; pr += mdl.predict(X[tr]) / 3
        pred[te], thr[te] = pt, np.quantile(pr, 0.8)
    print("trained", flush=True)
    pd.DataFrame({"pred": pred, "thr": thr, "r": nt["r"], "xi": nt["xi"]}).to_parquet(OUT / "preds_notarget.parquet")
    t_ = np.where(np.isfinite(pred), thr, np.inf)
    sel_nt = take(nt, np.nan_to_num(pred, nan=-np.inf), t_)
    P = pd.read_parquet(OUT / "preds.parquet")
    pv, tv = P["pred_W12"].to_numpy(), P["thr80_W12"].to_numpy()
    sel_v1 = take(cand, np.nan_to_num(pv, nan=-np.inf), np.where(np.isfinite(pv), tv, np.inf))
    rate = pd.Series((pred >= t_) & np.isfinite(pred)).groupby(month.to_numpy()).mean()
    rr = np.nan_to_num(month.map(rate).to_numpy().astype(float), nan=0.0)
    rnd = [take(nt, np.random.default_rng(100 + k).random(len(nt)), 1 - rr) for k in range(50)]
    alld = pd.DatetimeIndex(sorted(nt["t"].unique()))
    rows = []
    for wn, (a, z) in {"2024-26": ("2024-01-01", "2026-12-31"), "2018-23": ("2018-01-01", "2023-12-31")}.items():
        w = ((nt["t"] >= a) & (nt["t"] <= z)).to_numpy()
        dd = alld[(alld >= a) & (alld <= z)]
        for name, df, sel in (("v1 partial target (ref)", cand, sel_v1), ("MODEL no target", nt, sel_nt),
                              ("ALL raw no target", nt, np.ones(len(nt), bool))):
            q = df[sel & w]
            rows.append({"arm": name, "window": wn, **stats(q, dd),
                         "by_year": q.groupby(q["t"].dt.year)["r"].mean().round(3).to_dict()})
        rs = pd.DataFrame([stats(nt[s & w], dd) for s in rnd])
        rows.append({"arm": "RANDOM no target (mean 50)", "window": wn, **rs.mean().to_dict(), "R_sd": rs["R/trade"].std(),
                     "share_random_>=_model": float((rs["R/trade"] >= rows[-2]["R/trade"]).mean()),
                     "share_random_Sharpe_>=_model": float((rs["dSharpe"] >= rows[-2]["dSharpe"]).mean())})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "model_pools_notarget.csv", index=False)
    pd.set_option("display.width", 260)
    print(R[["arm", "window", "per_day", "R/trade", "win%", "days+%", "top10%", "dSharpe", "total_R", "maxDD", "buy%",
             "R_buy", "R_sell", "share_random_>=_model", "share_random_Sharpe_>=_model"]].round(3).to_string(index=False))
    for _, x in R.iterrows():
        print(x["arm"], x["window"], x["by_year"])
    log_run("MODEL_POOLS_NOTARGET", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
