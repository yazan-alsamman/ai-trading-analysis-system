"""Owner question 2026-12-12: what if we add only min_since_ext_against, or keep only the strongest features?

Pools v1 candidates/label, v1 + setup features, LightGBM settings of the pools model, 1 seed, monthly walk-forward W12.
Judged on 2024-01..2026-11 only (owner: focus on the current market). Measures: monthly Spearman IC vs net R,
mean R of each month's top 20% by prediction (no position cap) and its lift over all candidates.

Arms
  v1                          the current model's features
  v1 + min_since_ext_against  the one setup feature that looked strong in 2024-26 (chosen by looking -> optimistic)
  feature alone               LightGBM on that single feature
  honest top-k (k = 3, 5, 10) each month: rank all numeric features by |IC| on the training window only
                              (past 12 months), keep the top k, train on them
  hindsight top-k (k = 3, 5, 10) top k by |IC| over 2024-26 itself (uses the answer; shows what hindsight looks like)
Run: python -m gold_ai.experiments.mp_featsel -> reports/mp_featsel.txt
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..settings import PKG, REPORTS
from .mp_diag import ic
from .mp_train import PARAMS

SRC = PKG / "datasets" / "model_pools"
W = 12
P24 = ("2024-01-01", "2026-12-31")
FEAT = "min_since_ext_against"


def walk(X: pd.DataFrame, y: np.ndarray, r: np.ndarray, month: pd.Series, k: int | None = None,
         log: list | None = None) -> np.ndarray:
    pred = np.full(len(y), np.nan)
    for M in pd.period_range("2023-01", month.max(), freq="M"):
        tr = ((month >= M - W) & (month < M)).to_numpy()
        te = (month == M).to_numpy()
        if tr.sum() < 2000 or not te.any():
            continue
        cols = list(X.columns)
        if k is not None:
            rk = X[tr].rank(pct=True)
            ics = rk.corrwith(pd.Series(r[tr], index=rk.index).rank(pct=True)).abs()
            cols = list(ics.sort_values(ascending=False).index[:k])
            if log is not None:
                log.append((str(M), cols))
        mdl = lgb.LGBMRegressor(random_state=1, **PARAMS).fit(X.loc[tr, cols], y[tr])
        pred[te] = mdl.predict(X.loc[te, cols])
    return pred


def top20(t: pd.Series, p: np.ndarray, r: np.ndarray) -> tuple[float, float, float]:
    d = pd.DataFrame({"t": t, "p": p, "r": r})
    d = d[(d["t"] >= P24[0]) & np.isfinite(d["p"])]
    mo = d["t"].dt.to_period("M")
    q = d.groupby(mo)["p"].transform(lambda x: x >= x.quantile(0.8))
    sel = d[q]
    by_m = sel.groupby(mo[q])["r"].mean()
    return sel["r"].mean(), (by_m > 0).mean(), sel.groupby(sel["t"].dt.year)["r"].mean().round(3).to_dict()


def main() -> None:
    cand = pd.read_parquet(SRC / "cands.parquet")
    X1 = pd.read_parquet(SRC / "features.parquet")
    S = pd.read_parquet(PKG / "datasets" / "model_pools_v2" / "setup.parquet").replace([np.inf, -np.inf], np.nan)
    for c in ("family", "pool"):
        X1[c] = X1[c].astype("category")
    num = pd.concat([X1.drop(columns=["family", "pool"]), S], axis=1).astype(np.float32)
    t = pd.to_datetime(cand["tday"])
    month = t.dt.to_period("M")
    y, r = cand["label"].to_numpy(), cand["r"].to_numpy()
    base = r[(t >= P24[0]).to_numpy()].mean()

    # hindsight ranking: monthly IC over 2024-26
    h = []
    for col in num.columns:
        h.append((col, abs(ic(t, num[col].to_numpy(dtype=float), r, P24)[0])))
    hind = [c for c, _ in sorted(h, key=lambda x: -x[1])]

    arms = {"v1 (current model)": (X1, None),
            f"v1 + {FEAT}": (pd.concat([X1, S[[FEAT]]], axis=1), None),
            f"{FEAT} alone": (S[[FEAT]], None)}
    for k in (3, 5, 10):
        arms[f"honest top-{k} (chosen on past 12 months each month)"] = (num, k)
    for k in (3, 5, 10):
        arms[f"hindsight top-{k} (chosen on 2024-26 itself)"] = (num[hind[:k]], None)

    rows, picks = [], []
    for nm, (XX, k) in arms.items():
        lg = [] if k == 5 else None
        p = walk(XX, y, r, month, k=k, log=lg)
        if lg:
            picks = lg
        a, pos, _ = ic(t, p, r, P24)
        m20, mpos, yr = top20(t, p, r)
        rows.append({"arm": nm, "IC": a, "IC>0 months": pos, "top20% R/trade": m20, "lift vs all": m20 - base,
                     "top20 months>0": mpos, "by year": yr})
        print(rows[-1], flush=True)

    # how the single feature's own IC moved, rolling 12 months (what a live trader would have seen)
    d = pd.DataFrame({"m": month, "v": S[FEAT].to_numpy(), "r": r})
    mic = d.groupby("m").apply(lambda g: g["v"].corr(g["r"], method="spearman"), include_groups=False)
    roll = mic.rolling(12).mean()
    R = pd.DataFrame(rows)
    pd.set_option("display.width", 260)
    pk = pd.Series([c for _, cs in picks for c in cs]).value_counts()
    txt = "\n".join([f"all candidates 2024-26 mean R: {base:.4f}", "", R.round(4).to_string(index=False), "",
                     f"hindsight top-10 by |IC| 2024-26: {hind[:10]}", "",
                     f"honest top-5: how often each feature was picked (of {len(picks)} months):", pk.to_string(), "",
                     f"{FEAT}: monthly IC, rolling 12-month mean (what was visible at each month end):",
                     roll["2022-01":].round(3).to_string()])
    (REPORTS / "mp_featsel.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
