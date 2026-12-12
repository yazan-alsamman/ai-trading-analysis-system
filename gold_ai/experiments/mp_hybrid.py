"""Plan MODEL_POOLS_HYBRID_PLAN.md: v1 candidates, no target with the daily trend, partial target against it."""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .mp_data import CLIP, OUT
from .mp_eval import stats, take
from .mp_features import recent_perf
from .mp_train import PARAMS

PLAN = PKG / "plans" / "MODEL_POOLS_HYBRID_PLAN.md"
SEEDS = (1, 2, 3)
WINDOWS = {"2024-26": ("2024-01-01", "2026-12-31"), "2018-23": ("2018-01-01", "2023-12-31")}


def main() -> None:
    sha = verify(PLAN)
    log_run("MODEL_POOLS_HYBRID", "started", plan=sha[:12])
    c = pd.read_parquet(OUT / "cands.parquet")
    c["t"] = pd.to_datetime(c["tday"])
    N = pd.read_parquet(OUT / "preds_notarget.parquet")
    P = pd.read_parquet(OUT / "preds.parquet")
    X = pd.read_parquet(OUT / "features.parquet")
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    wt = (X["slope_d1"].to_numpy() > 0)

    nt = c.copy()
    nt["r"], nt["xi"] = N["r"].to_numpy(), N["xi"].to_numpy()
    hy = c.copy()
    hy["r"] = np.where(wt, nt["r"], c["r"])
    hy["xi"] = np.where(wt, nt["xi"], c["xi"])
    hy["label"] = hy["r"].clip(*CLIP)
    print("with-trend share", round(wt.mean(), 3), "| hybrid raw R 2024+", round(hy.loc[hy.t >= "2024-01-01", "r"].mean(), 4), flush=True)

    Xh = X.copy()
    Xh["fam_recent20"] = recent_perf(hy, "family", 20)
    Xh["pool_recent50"] = recent_perf(hy, "pool", 50)
    month = hy["t"].dt.to_period("M")
    y = hy["label"].to_numpy()
    pred, thr = np.full(len(hy), np.nan), np.full(len(hy), np.nan)
    for M in pd.period_range("2017-07", month.max(), freq="M"):
        tr = ((month >= M - 12) & (month < M)).to_numpy()
        te = (month == M).to_numpy()
        if tr.sum() < 2000 or not te.any():
            continue
        pt, pr = np.zeros(te.sum()), np.zeros(tr.sum())
        for sd in SEEDS:
            mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(Xh[tr], y[tr])
            pt += mdl.predict(Xh[te]) / 3
            pr += mdl.predict(Xh[tr]) / 3
        pred[te], thr[te] = pt, np.quantile(pr, 0.8)
    print("trained", flush=True)
    pd.DataFrame({"pred": pred, "thr": thr, "r": hy["r"], "xi": hy["xi"]}).to_parquet(OUT / "preds_hybrid.parquet")

    ok = np.isfinite(pred)
    sel_hy = take(hy, np.nan_to_num(pred, nan=-np.inf), np.where(ok, thr, np.inf))
    pn = N["pred"].to_numpy()
    sel_nt = take(nt, np.nan_to_num(pn, nan=-np.inf), np.where(np.isfinite(pn), N["thr"], np.inf))
    pv = P["pred_W12"].to_numpy()
    sel_v1 = take(c, np.nan_to_num(pv, nan=-np.inf), np.where(np.isfinite(pv), P["thr80_W12"], np.inf))
    # arm 2: the no-target picks with the hybrid outcome; arm 3: the no-target picks with the trend only
    rate = pd.Series((pred >= thr) & ok).groupby(month.to_numpy()).mean()
    rr = np.nan_to_num(month.map(rate).to_numpy().astype(float), nan=0.0)
    rnd = [take(hy, np.random.default_rng(300 + k).random(len(hy)), 1 - rr) for k in range(50)]

    alld = pd.DatetimeIndex(sorted(hy["t"].unique()))
    rows = []
    for wn, (a, z) in WINDOWS.items():
        w = ((hy["t"] >= a) & (hy["t"] <= z)).to_numpy()
        dd = alld[(alld >= a) & (alld <= z)]
        arms = (("1 HYBRID model (main)", hy, sel_hy), ("2 no-target picks, hybrid exit", hy, sel_nt),
                ("3 no-target picks, with trend only", nt, sel_nt & wt), ("REF no-target model", nt, sel_nt),
                ("REF v1 partial target", c, sel_v1), ("ALL raw hybrid", hy, np.ones(len(hy), bool)))
        for name, df, sel in arms:
            q = df[sel & w]
            rows.append({"arm": name, "window": wn, **stats(q, dd),
                         "by_year": q.groupby(q["t"].dt.year)["r"].mean().round(3).to_dict()})
        rs = pd.DataFrame([stats(hy[s & w], dd) for s in rnd])
        main_r, main_s = rows[-6]["R/trade"], rows[-6]["dSharpe"]
        rows.append({"arm": "RANDOM hybrid (mean 50)", "window": wn, **rs.mean().to_dict(),
                     "share_random_R_>=_main": float((rs["R/trade"] >= main_r).mean()),
                     "share_random_Sharpe_>=_main": float((rs["dSharpe"] >= main_s).mean())})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "model_pools_hybrid.csv", index=False)
    cols = ["arm", "window", "per_day", "R/trade", "win%", "days+%", "top10%", "dSharpe", "total_R", "maxDD", "R_buy",
            "R_sell", "share_random_R_>=_main", "share_random_Sharpe_>=_main"]
    pd.set_option("display.width", 260)
    txt = R[[k for k in cols if k in R]].round(3).to_string(index=False) + "\n\n" + \
        "\n".join(f"{r['arm']} {r['window']} {r.get('by_year')}" for _, r in R.iterrows() if isinstance(r.get("by_year"), dict))
    (REPORTS / "model_pools_hybrid_log.txt").write_text(txt, encoding="utf-8")
    print(txt)
    log_run("MODEL_POOLS_HYBRID", "ok", plan=sha[:12])


if __name__ == "__main__":
    main()
