"""E6 evaluation (plan: gold_ai/plans/E6_PLAN.md sections 4-8).

Per arm: linear calibration from the inner holdout, policy P1. Acceptance on AR (8 conditions as E2-EL).
Incremental-information test: monthly Spearman IC of calibrated mu vs r_gross (best side by mu),
I1 = CI95(IC_AR - IC_A) > 0 in DEV-OOS and VAL, I2 = CI95(IC_AR - IC_AZ) > 0 in DEV-OOS (3-month blocks).
DSR over 29 configurations (E2 8 + E4 6 + E3 6 + EL 6 + E6 R, AR, AZ), PBO over the same.
Run after e6_train: python -m gold_ai.experiments.e6_eval -> gold_ai/reports/e6_eval.txt, e6_verdict.json
"""
from __future__ import annotations

import contextlib
import gc
import io
import json
import time

import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..registry import git_commit, log_run, verify
from ..settings import PKG, REPORTS
from . import e3_eval as E3
from . import el_eval as ELE
from .common import decisions
from .e2_data import DEV_OOS, FOLDS, VAL_FOLDS
from .e2_eval import by_group
from .e2_metrics import best_side, block_boot_ci, daily_series, dsr, matched_random_edge, pbo, policy_p1, tails
from .e6_train import OUT, PLAN

PRIMARY = "AR"
ARMS = ["A", "R", "AR", "AZ"]
KEEP = ["g", "side", "r_gross", "r_net", "r_net_x2", "c_hat", "tday", "t_dec", "month", "fold"]


def calibrated(kind: str, arm: str, rw: pd.DataFrame):
    y = rw.set_index(["g", "side"])
    keep = [c for c in KEEP if c not in ("g", "side")]
    test, par = [], {}
    for f, _, _ in FOLDS:
        pi = pd.read_parquet(OUT / f"{kind}_{arm}__{f}__inner.parquet")
        pt = pd.read_parquet(OUT / f"{kind}_{arm}__{f}__test.parquet")
        xi = pi.join(y[["r_gross"]], on=["g", "side"])
        if xi["r_gross"].isna().any():
            raise RuntimeError(f"inner holdout rows without labels: {arm} {f}")
        b, a = np.polyfit(xi["pred"].to_numpy(np.float64), xi["r_gross"].to_numpy(np.float64), 1)
        par[f] = (round(float(a), 4), round(float(b), 4))
        xt = pt.join(y[keep], on=["g", "side"])
        xt["mu"] = (a + b * xt["pred"]).astype(np.float32)
        xt["edge"] = (xt["mu"] - xt["c_hat"]).astype(np.float32)
        xt = xt.rename(columns={"pred": "pred_raw"})
        xt["pred"] = xt["mu"]
        test.append(xt)
    x = pd.concat(test, ignore_index=True)
    x["cdec"] = x.groupby("fold")["c_hat"].transform(lambda s: pd.qcut(s.rank(method="first"), 10, labels=False))
    return x, par


def el_daily() -> dict:
    """Daily net R of the 6 EL configurations, rebuilt exactly as in el_eval."""
    from .el_train import rows as el_rows, tag as el_tag
    g = decisions()
    g = g[g["period"].isin(["DEV", "VAL"])]
    out = {}
    for m in (np.inf, 3.0, 2.0):
        full = el_rows(m, g)[ELE.KEEP]
        days = pd.DatetimeIndex(np.sort(full.loc[full.fold != "", "tday"].unique()))
        for arm in ("B", "A"):
            t = el_tag(m, arm)
            x, _ = ELE.calibrated("mean", t, full)
            out[f"EL {t}"] = daily_series(policy_p1(x), days)
            del x
        del full
        gc.collect()
    return out


