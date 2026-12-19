"""Book test (owner request 2026-12-12): round $50 retouch traded raw + a model used only as a filter on X6.

Why: in the pools model the within-family ranking (IC) was ~0 or negative for the families that already have an
edge (their rule already uses trend/volatility), and small but positive only inside X6 (silver gap, yen/S&P haven,
tsmom, M15 impulse). Choosing X6 came from looking at that result, so this is a check, not a clean trial.

Same candidates, features, label and exit as model_pools v1 (datasets/model_pools). Monthly walk-forward, W12,
same LightGBM settings and 3 seeds as mp_train; the model is trained on X6 rows only; take a trade when the
prediction >= 80th percentile of its own training-window predictions. At most 5 open at once over the whole book.
Baselines: round $50 raw alone; X6 raw; X6 random with the same monthly pass rate (50 draws); the all-family model
(existing preds) on X6.
Run: python -m gold_ai.experiments.mp_x6  -> reports/mp_x6.csv, reports/mp_x6.txt
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..settings import PKG, REPORTS
from .mp_eval import stats, take
from .mp_train import PARAMS, SEEDS

SRC = PKG / "datasets" / "model_pools"
W = 12
WINDOWS = {"2024-01..2026-11": ("2024-01-01", "2026-12-31"), "2018-23": ("2018-01-01", "2023-12-31")}


def main() -> None:
    cand = pd.read_parquet(SRC / "cands.parquet")
    X = pd.read_parquet(SRC / "features.parquet")
    P = pd.read_parquet(SRC / "preds.parquet")
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    cand["t"] = pd.to_datetime(cand["tday"])
    month = cand["t"].dt.to_period("M")
    x6 = (cand["pool"] == "X6").to_numpy()
    r50 = (cand["family"] == "r50_retouch").to_numpy()
    y = cand["label"].to_numpy()

    # X6-only monthly model
    pred = np.full(len(cand), np.nan)
    thr = np.full(len(cand), np.nan)
    for M in pd.period_range("2017-07", month.max(), freq="M"):
        tr = x6 & ((month >= M - W) & (month < M)).to_numpy()
        te = x6 & (month == M).to_numpy()
        if tr.sum() < 1000 or not te.any():
            continue
        p_te, p_tr = np.zeros(te.sum()), np.zeros(tr.sum())
        for sd in SEEDS:
            mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(X[tr], y[tr])
            p_te += mdl.predict(X[te]) / len(SEEDS)
            p_tr += mdl.predict(X[tr]) / len(SEEDS)
        pred[te], thr[te] = p_te, np.quantile(p_tr, 0.8)
    pass_x6 = x6 & np.isfinite(pred) & (pred >= thr)
    pass_all = x6 & np.isfinite(P["pred_W12"].to_numpy()) & (P["pred_W12"].to_numpy() >= P["thr80_W12"].to_numpy())
    scored = x6 & np.isfinite(pred)

    alld = pd.DatetimeIndex(sorted(cand["t"].unique()))
    one = np.ones(len(cand))
    rows = []

    def book(name: str, mask: np.ndarray) -> None:
        sel = take(cand, np.where(mask, 1.0, -1.0), np.zeros(len(cand)))
        for wn, (a, z) in WINDOWS.items():
            dd = alld[(alld >= a) & (alld <= z)]
            q = cand[sel & (cand["t"] >= a) & (cand["t"] <= z)]
            rows.append({"book": name, "window": wn, **stats(q, dd)})
        if name.startswith("BOOK r50 + X6 model"):
            q = cand[sel & (cand["t"] >= "2024-01-01")]
            yr = q.groupby(q["t"].dt.year)["r"].agg(["size", "mean", "sum"])
            part = q.groupby(np.where(q["family"] == "r50_retouch", "r50", "X6"))["r"].agg(["size", "mean", "sum"])
            lines.append(f"{name}: by year (2024-26)\n{yr.round(3).to_string()}\nby part\n{part.round(3).to_string()}\n")

    lines: list[str] = []
    book("r50 raw only", r50)
    book("X6 raw (all)", x6 & scored)
    book("X6 model (X6-only)", pass_x6)
    book("X6 model (all-family preds)", pass_all)
    book("BOOK r50 + X6 raw", r50 | (x6 & scored))
    book("BOOK r50 + X6 model (X6-only)", r50 | pass_x6)
    book("BOOK r50 + X6 model (all-family preds)", r50 | pass_all)

    # random X6 picks at the X6-only model's monthly pass rate (50 draws), alone and in the book
    rate = pd.Series(pass_x6[scored]).groupby(month[scored].to_numpy()).mean()
    rr = month.map(rate).to_numpy(dtype=float)
    rnd = []
    for k in range(50):
        u = np.random.default_rng(500 + k).random(len(cand))
        pick = scored & (u < np.nan_to_num(rr))
        for nm, m in (("X6 random", pick), ("BOOK r50 + X6 random", r50 | pick)):
            sel = take(cand, np.where(m, 1.0, -1.0), np.zeros(len(cand)))
            for wn, (a, z) in WINDOWS.items():
                dd = alld[(alld >= a) & (alld <= z)]
                rnd.append({"book": nm, "draw": k, "window": wn,
                            **stats(cand[sel & (cand["t"] >= a) & (cand["t"] <= z)], dd)})
    Rn = pd.DataFrame(rnd)
    for (nm, wn), g in Rn.groupby(["book", "window"]):
        rows.append({"book": f"{nm} (mean of 50)", "window": wn, **g.drop(columns=["book", "draw", "window"]).mean()})
        rows.append({"book": f"{nm} (best of 50)", "window": wn, "R/trade": g["R/trade"].max(), "dSharpe": g["dSharpe"].max()})
    R = pd.DataFrame(rows)

    # within-X6 ranking quality, by quarter
    s = cand[scored].assign(p=pred[scored])
    s = s[s["t"] >= "2024-01-01"]
    ic = s.groupby(s["t"].dt.to_period("Q")).apply(lambda q: q["p"].corr(q["r"], method="spearman"), include_groups=False)
    m24 = R[(R["window"] == "2024-01..2026-11")]
    xm = m24[m24["book"] == "X6 model (X6-only)"]["R/trade"].iat[0]
    xr = Rn[(Rn["book"] == "X6 random") & (Rn["window"] == "2024-01..2026-11")]["R/trade"]
    bm = m24[m24["book"] == "BOOK r50 + X6 model (X6-only)"]["dSharpe"].iat[0]
    br = Rn[(Rn["book"] == "BOOK r50 + X6 random") & (Rn["window"] == "2024-01..2026-11")]["dSharpe"]
    pd.set_option("display.width", 250)
    cols = ["book", "window", "per_day", "R/trade", "win%", "days+%", "top10%", "dSharpe", "total_R", "maxDD", "buy%",
            "R_buy", "R_sell"]
    txt = "\n".join([R[cols].round(3).to_string(index=False), "",
                     f"X6-only model 2024-26: R/trade {xm:.4f}; random draws mean {xr.mean():.4f} sd {xr.std():.4f}, "
                     f"share >= model {(xr >= xm).mean():.2f}",
                     f"BOOK dSharpe 2024-26: {bm:.3f}; random-X6 books mean {br.mean():.3f}, share >= model {(br >= bm).mean():.2f}",
                     f"within-X6 Spearman IC by quarter 2024-26: mean {ic.mean():.4f}, positive {int((ic > 0).sum())}/{len(ic)}",
                     ""] + lines)
    R.to_csv(REPORTS / "mp_x6.csv", index=False)
    (REPORTS / "mp_x6.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
