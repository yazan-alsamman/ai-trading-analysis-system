"""E2 evaluation: policies, references, metrics, acceptance (plan: E2_PLAN.md sections 6-10).

Run after e2_train: python -m gold_ai.experiments.e2_eval -> gold_ai/reports/e2_eval.txt, e2_verdict.json
VAL is evaluated once; nothing here is tuned on the output.
"""
from __future__ import annotations

import contextlib
import io
import json
import time

import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..registry import git_commit, log_run, verify
from ..settings import REPORTS
from .common import decisions
from .e1_rules import cusum_side
from .e2_data import DEV_OOS, FOLDS, PLAN, PREDS, VAL_FOLDS, load_rows
from .e2_metrics import (block_boot_ci, best_side, daily_series, dsr, matched_random_edge, metrics, pbo,
                         policy_p1, policy_p2, tails)

META = ["g", "side", "r_gross", "r_net", "r_net_x2", "c_hat", "cost_r", "tday", "t_dec", "month", "fold", "ny_hour"]
CONFIGS = {"lgbm_A1": ["lgbm_A1_s0"], "lgbm_A2": ["lgbm_A2_s0"], "lgbm_A3": ["lgbm_A3_s0"],
           "lgbm_A4": ["lgbm_A4_s0", "lgbm_A4_s1", "lgbm_A4_s2"], "xgb_A4": ["xgb_A4_s0"],
           "cat_A4": ["cat_A4_s0"], "rf_A4": ["rf_A4_s0"], "ridge_A4": ["ridge_A4"]}
PRIMARY = "lgbm_A4"


def preds(jobs: list[str], meta: pd.DataFrame) -> pd.DataFrame:
    ps = []
    for job in jobs:
        ps.append(pd.concat([pd.read_parquet(PREDS / f"{job}__{f}.parquet") for f, _, _ in FOLDS]).set_index(["g", "side"])["pred"])
    p = pd.concat(ps, axis=1).mean(axis=1).rename("pred").reset_index()
    p = p.merge(meta, on=["g", "side"], how="inner")
    p["edge"] = p["pred"] - p["c_hat"]
    return p