def monthly_ic(x: pd.DataFrame) -> pd.Series:
    b = best_side(x, "mu")
    return b.groupby("month", observed=True).apply(lambda d: d["mu"].rank().corr(d["r_gross"].rank()))


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("E6_eval", "started", plan=plan_sha[:12], commit=git_commit())
    oth = E3.other_daily()                                  # E2 (8) + E4 (6)
    oth.update(ELE.e3_daily())                              # E3 (6)
    oth.update(el_daily())                                  # EL (6)
    b = prepare_bars(load_m1())
    gold_day = b.groupby("tday").apply(lambda x: x["close"].iloc[-1] - x["open"].iloc[0])
    gold_day.index = pd.to_datetime(gold_day.index)
    del b
    gc.collect()

    g, F, Fs = E3.base_frames()
    rw = E3.config_rows(30, 1.5, g, F, Fs, with_x=False)[KEEP]
    del F, Fs
    gc.collect()
    P, PAR = {}, {}
    for arm in ARMS:
        P[arm], PAR[arm] = calibrated("mean", arm, rw)
    ctl, PAR["control AR"] = calibrated("ctrl", PRIMARY, rw)
    base = rw[rw.fold != ""].reset_index(drop=True)
    del rw
    days = {grp: pd.DatetimeIndex(np.sort(base.loc[base.fold.isin(fl), "tday"].unique()))
            for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}
    alldays = days["DEV-OOS"].append(days["VAL"])

    T = {k: policy_p1(v) for k, v in P.items()}
    M = {k: by_group(v, days, gold_day) for k, v in T.items()}
    tp = T[PRIMARY]
    ref = {"control AR (calibrated)": policy_p1(ctl),
           "always BUY": base[base.side == 1], "always SELL": base[base.side == -1]}
    RM = {k: by_group(v, days, gold_day) for k, v in ref.items()}

    # incremental information: monthly IC
    IC = {}
    for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS)):
        IC[grp] = pd.DataFrame({k: monthly_ic(v[v.fold.isin(fl)]) for k, v in P.items()})
    ic_ci = {}
    for grp in ("DEV-OOS", "VAL"):
        for other in ("A", "AZ"):
            d = (IC[grp][PRIMARY] - IC[grp][other]).dropna().to_numpy()
            ic_ci[f"{grp} AR-{other}"] = (float(d.mean()), *block_boot_ci(d, block=3))
        d = (IC[grp]["R"] - IC[grp]["A"]).dropna().to_numpy()
        ic_ci[f"{grp} R-A"] = (float(d.mean()), *block_boot_ci(d, block=3))
    i1 = ic_ci["DEV-OOS AR-A"][1] > 0 and ic_ci["VAL AR-A"][1] > 0
    i2 = ic_ci["DEV-OOS AR-AZ"][1] > 0
    info = bool(i1 and i2)

    # acceptance on AR
    mv, md = M[PRIMARY]["VAL"], M[PRIMARY]["DEV-OOS"]
    pool = P[PRIMARY]
    cells = {}
    for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS)):
        for side, sn in ((1, "BUY"), (-1, "SELL")):
            s = tp[tp.fold.isin(fl) & (tp.side == side)]
            cells[f"{grp}/{sn}"] = matched_random_edge(s, pool[pool.fold.isin(fl)]) if len(s) else np.nan
    dval = lambda tr: daily_series(tr[tr.fold.isin(VAL_FOLDS)], days["VAL"]).to_numpy()  # noqa: E731
    ddev = lambda tr: daily_series(tr[tr.fold.isin(DEV_OOS)], days["DEV-OOS"]).to_numpy()  # noqa: E731
    dv = dval(tp)
    ci_val = block_boot_ci(dv)
    ci_ctrl = block_boot_ci(dv - dval(ref["control AR (calibrated)"]))
    ci_ar_a = {"VAL": block_boot_ci(dv - dval(T["A"])), "DEV-OOS": block_boot_ci(ddev(tp) - ddev(T["A"]))}
    e6_daily = {f"E6 {k}": daily_series(v, alldays) for k, v in T.items() if k != "A"}   # A = E3 F30 (counted)
    oos = pd.concat({**{k: v.reindex(alldays, fill_value=0.0) for k, v in oth.items()}, **e6_daily}, axis=1)
    srs = lambda d: d.mean() / d.std(ddof=1) if d.std() > 0 else 0.0  # noqa: E731
    sr_trials = np.array([srs(oos[c].reindex(days["VAL"]).to_numpy()) for c in oos.columns])
    dsr_v = dsr(dv, sr_trials) if dv.std() > 0 else np.nan
    yrs = mv["top10_share_by_year"]
    yr_sum = pd.Series(dv, index=days["VAL"]).groupby(days["VAL"].year).sum()
    cond = {
        "1 VAL net>0 & DEV-OOS gross>0": bool(mv["meanR_net"] > 0 and md["meanR_gross"] > 0),
        "2 edge vs matched random >0 in 4 cells": bool(all(v > 0 for v in cells.values())),
        "3 VAL daily mean CI>0": bool(ci_val[0] > 0),
        "4 VAL net at cost x2 >=0": bool(mv["meanR_net_x2"] >= 0),
        "5 beats calibrated control, CI>0": bool(ci_ctrl[0] > 0),
        "6 VAL median day>=0 & each year >0 with top10<50%": bool(
            mv["median_day"] >= 0 and all(yr_sum.get(y, 0) > 0 and (yrs.get(y) or 9) < 0.5 for y in (2024, 2025))),
        f"7 DSR>0.95 (N={len(sr_trials)})": bool(dsr_v > 0.95),
        "8 |corr gold| <0.15": bool(abs(mv["corr_gold"]) < 0.15),
    }
    passed = all(cond.values())
    TL = {k: {grp: tails(best_side(v[v.fold.isin(fl)])) for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}
          for k, v in P.items()}
    top5 = max(TL[k]["VAL"]["top5%_gross"] for k in TL)
    ic_max = float(max(IC[grp][k].mean() for grp in IC for k in ARMS))
    surprise = bool((mv["sharpe"] or 0) > 3 or top5 > 0.2 or ic_max > 0.10)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 250)
        pd.set_option("display.max_columns", 40)
        print(f"E6 evaluation. plan sha {plan_sha[:12]}, commit {git_commit()[:12]}. "
              f"DEV-OOS days {len(days['DEV-OOS'])}, VAL days {len(days['VAL'])}")
        print("\n=== pretraining ===")
        for n in ("dev", "val"):
            p = REPORTS / f"e6_pretrain_{n}_log.txt"
            print(p.read_text(encoding="utf-8").strip() if p.exists() else f"{n}: log missing")
        mf = PKG / "datasets" / "e6_embed" / "manifest.json"
        print(mf.read_text(encoding="utf-8") if mf.exists() else "embed manifest missing")
        print("\ncalibration (a, b) by fold:")
        print(pd.DataFrame(PAR).T.to_string())
        drop = ["top10_share_by_year"]
        for grp in ("DEV-OOS", "VAL"):
            print(f"\n=== arms (P1), {grp} ===")
            print(pd.DataFrame({k: v[grp] for k, v in M.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
            print(f"\n--- references, {grp} ---")
            print(pd.DataFrame({k: v[grp] for k, v in RM.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
        for k in [k for k in oth if k.startswith("E4 C1")]:
            d = oth[k].reindex(days["VAL"], fill_value=0.0)
            print(f"\nE4-C1 reference ({k}) VAL daily sharpe: {d.mean() / d.std() * np.sqrt(252):.3f}, total R {d.sum():.1f}")
        print("\n=== incremental information: monthly Spearman IC (calibrated mu vs r_gross, best side) ===")
        for grp in ("DEV-OOS", "VAL"):
            x = IC[grp]
            print(f"  {grp}: mean " + ", ".join(f"{k} {x[k].mean():.4f}" for k in ARMS)
                  + f"; months with IC>0: " + ", ".join(f"{k} {(x[k] > 0).mean():.2f}" for k in ARMS))
        for k, v in ic_ci.items():
            print(f"  {k}: mean diff {v[0]:.4f}, CI95 ({v[1]:.4f}, {v[2]:.4f})")
        print(f"  I1 (AR-A >0 in DEV-OOS and VAL): {'PASS' if i1 else 'FAIL'}; I2 (AR-AZ >0 in DEV-OOS): "
              f"{'PASS' if i2 else 'FAIL'} -> incremental information: {'YES' if info else 'NO'}")
        print("\n=== calibration error (weighted |mean mu - mean r_gross| over deciles), VAL ===")
        for k, v in P.items():
            x = v[v.fold.isin(VAL_FOLDS)]
            dq = pd.qcut(x.mu.rank(method="first"), 10, labels=False)
            gq = x.groupby(dq).agg(mu=("mu", "mean"), a=("r_gross", "mean"))
            print(f"  {k}: {float((gq.mu - gq.a).abs().mean()):.4f}  top decile mu {gq.mu.iloc[-1]:.4f} actual {gq.a.iloc[-1]:.4f}")
        print("\n=== tails (descriptive, top q% of decisions by edge within fold) ===")
        print(pd.DataFrame({(k, grp): {kk: vv for kk, vv in TL[k][grp].items() if kk != "decile_gross"}
                            for k in TL for grp in TL[k]}).T.astype(float).round(4).to_string())
        print(f"\nAR minus A, daily CI95: VAL {tuple(round(x, 4) for x in ci_ar_a['VAL'])}, "
              f"DEV-OOS {tuple(round(x, 4) for x in ci_ar_a['DEV-OOS'])}")
        print(f"\n=== acceptance: {PRIMARY} ===")
        for k, v in cond.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        print(f"  matched-random edge cells: { {k: round(v, 4) for k, v in cells.items()} }")
        print(f"  VAL daily mean CI95: ({ci_val[0]:.4f}, {ci_val[1]:.4f}); vs control: ({ci_ctrl[0]:.4f}, {ci_ctrl[1]:.4f})")
        print(f"  VAL year sums: {yr_sum.round(2).to_dict()}; top10 shares: {yrs}")
        print(f"  DSR={dsr_v:.4f} (N={len(sr_trials)})")
        print(f"  VERDICT: {'PASS' if passed else 'FAIL'}; surprise flag: {surprise} "
              f"(max top5% gross VAL {top5:.4f}, max mean IC {ic_max:.4f})")
        print(f"\nPBO (CSCV, 8 blocks, {oos.shape[1]} configs, 2019-2025H1): {pbo(oos):.3f}")
        tp2 = tp.assign(year=pd.DatetimeIndex(tp.tday).year)
        print(f"\n{PRIMARY} trades by year:")
        print(tp2.groupby("year").agg(n=("r_net", "size"), net=("r_net", "mean"), gross=("r_gross", "mean"), c_hat=("c_hat", "mean"), buy_share=("side", lambda s: (s > 0).mean()))
              .round(4).T.to_string())
        print(f"\nseconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "e6_eval.txt").write_text(text, encoding="utf-8")
    verdict = {"plan_sha256": plan_sha, "commit": git_commit(), "verdict": "PASS" if passed else "FAIL",
               "conditions": cond, "incremental_information": info, "I1": bool(i1), "I2": bool(i2), "ic_ci": ic_ci,
               "surprise_flag": surprise, "dsr": dsr_v, "cells": cells, "ci_val": ci_val, "ci_vs_control": ci_ctrl,
               "ci_AR_minus_A": ci_ar_a}
    (REPORTS / "e6_verdict.json").write_text(json.dumps(verdict, indent=2, default=str), encoding="utf-8")
    log_run("E6_eval", "ok", plan=plan_sha[:12], verdict=verdict["verdict"], info=info, surprise=surprise)
    print(text)


if __name__ == "__main__":
    main()
