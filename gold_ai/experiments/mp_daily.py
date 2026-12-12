"""Plan MODEL_POOLS_PLAN_v1.2: a daily rule chosen each month from the previous 12 months (daily Sharpe), applied to the
model's out-of-sample selections. Same procedure on random selections of the same rate for comparison."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import verify
from ..settings import PKG, REPORTS
from .mp_data import OUT, SUFFIX
from .mp_eval import MAIN, stats, take

RULES = ["all", "first2", "first3", "first4", "first6", "stop1", "stop2", "stop3"]


def rule_mask(q: pd.DataFrame, rule: str) -> np.ndarray:
    """q = selected trades sorted by entry j. Returns which of them the rule keeps."""
    if rule == "all":
        return np.ones(len(q), bool)
    if rule.startswith("first"):
        return (q.groupby("t").cumcount() < int(rule[5:])).to_numpy()
    k = int(rule[4:])
    keep = np.zeros(len(q), bool)
    j, xi, why, t = q["j"].to_numpy(), q["xi"].to_numpy(), q["why"].to_numpy(), q["t"].to_numpy()
    start = 0
    while start < len(q):
        end = start
        while end < len(q) and t[end] == t[start]:
            end += 1
        taken = []
        for i in range(start, end):
            if sum(1 for p in taken if xi[p] < j[i] and why[p] == 0) < k:
                keep[i] = True
                taken.append(i)
        start = end
    return keep


def daily_sharpe(r: pd.Series, t: pd.Series, days: pd.DatetimeIndex) -> float:
    d = r.groupby(t).sum().reindex(days, fill_value=0.0)
    return d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else -np.inf


def monthly_choice(q: pd.DataFrame, alld: pd.DatetimeIndex) -> tuple[np.ndarray, pd.Series]:
    q = q.sort_values("j").reset_index(drop=True)
    masks = {r: rule_mask(q, r) for r in RULES}
    mon = q["t"].dt.to_period("M")
    dmon = alld.to_period("M")
    final = np.zeros(len(q), bool)
    chosen = {}
    for M in pd.period_range("2018-07", mon.max(), freq="M"):
        past = ((mon >= M - 12) & (mon < M)).to_numpy()
        pdays = alld[(dmon >= M - 12) & (dmon < M)]
        if not past.any():
            continue
        sc = {r: daily_sharpe(q["r"][past & masks[r]], q["t"][past & masks[r]], pdays) for r in RULES}
        best = max(RULES, key=lambda r: sc[r])          # ties -> earlier in the menu
        chosen[M] = best
        now = (mon == M).to_numpy()
        final[now] = masks[best][now]
    return q[final], pd.Series(chosen)


def main() -> None:
    verify(PKG / "plans" / "MODEL_POOLS_PLAN_v1.2.md")
    cand = pd.read_parquet(OUT / "cands.parquet")
    cand["t"] = pd.to_datetime(cand["tday"])
    P = pd.read_parquet(OUT / "preds.parquet")
    alld = pd.DatetimeIndex(sorted(cand["t"].unique()))
    p = P[f"pred_{MAIN[0]}"].to_numpy()
    thr = np.where(np.isfinite(p), P[f"{MAIN[1]}_{MAIN[0]}"].to_numpy(), np.inf)
    q = cand[take(cand, np.nan_to_num(p, nan=-np.inf), thr)].copy()
    win = {"2024-01..2026-11": ("2024-01-01", "2026-12-31"), "2018-23": ("2018-07-01", "2023-12-31")}
    rows = []
    sel, chosen = monthly_choice(q, alld)
    qs = q.sort_values("j").reset_index(drop=True)
    for wn, (a, z) in win.items():
        dd = alld[(alld >= a) & (alld <= z)]
        f = lambda x: x[(x["t"] >= a) & (x["t"] <= z)]          # noqa: E731
        rows.append({"rule": "v1 as is", "window": wn, **stats(f(q), dd)})
        rows.append({"rule": "MONTHLY CHOICE (v1.2)", "window": wn, **stats(f(sel), dd)})
        for r in RULES[1:]:
            rows.append({"rule": f"fixed {r} (info)", "window": wn, **stats(f(qs[rule_mask(qs, r)]), dd)})
    # random: same pass rate per month, same cap, same monthly-choice procedure (20 draws)
    month = cand["t"].dt.to_period("M")
    passed = pd.Series((p >= P[f"{MAIN[1]}_{MAIN[0]}"].to_numpy()) & np.isfinite(p)).groupby(month.to_numpy()).mean()
    rate = np.nan_to_num(month.map(passed).to_numpy().astype(float), nan=0.0)
    rr = []
    for k in range(20):
        u = np.random.default_rng(100 + k).random(len(cand))
        rq = cand[take(cand, u, 1 - rate)].copy()
        rs, _ = monthly_choice(rq, alld)
        for wn, (a, z) in win.items():
            dd = alld[(alld >= a) & (alld <= z)]
            rr.append({"window": wn, **stats(rs[(rs["t"] >= a) & (rs["t"] <= z)], dd)})
    Rr = pd.DataFrame(rr)
    for wn in win:
        x = Rr[Rr["window"] == wn].drop(columns="window")
        rows.append({"rule": "RANDOM + monthly choice (mean of 20)", "window": wn, **x.mean().to_dict()})
        rows.append({"rule": "RANDOM + monthly choice (best of 20)", "window": wn, "R/trade": x["R/trade"].max(),
                     "dSharpe": x["dSharpe"].max()})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / f"model_pools_daily{SUFFIX}.csv", index=False)
    pd.set_option("display.width", 250)
    cols = ["rule", "window", "per_day", "R/trade", "days+%", "top10%", "dSharpe", "total_R", "maxDD", "buy%", "R_buy", "R_sell"]
    print(R[cols].round(3).to_string(index=False))
    print("\nrules chosen (count by period):")
    ch = chosen.to_frame("rule")
    ch["per"] = np.where(ch.index.year >= 2024, "2024-26", "2018-23")
    print(ch.groupby(["per", "rule"]).size().unstack(0).fillna(0).astype(int).to_string())
    print("chosen 2024-26 by month:", " ".join(f"{m.strftime('%y%m')}:{r}" for m, r in chosen[chosen.index.year >= 2024].items()))
    s24 = sel[sel["t"] >= "2024-01-01"]
    print("\nv1.2 by year:", s24.groupby(s24["t"].dt.year)["r"].agg(["size", "mean", "sum"]).round(3).to_dict("index"))
    mm = s24.groupby(s24["t"].dt.to_period("M"))["r"].sum()
    print("months positive 2024-26:", int((mm > 0).sum()), "of", len(mm))


if __name__ == "__main__":
    main()