def by_group(tr: pd.DataFrame, days: dict, gold_day: pd.Series) -> dict:
    return {grp: metrics(tr[tr.fold.isin(fl)], days[grp], gold_day) for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("E2_eval", "started", plan=plan_sha[:12], commit=git_commit())
    df, _ = load_rows()
    meta = df.loc[df.fold != "", META].copy()
    meta["cdec"] = meta.groupby("fold")["c_hat"].transform(lambda s: pd.qcut(s.rank(method="first"), 10, labels=False))
    days = {grp: pd.DatetimeIndex(np.sort(meta.loc[meta.fold.isin(fl), "tday"].unique()))
            for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}
    b = prepare_bars(load_m1())
    gold_day = b.groupby("tday").apply(lambda x: x["close"].iloc[-1] - x["open"].iloc[0])
    gold_day.index = pd.to_datetime(gold_day.index)

    # ---- P1 for all 8 configurations
    P, T, M = {}, {}, {}
    for name, jobs in CONFIGS.items():
        P[name] = preds(jobs, meta)
        T[name] = policy_p1(P[name])
        M[name] = by_group(T[name], days, gold_day)
    # ---- references
    ref = {}
    ctrl = preds(["control_A4"], meta)
    ref["control (P1)"] = policy_p1(ctrl)
    ref["shuffled labels (P1)"] = policy_p1(preds(["shuffled_A4"], meta))
    rng = np.random.default_rng(0)
    rnd_side = pd.Series(rng.choice([1, -1], meta.g.nunique()), index=np.sort(meta.g.unique()))
    one = meta[meta.side.to_numpy() == rnd_side.reindex(meta.g).to_numpy()]
    cf = []
    for f, _, _ in FOLDS:
        n_sel = int((T[PRIMARY].fold == f).sum())
        x = one[one.fold == f].nsmallest(n_sel, "c_hat")
        cf.append(x)
    ref["cost filter, random side"] = pd.concat(cf)
    ref["always BUY"] = meta[meta.side == 1]
    ref["always SELL"] = meta[meta.side == -1]
    dec = decisions()
    dec = dec[dec.g.isin(meta.g)].sort_values("i")
    cus = cusum_side(b, dec, 1.0)
    want = (-cus[cus != 0]).rename("side").reset_index().rename(columns={"index": "g"})
    ref["E1 R10 cusum1 rev"] = want.merge(meta, on=["g", "side"])
    RM = {k: by_group(v, days, gold_day) for k, v in ref.items()}
    sec = {f"P1 margin {m}": by_group(policy_p1(P[PRIMARY], m), days, gold_day) for m in (0.02, 0.05)}
    sec["P2 trailing q95"] = by_group(policy_p2(P[PRIMARY]), days, gold_day)

    # ---- acceptance (primary, P1)
    tp, mv, md = T[PRIMARY], M[PRIMARY]["VAL"], M[PRIMARY]["DEV-OOS"]
    pool = meta
    cells = {}
    for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS)):
        for side, sn in ((1, "BUY"), (-1, "SELL")):
            s = tp[tp.fold.isin(fl) & (tp.side == side)]
            cells[f"{grp}/{sn}"] = matched_random_edge(s, pool[pool.fold.isin(fl)]) if len(s) else np.nan
    dv = daily_series(tp[tp.fold.isin(VAL_FOLDS)], days["VAL"]).to_numpy()
    dc = daily_series(ref["control (P1)"].query("fold in @VAL_FOLDS"), days["VAL"]).to_numpy()
    ci_val, ci_ctrl = block_boot_ci(dv), block_boot_ci(dv - dc)
    sr_trials = np.array([(lambda d: d.mean() / d.std(ddof=1) if d.std() > 0 else 0.0)(
        daily_series(T[c][T[c].fold.isin(VAL_FOLDS)], days["VAL"]).to_numpy()) for c in CONFIGS])
    dsr_v = dsr(dv, sr_trials) if dv.std() > 0 else np.nan
    yrs = mv["top10_share_by_year"]
    yr_sum = pd.Series(dv, index=days["VAL"]).groupby(days["VAL"].year).sum()
    cond = {
        "1 VAL net>0 & DEV-OOS gross>0": bool(mv["meanR_net"] > 0 and md["meanR_gross"] > 0),
        "2 edge vs matched random >0 in 4 cells": bool(all(v > 0 for v in cells.values())),
        "3 VAL daily mean CI>0": bool(ci_val[0] > 0),
        "4 VAL net at cost x2 >=0": bool(mv["meanR_net_x2"] >= 0),
        "5 VAL beats control, CI>0": bool(ci_ctrl[0] > 0),
        "6 VAL median day>=0 & each year >0 with top10<50%": bool(
            mv["median_day"] >= 0 and all(yr_sum.get(y, 0) > 0 and (yrs.get(y) or 9) < 0.5 for y in (2024, 2025))),
        "7 DSR>0.95": bool(dsr_v > 0.95),
        "8 |corr gold| <0.15": bool(abs(mv["corr_gold"]) < 0.15),
    }
    passed = all(cond.values())
    surprise = bool((mv["sharpe"] or 0) > 3 or tails(best_side(P[PRIMARY]).query("fold in @VAL_FOLDS"))["top5%_gross"] > 0.2)

    # ---- reports
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 250)
        pd.set_option("display.max_columns", 40)
        print(f"E2 evaluation. plan sha {plan_sha[:12]}, commit {git_commit()[:12]}. H=30 m=1.5. "
              f"DEV-OOS days {len(days['DEV-OOS'])}, VAL days {len(days['VAL'])}")
        drop = ["top10_share_by_year"]
        for grp in ("DEV-OOS", "VAL"):
            print(f"\n=== P1 (edge = pred - c_hat > 0), all configs, {grp} ===")
            print(pd.DataFrame({k: v[grp] for k, v in M.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
            print(f"\n--- references, {grp} ---")
            print(pd.DataFrame({k: v[grp] for k, v in RM.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
            print(f"\n--- primary {PRIMARY}: secondary policies, {grp} ---")
            print(pd.DataFrame({k: v[grp] for k, v in sec.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
        print("\n=== tails (descriptive: top q% of decisions by edge within each fold) ===")
        tl = {}
        for k in list(CONFIGS) + ["control", "clf_A4 (prob)"]:
            src = P[k] if k in P else (ctrl if k == "control" else preds(["clf_A4"], meta).assign(edge=lambda x: x["pred"]))
            for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS)):
                bs = best_side(src[src.fold.isin(fl)])
                tl[(k, grp)] = tails(bs)
        tdf = pd.DataFrame(tl).T
        print(tdf.drop(columns=["decile_gross"]).astype(float).round(4).to_string())
        print("\ndeciles of r_gross by edge (low -> high):")
        print(tdf["decile_gross"].to_string())
        print(f"\n=== acceptance: {PRIMARY} (3-seed mean), P1 ===")
        for k, v in cond.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        print(f"  matched-random edge cells: { {k: round(v, 4) for k, v in cells.items()} }")
        print(f"  VAL daily mean CI95: ({ci_val[0]:.4f}, {ci_val[1]:.4f}); vs control CI95: ({ci_ctrl[0]:.4f}, {ci_ctrl[1]:.4f})")
        print(f"  VAL year sums: {yr_sum.round(2).to_dict()}; top10 shares: {yrs}")
        print(f"  DSR={dsr_v:.4f} (N={len(CONFIGS)}, SR trials daily={np.round(sr_trials, 4).tolist()})")
        print(f"  VERDICT: {'PASS' if passed else 'FAIL'}; surprise flag (leak suspicion): {surprise}")
        oos = pd.concat({c: daily_series(T[c], days["DEV-OOS"].append(days["VAL"])) for c in CONFIGS}, axis=1)
        print(f"\nPBO (CSCV, 8 blocks, 2019-2025H1): {pbo(oos):.3f}")
        print("\n=== arms (LightGBM s0): top 5% mean r_gross by fold group ===")
        for grp in ("DEV-OOS", "VAL"):
            print(grp, {a: round(tl[(a, grp)]['top5%_gross'], 4) for a in ("lgbm_A1", "lgbm_A2", "lgbm_A3", "lgbm_A4")})
        print(f"\n=== primary breakdown (P1 trades) ===")
        tp2 = tp.assign(year=pd.DatetimeIndex(tp.tday).year, cter=pd.qcut(tp.c_hat, 3, labels=["low", "mid", "high"]))
        for col in ("year", "side", "ny_hour", "cter"):
            print(tp2.groupby(col, observed=True).agg(n=("r_net", "size"), net=("r_net", "mean"), gross=("r_gross", "mean")).round(4).T.to_string())
        nd = {grp: (tp[tp.fold.isin(fl)].groupby("tday").size().reindex(days[grp], fill_value=0) == 0)
              .groupby(days[grp].year).mean().mul(100).round(1).to_dict() for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}
        print(f"\nno-trade days % by year: {nd}")
        imp = pd.concat([pd.read_parquet(PREDS / f"importance__{f}.parquet")["gain"] for f, _, _ in FOLDS], axis=1).mean(axis=1)
        print("\ntop-20 feature importance (gain share, lgbm_A4_s0, mean over folds):")
        print((imp / imp.sum()).sort_values(ascending=False).head(20).round(4).to_string())
        print(f"\nseconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "e2_eval.txt").write_text(text, encoding="utf-8")
    verdict = {"plan_sha256": plan_sha, "commit": git_commit(), "verdict": "PASS" if passed else "FAIL",
               "conditions": cond, "surprise_flag": surprise, "dsr": dsr_v, "cells": cells,
               "ci_val": ci_val, "ci_vs_control": ci_ctrl}
    (REPORTS / "e2_verdict.json").write_text(json.dumps(verdict, indent=2, default=str), encoding="utf-8")
    log_run("E2_eval", "ok", plan=plan_sha[:12], verdict=verdict["verdict"], surprise=surprise)
    print(text)


if __name__ == "__main__":
    main()
