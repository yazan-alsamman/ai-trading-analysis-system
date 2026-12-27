"""Which entry-time features separate the trades that run far (BOOK5 + TRIAD trades)?
Descriptive only. Features at the decision minute (entry bar - 1). Two windows: A 2019-23, B 2025-07..2026-11.
Measures: (1) within-day rank correlation feature vs R, (2) the same inside each engine and day, (3) AUC runner (R>=2) vs rest."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .book_triad import END
from .cand_lab import load
from .mp_features import market_context, market_features
from .mp_setup import setup_context, setup_features
from .trend_filter import trades

WIN = {"A": ("2019-01-01", "2023-12-31"), "B": ("2025-07-01", END)}


def auc(x, y):
    k = np.isfinite(x)
    x, y = x[k], y[k]
    if y.sum() == 0 or (~y).sum() == 0:
        return np.nan
    r = pd.Series(x).rank().to_numpy()
    return (r[y].sum() - y.sum() * (y.sum() + 1) / 2) / (y.sum() * (~y).sum())


def crank(v: pd.Series, keys) -> pd.Series:
    """Rank within group, centred (mean 0); groups with < 3 non-missing values -> NaN."""
    g = v.groupby(keys)
    n = g.transform("count")
    r = (g.rank() - 0.5) / n - 0.5
    return r.where(n >= 3)


def main() -> None:
    b = load(); T = trades(b)
    q = pd.concat([T[n].assign(eng=n) for n in T], ignore_index=True)
    q = q[(q["pos"] >= 1)].reset_index(drop=True)
    m, s = q["pos"].to_numpy() - 1, q["side"].to_numpy()
    X = pd.concat([market_features(market_context(b), m, s), setup_features(setup_context(b), m, s)], axis=1)
    X["buy"] = (s == 1).astype(float)
    X = X.replace([np.inf, -np.inf], np.nan)
    feats = list(X.columns)
    rows = []
    for w, (a, z) in WIN.items():
        k = ((q["t"] >= a) & (q["t"] <= z)).to_numpy()
        d, x = q[k].reset_index(drop=True), X[k].reset_index(drop=True)
        rr_day = crank(d["r"], d["t"])
        rr_ed = crank(d["r"], [d["t"], d["eng"]])
        run = (d["r"] >= 2).to_numpy()
        for f in feats:
            v = x[f]
            fd = crank(v, d["t"])
            fe = crank(v, [d["t"], d["eng"]])
            ae = [auc(v[d["eng"] == e].to_numpy(), run[(d["eng"] == e).to_numpy()]) for e in d["eng"].unique()]
            rows.append({"win": w, "feat": f, "ic_day": fd.corr(rr_day), "ic_eng_day": fe.corr(rr_ed),
                         "auc_runner": auc(v.to_numpy(), run), "auc_runner_in_eng": np.nanmean(ae)})
        print(w, len(d), "trades; runner share %", round(100 * run.mean(), 1), flush=True)
    R = pd.DataFrame(rows).pivot(index="feat", columns="win")
    R.columns = [f"{a}_{b}" for a, b in R.columns]
    R["stable"] = np.sign(R["ic_eng_day_A"]) == np.sign(R["ic_eng_day_B"])
    R = R.reindex(R["ic_eng_day_B"].abs().sort_values(ascending=False).index)
    R.to_csv(REPORTS / "runner_traits.csv")
    pd.set_option("display.width", 250)
    print(R.round(3).to_string())

def buckets() -> None:
    """Causal check: quintile cut points from A (2019-23), mean R and runner share per quintile in A and B."""
    b = load(); T = trades(b)
    q = pd.concat([T[n].assign(eng=n) for n in T], ignore_index=True)
    q = q[(q["pos"] >= 1)].reset_index(drop=True)
    m, s = q["pos"].to_numpy() - 1, q["side"].to_numpy()
    X = pd.concat([market_features(market_context(b), m, s), setup_features(setup_context(b), m, s)], axis=1)
    X = X.replace([np.inf, -np.inf], np.nan)
    F = ["pd_behind", "ret_day", "pd_ahead", "vwap_signed", "day_behind", "day_ahead", "slope_h1", "rsi14_m15_s",
         "ret240", "z10_pb_depth", "min_since_ext_for", "atr_rel", "r50_behind", "slope_h4"]
    kA = ((q["t"] >= WIN["A"][0]) & (q["t"] <= WIN["A"][1])).to_numpy()
    kB = ((q["t"] >= WIN["B"][0]) & (q["t"] <= WIN["B"][1])).to_numpy()
    rows = []
    for f in F:
        cut = np.nanquantile(X.loc[kA, f], [0.2, 0.4, 0.6, 0.8])
        qq = np.digitize(X[f].to_numpy(), cut) + 1
        qq = np.where(np.isfinite(X[f].to_numpy()), qq, 0)
        for w, k in (("A", kA), ("B", kB)):
            for i in range(1, 6):
                j = k & (qq == i)
                rows.append({"feat": f, "win": w, "q": i, "n": int(j.sum()), "R": q.loc[j, "r"].mean(),
                             "runner%": 100 * (q.loc[j, "r"] >= 2).mean()})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "runner_traits_buckets.csv", index=False)
    P = R.pivot_table(index="feat", columns=["win", "q"], values="R").round(3)
    U = R.pivot_table(index="feat", columns=["win", "q"], values="runner%").round(1)
    pd.set_option("display.width", 250)
    print("mean R per quintile (cuts from A)\n", P.to_string()); print("runner % per quintile\n", U.to_string())


if __name__ == "__main__":
    import sys
    buckets() if sys.argv[1:] == ["buckets"] else main()
