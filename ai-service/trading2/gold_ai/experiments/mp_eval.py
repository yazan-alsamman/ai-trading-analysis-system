"""Model on the pools, step 4: evaluation (plan MODEL_POOLS_PLAN.md sections 6-7).
Main rule: prediction >= 80th percentile of the training-window predictions (W12), at most 5 open at once.
Baseline that matters most: random selection with the same pass rate per month from the same candidates, same cap."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .cand_lab import load
from .mp_data import OUT, SUFFIX

MAX_OPEN = 5
MAIN = ("W12", "thr80")


def take(c: pd.DataFrame, score: np.ndarray, thr: np.ndarray, max_open: int = MAX_OPEN) -> np.ndarray:
    """Pass the threshold, then first come first served with at most max_open open at the same time."""
    ok = np.flatnonzero(score >= thr)
    ok = ok[np.argsort(c["j"].to_numpy()[ok], kind="stable")]
    j, xi = c["j"].to_numpy(), c["xi"].to_numpy()
    keep, open_x = [], []
    for i in ok:
        open_x = [x for x in open_x if x > j[i]]
        if len(open_x) < max_open:
            keep.append(i)
            open_x.append(xi[i])
    sel = np.zeros(len(c), bool)
    sel[keep] = True
    return sel


def stats(q: pd.DataFrame, days: pd.DatetimeIndex, gold: pd.Series | None = None) -> dict:
    d = q.groupby("t")["r"].sum().reindex(days, fill_value=0.0)
    traded = d[q.groupby("t").size().reindex(days, fill_value=0) > 0]
    top = traded.sort_values(ascending=False)
    eq = d.cumsum()
    out = {"trades": len(q), "per_day": len(q) / len(days), "R/trade": q["r"].mean(), "win%": 100 * (q["r"] > 0).mean(),
           "days+%": 100 * (traded > 0).mean(), "top10%": 100 * top.head(10).sum() / d.sum() if d.sum() > 0 else np.nan,
           "dSharpe": d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else np.nan, "total_R": d.sum(),
           "maxDD": (eq - eq.cummax()).min(), "buy%": 100 * (q["side"] > 0).mean(),
           "R_buy": q.loc[q["side"] > 0, "r"].mean(), "R_sell": q.loc[q["side"] < 0, "r"].mean()}
    if gold is not None:
        out["corr_gold"] = d.corr(gold.reindex(days))
    return out


def main() -> None:
    cand = pd.read_parquet(OUT / "cands.parquet")
    P = pd.read_parquet(OUT / "preds.parquet")
    cand["t"] = pd.to_datetime(cand["tday"])
    b = load()
    g = b.groupby("tday")
    gold = (g["close"].last() - g["open"].first())
    gold.index = pd.to_datetime(gold.index)
    alld = pd.DatetimeIndex(sorted(cand["t"].unique()))
    month = cand["t"].dt.to_period("M")
    windows = {"2024-01..2026-11": ("2024-01-01", "2026-12-31"), "2018-23": ("2018-01-01", "2023-12-31")}
    rows, sel_main = [], None
    rules = [(W, th) for W in ("W12", "W6", "W24") for th in ("thr80", "thr90", "zero")]
    for W, th in rules:
        p = P[f"pred_{W}"].to_numpy()
        thr = np.zeros(len(p)) if th == "zero" else P[f"{th}_{W}"].to_numpy()
        thr = np.where(np.isfinite(p), thr, np.inf)
        sel = take(cand, np.nan_to_num(p, nan=-np.inf), thr)
        if (W, th) == MAIN:
            sel_main = sel
        for wn, (a, z) in windows.items():
            dd = alld[(alld >= a) & (alld <= z)]
            q = cand[sel & (cand["t"] >= a) & (cand["t"] <= z)]
            rows.append({"rule": f"model {W} {th}", "window": wn, **stats(q, dd, gold)})
        print(W, th, "done", flush=True)
    # baselines
    for wn, (a, z) in windows.items():
        dd = alld[(alld >= a) & (alld <= z)]
        q = cand[(cand["t"] >= a) & (cand["t"] <= z)]
        rows.append({"rule": "ALL raw candidates", "window": wn, **stats(q, dd, gold)})
        q = cand[(cand["family"] == "r50_retouch") & (cand["t"] >= a) & (cand["t"] <= z)]
        rows.append({"rule": "round $50 raw only", "window": wn, **stats(q, dd, gold)})
    # random selection, same pass rate per month, same cap (50 draws)
    p = P[f"pred_{MAIN[0]}"].to_numpy()
    passed = pd.Series((p >= P[f"{MAIN[1]}_{MAIN[0]}"].to_numpy()) & np.isfinite(p)).groupby(month.to_numpy()).mean()
    rate = month.map(passed).to_numpy()
    rnd_rows = []
    for k in range(50):
        u = np.random.default_rng(100 + k).random(len(cand))
        sel = take(cand, u, 1 - np.nan_to_num(rate, nan=0.0))
        for wn, (a, z) in windows.items():
            dd = alld[(alld >= a) & (alld <= z)]
            q = cand[sel & (cand["t"] >= a) & (cand["t"] <= z)]
            rnd_rows.append({"draw": k, "window": wn, **stats(q, dd)})
    Rn = pd.DataFrame(rnd_rows)
    for wn in windows:
        x = Rn[Rn["window"] == wn]
        rows.append({"rule": "RANDOM same rate (mean of 50)", "window": wn,
                     **x.drop(columns=["draw", "window"]).mean().to_dict()})
        rows.append({"rule": "RANDOM same rate (best of 50)", "window": wn, "R/trade": x["R/trade"].max(),
                     "dSharpe": x["dSharpe"].max()})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / f"model_pools_eval{SUFFIX}.csv", index=False)
    Rn.to_csv(REPORTS / f"model_pools_random{SUFFIX}.csv", index=False)
    # main rule details
    q = cand[sel_main].copy()
    q.to_parquet(OUT / "main_trades.parquet")
    pd.set_option("display.width", 260)
    cols = ["rule", "window", "per_day", "R/trade", "win%", "days+%", "top10%", "dSharpe", "total_R", "maxDD", "buy%",
            "R_buy", "R_sell", "corr_gold"]
    print(R[cols].round(3).to_string(index=False))
    x = Rn[Rn["window"] == "2024-01..2026-11"]["R/trade"]
    mr = R[(R["rule"] == "model W12 thr80") & (R["window"] == "2024-01..2026-11")]["R/trade"].iat[0]
    print(f"\nmain rule 2024-26 R/trade {mr:.4f} vs random draws: mean {x.mean():.4f}, sd {x.std():.4f}, "
          f"share of random draws >= model {(x >= mr).mean():.2f}")
    q["y"] = q["t"].dt.year
    print("\nmain rule by year:\n", q.groupby("y")["r"].agg(["size", "mean", "sum"]).round(3).to_string())
    q24 = q[q["t"] >= "2024-01-01"]
    print("\nmain rule 2024-26 by pool:\n", q24.groupby("pool")["r"].agg(["size", "mean", "sum"]).round(3).to_string())
    print("\nmain rule 2024-26 by family (top/bottom):")
    f = q24.groupby("family")["r"].agg(["size", "mean", "sum"]).sort_values("sum")
    print(f.round(3).to_string())
    mm = q24.groupby(q24["t"].dt.to_period("M"))["r"].sum()
    print("\nmonths positive 2024-26:", int((mm > 0).sum()), "of", len(mm))


if __name__ == "__main__":
    main()
