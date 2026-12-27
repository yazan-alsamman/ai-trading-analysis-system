"""Causal check of the ranking model (R1). Plan: CAUSAL_PLAN.md (frozen). Uses saved OOS scores only, no training.
    D:/trading_senior/.venv/Scripts/python.exe research/rank/causal_check.py
"""
from __future__ import annotations

import hashlib
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
PER = {"OLD 2019-23": ("2019-01-01", "2024-01-01"), "RECENT 2024-26H1": ("2024-01-01", "2026-07-01")}
MAXDAY = 3


def tday(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


def thresholds(day, score, q):
    """tau(d) = q-quantile of the daily max score over the trading days in [d-365, d)."""
    dm = pd.Series(score).groupby(day.to_numpy()).max().sort_index()
    dm = dm[np.isfinite(dm)]
    dates, vals = dm.index.to_numpy(), dm.to_numpy()
    tau = {}
    for d in dm.index:
        m = (dates >= d - np.timedelta64(365, "D")) & (dates < d)
        tau[d] = np.quantile(vals[m], q) if m.sum() >= 100 else np.inf
    return tau


def run_rule(S, col, q):
    tau = thresholds(S.tday, S[col].to_numpy(), q)
    keep = np.zeros(len(S), bool)
    for d, g in S.groupby("tday", sort=False):
        th = tau.get(d, np.inf)
        best, n = -np.inf, 0
        for et, m in g.groupby("entry_time", sort=True):
            sc = m[col].to_numpy()
            if not np.isfinite(sc).any():
                continue
            j = m.index[np.nanargmax(sc)]
            top = np.nanmax(sc)
            if n < MAXDAY and top > best and top >= th:
                keep[S.index.get_loc(j)] = True; n += 1
            best = max(best, top)
    return S[keep]


def stats(T, days):
    d = T.groupby("tday").r.sum()
    act = d
    full = d.reindex(days, fill_value=0.0)
    eq = full.cumsum().to_numpy(); dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    mo = full.groupby(full.index.to_period("M")).sum()
    return {"trades": len(T), "per_day": len(T) / len(days), "win%": (T.r > 0).mean() * 100, "mean_R": T.r.mean(),
            "total": T.r.sum(), "t_day": act.mean() / act.std(ddof=1) * np.sqrt(len(act)) if len(act) > 2 else np.nan,
            "max_dd": dd, "pos_months%": (mo > 0).mean() * 100,
            "long_R": T.r[T.side > 0].mean(), "short_R": T.r[T.side < 0].mean()}


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "CAUSAL_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "CAUSAL_PLAN.sha256")).read().split()[0], "plan changed"
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    S = pd.read_parquet(os.path.join(OUT, "rank_scores.parquet"))
    S["tday"] = tday(S.entry_time)
    S = S[S.tday < "2026-07-01"].sort_values(["tday", "entry_time"]).reset_index(drop=True)
    S["p_rand"] = np.random.default_rng(20261208).random(len(S))
    L = [f"=== Causal check {pd.Timestamp.now()}  plan {h[:16]} (matches frozen)"]
    books = {"C1 (R1 ranker)": run_rule(S, "p_R1", 0.5), "C0 (random scores)": run_rule(S, "p_rand", 0.5),
             "CR0 (current model)": run_rule(S, "p_R0", 0.5)}
    info = {"C1 tau q25 (info)": run_rule(S, "p_R1", 0.25), "C1 tau q75 (info)": run_rule(S, "p_R1", 0.75)}
    lv = pd.read_parquet(os.path.join(HERE, "..", "trials", "out", "t11_book_Y_C.parquet"))
    lv["tday"] = tday(lv.entry_time)
    lvk = set(zip(pd.DatetimeIndex(lv.entry_time), lv.side))
    res = {}
    for pn, (a, b) in PER.items():
        days = pd.DatetimeIndex(sorted(set(S.tday[(S.tday >= a) & (S.tday < b)])))
        rows = {}
        for k, T in {**books, **info, "LEVELS book (unit r)": lv}.items():
            x = T[(T.tday >= a) & (T.tday < b)]
            rows[k] = stats(x, days)
            if k != "LEVELS book (unit r)":
                rows[k]["overlap_LEVELS%"] = np.mean([(e, s) in lvk for e, s in zip(pd.DatetimeIndex(x.entry_time), x.side)]) * 100
        res[pn] = rows
        L += [f"\n--- {pn} ---", pd.DataFrame(rows).T.round(3).to_string()]
        c1 = books["C1 (R1 ranker)"]; c1 = c1[(c1.tday >= a) & (c1.tday < b)]
        L.append("C1 by year: " + ", ".join(f"{y} {g.r.mean():+.3f} ({len(g)})" for y, g in c1.groupby(c1.tday.dt.year)))
    L.append("\nsuccess rule (both periods): mean R >= 0.10; mean R >= C0 + 0.10; t_day >= 2")
    ok = {}
    for pn in PER:
        r, c0 = res[pn]["C1 (R1 ranker)"], res[pn]["C0 (random scores)"]
        ok[pn] = (r["mean_R"] >= 0.10, r["mean_R"] >= c0["mean_R"] + 0.10, r["t_day"] >= 2)
        L.append(f"  {pn}: " + "".join("P" if v else "F" for v in ok[pn]))
    passed = all(all(v) for v in ok.values())
    L.append(f"\n=> {'PASS: C1 goes to forward as a paper book' if passed else 'FAIL: ranking topic closed'}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUT, "causal_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
