"""Pre-registered evaluation of the arms (controls prototype).

Input: for every arm, a list of OOS prediction tables (one per replicate), each with
columns  day, fold, p_win, r, win  (one row per candidate, test folds only) and, for the
tradable metric, a boolean column `sel_trade` (threshold fixed on training data).
Output: the H1 / H2 / H3 numbers of PREREGISTRATION.md section 4.

Usage (by the filter component, after all arms are run):
    from evaluate import evaluate
    rep = evaluate({"A": [oosA], "A0": [oosA], "B": [oosB1, ..., oosB10], "D": [oosD1, ...]})
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import stats as S

PER_DAY = 5.5
SESOI_R = 0.05


def _sel(df: pd.DataFrame, per_day: float) -> pd.DataFrame:
    return df[S.fixed_coverage(df, per_day)]


def evaluate(arms: dict[str, list[pd.DataFrame]], per_day: float = PER_DAY, n_boot: int = 5000,
             seed: int = 20261206) -> dict:
    A = arms["A"][0]
    days = pd.DatetimeIndex(np.sort(A["day"].unique()))
    out = {"n_days": len(days)}
    selA = _sel(A, per_day)
    tA = S.day_table(selA, days, "r")

    # H1: structure matters (fixed coverage, A vs mean of B replicates)
    tB = [S.day_table(_sel(b, per_day), days, "r") for b in arms["B"]]
    h1 = S.boot_diff(tA, tB, n_boot=n_boot, seed=seed)
    h1_90 = S.boot_diff(tA, tB, n_boot=n_boot, seed=seed, alpha=0.10)
    h1["ci90_hi"] = h1_90["ci_hi"]
    h1["signflip_p"] = S.signflip_test(tA, tB, seed=seed)["p_one_sided"]
    years = days.year
    h1["years_positive"] = int(sum(
        (tA[years == y, 0].sum() / max(tA[years == y, 1].sum(), 1))
        > np.mean([b[years == y, 0].sum() / max(b[years == y, 1].sum(), 1) for b in tB])
        for y in np.unique(years)))
    h1["n_years"] = int(len(np.unique(years)))
    if h1["delta"] >= SESOI_R and h1["p_one_sided"] < 0.05 and h1["signflip_p"] < 0.05 \
            and h1["years_positive"] >= int(np.ceil(2 / 3 * h1["n_years"])):
        h1["verdict"] = "PASS"
    elif h1["ci90_hi"] < SESOI_R:
        h1["verdict"] = "REFUTED"
    else:
        h1["verdict"] = "INCONCLUSIVE"
    wA = S.day_table(selA, days, "win")
    wB = [S.day_table(_sel(b, per_day), days, "win") for b in arms["B"]]
    h1["win_delta"] = S.boot_diff(wA, wB, n_boot=n_boot, seed=seed)
    out["H1"] = h1

    # H2: tradable selection of A
    if "sel_trade" in A:
        tr = A[A["sel_trade"]]
        m = S.boot_mean(S.day_table(tr, days, "r"), n_boot=n_boot, seed=seed)
        m["pf"] = S.profit_factor(tr["r"].to_numpy())
        m["n"] = len(tr)
        m["per_day"] = len(tr) / len(days)
        m["win_rate"] = tr["win"].mean()
        m["verdict_dev"] = "PASS" if (m["mean"] >= 0.05 and m["ci_lo"] > 0 and m["pf"] >= 1.15 and m["n"] >= 200) else "FAIL"
        out["H2"] = m

    # H3: the filter adds value beyond the generator (lift over all candidates, vs shuffled labels)
    t_all = S.day_table(arms.get("A0", [A])[0], days, "r")
    lift = S.boot_diff(tA, [t_all], n_boot=n_boot, seed=seed)
    if "D" in arms:
        lifts_d = []
        for d in arms["D"]:
            td = S.day_table(_sel(d, per_day), days, "r")
            lifts_d.append(td[:, 0].sum() / td[:, 1].sum() - t_all[:, 0].sum() / t_all[:, 1].sum())
        lift["lift_shuffled_max"] = float(np.max(lifts_d))
        lift["verdict"] = "PASS" if (lift["p_one_sided"] < 0.05 and lift["delta"] > np.max(lifts_d)) else "FAIL"
    out["H3"] = lift
    return out
