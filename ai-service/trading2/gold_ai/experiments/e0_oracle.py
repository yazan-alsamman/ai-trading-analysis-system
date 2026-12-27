"""E0 part 2 (plan §9c): analytical upper bound. NOT achievable performance.
Per NY trading day, from every eligible opportunity (15 configs x 2 sides), the best K by realised r_net:
  (i) unconstrained, (ii) greedy without time overlap (one open trade at a time).
Plus the direction oracle per config. Writes gold_ai/reports/e0_part2.txt."""
from __future__ import annotations

import io
from contextlib import redirect_stdout

import numpy as np
import pandas as pd
from numba import njit

from ..data.bars import load_m1
from ..labeling.sampler import HORIZONS
from ..registry import log_run
from ..settings import REPORTS
from .common import decisions, labels, manifest

KS = (3, 5, 7, 10, 15)
MIN_NS = np.int64(60 * 10**9)


@njit(cache=True)
def _pick(starts, ends, r, t_in, t_out, K):
    """starts/ends: day segments of arrays sorted by r desc within day.
    Returns per day: sum and count for unconstrained top-K and non-overlap greedy top-K."""
    nd = starts.shape[0]
    su = np.zeros(nd)
    cu = np.zeros(nd, np.int64)
    sg = np.zeros(nd)
    cg = np.zeros(nd, np.int64)
    acc_in = np.empty(K, np.int64)
    acc_out = np.empty(K, np.int64)
    for d in range(nd):
        a, b = starts[d], ends[d]
        cu[d] = min(K, b - a)
        for q in range(a, a + cu[d]):
            su[d] += r[q]
        na = 0
        for q in range(a, b):
            if na == K:
                break
            ok = True
            for z in range(na):
                if t_in[q] < acc_out[z] and acc_in[z] < t_out[q]:
                    ok = False
                    break
            if ok:
                acc_in[na] = t_in[q]
                acc_out[na] = t_out[q]
                sg[d] += r[q]
                na += 1
        cg[d] = na
    return su, cu, sg, cg


def build(g: pd.DataFrame, tmin: np.ndarray) -> pd.DataFrame:
    parts = []
    for H in HORIZONS:
        x = labels(H, g, cols=["g", "side", "m", "r_net", "k_exit"])
        parts.append(pd.DataFrame({
            "tday": x["tday"].to_numpy(), "period": x["period"].to_numpy(), "year": x["year"].to_numpy(),
            "r": x["r_net"].to_numpy(np.float64), "t_in": tmin[x["j"].to_numpy()],
            "t_out": tmin[x["k_exit"].to_numpy()] + MIN_NS}))
    return pd.concat(parts, ignore_index=True)


def oracle(a: pd.DataFrame) -> pd.DataFrame:
    a = a.sort_values(["tday", "r"], ascending=[True, False], kind="mergesort").reset_index(drop=True)
    day = a["tday"].to_numpy()
    cut = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    starts, ends = cut, np.r_[cut[1:], len(a)]
    info = a.iloc[starts][["tday", "period", "year"]].reset_index(drop=True)
    rows = []
    for K in KS:
        su, cu, sg, cg = _pick(starts, ends, a["r"].to_numpy(), a["t_in"].to_numpy(), a["t_out"].to_numpy(), K)
        d = info.assign(K=K, su=su, cu=cu, sg=sg, cg=cg)
        rows.append(d)
    return pd.concat(rows)


def summarise(d: pd.DataFrame, key: str) -> pd.DataFrame:
    s = d.groupby([key, "K"]).agg(days=("su", "size"), R_trade_free=("su", "sum"), n_free=("cu", "sum"),
                                  R_day_free=("su", "mean"), R_trade_noovl=("sg", "sum"), n_noovl=("cg", "sum"),
                                  R_day_noovl=("sg", "mean"), full_noovl=("cg", lambda c: 0))
    s["R_trade_free"] /= s.pop("n_free")
    s["R_trade_noovl"] /= s.pop("n_noovl")
    s["days_with_K_noovl_%"] = (d.assign(f=d.cg == d.K).groupby([key, "K"])["f"].mean() * 100)
    return s.drop(columns="full_noovl").round(3)


def direction_oracle(g: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for H in HORIZONS:
        x = labels(H, g, cols=["g", "side", "m", "r_net"])
        best = x.groupby(["g", "m"]).agg(r=("r_net", "max"), period=("period", "first"))
        for (m, per), y in best.groupby(["m", "period"]):
            rows.append({"cfg": f"H{H}_m{m}", "period": per, "mean_best_dir_r_net": y.r.mean()})
    return pd.DataFrame(rows).pivot(index="cfg", columns="period", values="mean_best_dir_r_net").round(3)


def main() -> None:
    log_run("E0_PART2", "started", dataset_commit=manifest()["commit"])
    g = decisions()
    g = g[g.period.isin(["DEV", "VAL"])]
    m1 = load_m1()
    tmin = m1.index.as_unit("ns").asi8
    a = build(g, tmin)
    d = oracle(a)
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("ANALYTICAL UPPER BOUND ONLY (uses realised future outcomes). Never a performance estimate.")
        print(f"candidates={len(a):,} (15 configs x 2 sides x eligible decisions), trading days={d.tday.nunique():,}")
        print("\n### c(i)+(ii) by period: R per trade and per day, unconstrained vs non-overlapping")
        print(summarise(d, "period").to_string())
        print("\n### by year, K=5 and K=10")
        print(summarise(d[d.K.isin([5, 10])], "year").to_string())
        print("\n### direction oracle: best side known, every eligible decision (mean r_net)")
        print(direction_oracle(g).to_string())
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "e0_part2.txt").write_text(buf.getvalue(), encoding="utf-8")
    log_run("E0_PART2", "ok")
    print(buf.getvalue())


if __name__ == "__main__":
    main()
