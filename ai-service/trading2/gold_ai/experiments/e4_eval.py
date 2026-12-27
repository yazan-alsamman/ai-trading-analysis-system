"""E4 evaluation: calibration, distributional policies, references, acceptance (plan: E4_PLAN.md 5-9).

Run after e4_train: python -m gold_ai.experiments.e4_eval -> gold_ai/reports/e4_eval.txt, e4_verdict.json
VAL is evaluated once; nothing here is tuned on the output.
"""
from __future__ import annotations

import contextlib
import io
import json
import time

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..registry import git_commit, log_run, verify
from ..settings import REPORTS
from .e2_data import DEV_OOS, FOLDS, VAL_FOLDS, load_rows
from .e2_eval import CONFIGS as E2_CONFIGS, META, by_group, preds as e2_preds
from .e2_metrics import (best_side, block_boot_ci, daily_series, dsr, matched_random_edge, pbo, policy_p1, tails)
from .e4_train import OUT, PLAN

E4 = ["C1 lin-cal mean", "C2 iso-cal mean", "C3 composed mean", "C4 median q50", "C5 lower q25", "C6 C1 + low IQR"]
PRIMARY = "C1 lin-cal mean"


def rd(name: str, fold: str, where: str) -> pd.DataFrame:
    return pd.read_parquet(OUT / f"{name}__{fold}__{where}.parquet")


def build(df: pd.DataFrame, meta: pd.DataFrame) -> tuple[dict, pd.DataFrame, dict]:
    """Scores mu per configuration on the test folds, the calibrated control, and calibration params."""
    consts = json.loads((OUT / "constants.json").read_text(encoding="utf-8"))
    y = df.set_index(["g", "side"])["r_gross"]
    mean_t = e2_preds(E2_CONFIGS["lgbm_A4"], meta)                      # E2 3-seed mean, test folds
    ctrl_t = e2_preds(["control_A4"], meta)
    S = {k: [] for k in E4}
    ctrl, params = [], {}
    for fold, _, _ in FOLDS:
        inner = rd("mean_s0", fold, "inner")
        inner["pred"] = np.mean([rd(f"mean_s{s}", fold, "inner")["pred"] for s in (0, 1, 2)], axis=0)
        yi = y.reindex(pd.MultiIndex.from_frame(inner[["g", "side"]])).to_numpy()
        b, a = np.polyfit(inner["pred"].to_numpy(np.float64), yi, 1)
        iso = IsotonicRegression(out_of_bounds="clip").fit(inner["pred"], yi)
        iqr_thr = float(np.median(rd("q75", fold, "inner")["pred"] - rd("q25", fold, "inner")["pred"]))
        ci = rd("control", fold, "inner")
        cb, ca = np.polyfit(ci["pred"].to_numpy(np.float64), y.reindex(pd.MultiIndex.from_frame(ci[["g", "side"]])).to_numpy(), 1)
        params[fold] = {"a": a, "b": b, "ctrl_a": ca, "ctrl_b": cb, "iqr_thr": iqr_thr}
        t = mean_t[mean_t.fold == fold].copy()
        key = ["g", "side"]
        q = {k: rd(k, fold, "test").set_index(key)["pred"] for k in ("q25", "q50", "q75")}
        c3 = rd("cls3", fold, "test").set_index(key)
        rt = rd("rtime", fold, "test").set_index(key)["pred"]
        idx = pd.MultiIndex.from_frame(t[key])
        mu = {
            "C1 lin-cal mean": a + b * t["pred"].to_numpy(),
            "C2 iso-cal mean": iso.predict(t["pred"].to_numpy()),
            "C3 composed mean": (c3["p_tp"].reindex(idx) * consts[fold]["m_tp"] + c3["p_sl"].reindex(idx) * consts[fold]["m_sl"]
                                 + c3["p_oth"].reindex(idx) * rt.reindex(idx)).to_numpy(),
            "C4 median q50": q["q50"].reindex(idx).to_numpy(),
            "C5 lower q25": q["q25"].reindex(idx).to_numpy(),
        }
        mu["C6 C1 + low IQR"] = np.where((q["q75"].reindex(idx) - q["q25"].reindex(idx)).to_numpy() <= iqr_thr,
                                         mu["C1 lin-cal mean"], -np.inf)
        for k in E4:
            S[k].append(t.assign(mu=mu[k], pred=mu[k] if k != "C6 C1 + low IQR" else mu["C1 lin-cal mean"],
                                 edge=mu[k] - t["c_hat"].to_numpy()))
        tc = ctrl_t[ctrl_t.fold == fold].copy()
        tc["pred"] = ca + cb * tc["pred"]
        tc["edge"] = tc["pred"] - tc["c_hat"]
        ctrl.append(tc)
    return {k: pd.concat(v) for k, v in S.items()}, pd.concat(ctrl), params


def calibration(p: pd.DataFrame) -> tuple[list, float]:
    x = p[np.isfinite(p["mu"])]
    dec = pd.qcut(x["mu"].rank(method="first"), 10, labels=False)
    g = x.groupby(dec).agg(mu=("mu", "mean"), act=("r_gross", "mean"), n=("mu", "size"))
    return g[["mu", "act"]].round(4).values.tolist(), float((g.n / g.n.sum() * (g.mu - g.act).abs()).sum())


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("E4_eval", "started", plan=plan_sha[:12], commit=git_commit())
    df, _ = load_rows()
    meta = df.loc[df.fold != "", META].copy()
    meta["cdec"] = meta.groupby("fold")["c_hat"].transform(lambda s: pd.qcut(s.rank(method="first"), 10, labels=False))
    days = {grp: pd.DatetimeIndex(np.sort(meta.loc[meta.fold.isin(fl), "tday"].unique()))
            for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}
    b = prepare_bars(load_m1())
    gold_day = b.groupby("tday").apply(lambda x: x["close"].iloc[-1] - x["open"].iloc[0])
    gold_day.index = pd.to_datetime(gold_day.index)

    S, ctrl, params = build(df, meta)
    P = S                                                   # rows already carry meta columns incl. cdec
    T = {k: policy_p1(v) for k, v in P.items()}
    M = {k: by_group(v, days, gold_day) for k, v in T.items()}
    e2p = e2_preds(E2_CONFIGS["lgbm_A4"], meta)
    ref = {"E2 primary (uncalibrated P1)": policy_p1(e2p), "control (lin-cal, P1)": policy_p1(ctrl)}
    rng = np.random.default_rng(0)
    rnd_side = pd.Series(rng.choice([1, -1], meta.g.nunique()), index=np.sort(meta.g.unique()))
    one = meta[meta.side.to_numpy() == rnd_side.reindex(meta.g).to_numpy()]
    ref["cost filter, random side"] = pd.concat([one[one.fold == f].nsmallest(int((T[PRIMARY].fold == f).sum()), "c_hat")
                                                 for f, _, _ in FOLDS])
    ref["always BUY"], ref["always SELL"] = meta[meta.side == 1], meta[meta.side == -1]
    RM = {k: by_group(v, days, gold_day) for k, v in ref.items()}

    # ---- acceptance on C1
    tp, mv, md = T[PRIMARY], M[PRIMARY]["VAL"], M[PRIMARY]["DEV-OOS"]
    cells = {}
    for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS)):
        for side, sn in ((1, "BUY"), (-1, "SELL")):
            s = tp[tp.fold.isin(fl) & (tp.side == side)]
            cells[f"{grp}/{sn}"] = matched_random_edge(s, meta[meta.fold.isin(fl)]) if len(s) else np.nan
    dval = lambda tr: daily_series(tr[tr.fold.isin(VAL_FOLDS)], days["VAL"]).to_numpy()  # noqa: E731
    dv, dc, de2 = dval(tp), dval(ref["control (lin-cal, P1)"]), dval(ref["E2 primary (uncalibrated P1)"])
    ci_val, ci_ctrl, ci_e2 = block_boot_ci(dv), block_boot_ci(dv - dc), block_boot_ci(dv - de2)
    srs = lambda d: d.mean() / d.std(ddof=1) if d.std() > 0 else 0.0  # noqa: E731
    from .e2_eval import CONFIGS
    e2_T = {c: policy_p1(e2_preds(j, meta)) for c, j in CONFIGS.items()}
    sr_trials = np.array([srs(dval(x)) for x in list(e2_T.values()) + list(T.values())])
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
        "7 DSR>0.95 (N=14)": bool(dsr_v > 0.95),
        "8 |corr gold| <0.15": bool(abs(mv["corr_gold"]) < 0.15),
    }
    passed = all(cond.values())
    surprise = bool((mv["sharpe"] or 0) > 3 or tails(best_side(P[PRIMARY]).query("fold in @VAL_FOLDS"))["top5%_gross"] > 0.2)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 250)
        pd.set_option("display.max_columns", 40)
        print(f"E4 evaluation. plan sha {plan_sha[:12]}, commit {git_commit()[:12]}. H=30 m=1.5. "
              f"DEV-OOS days {len(days['DEV-OOS'])}, VAL days {len(days['VAL'])}")
        print("\ncalibration params per fold (from the inner holdout):")
        print(pd.DataFrame(params).T.round(4).to_string())
        drop = ["top10_share_by_year"]
        for grp in ("DEV-OOS", "VAL"):
            print(f"\n=== configurations, P1 (mu - c_hat > 0), {grp} ===")
            print(pd.DataFrame({k: v[grp] for k, v in M.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
            print(f"\n--- references, {grp} ---")
            print(pd.DataFrame({k: v[grp] for k, v in RM.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
        print("\n=== calibration: deciles of mu -> [mean mu, mean actual r_gross]; weighted abs error ===")
        e2c = e2p.assign(mu=e2p["pred"])
        for k, p in [("E2 uncalibrated", e2c)] + list(P.items()):
            for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS)):
                dl, err = calibration(p[p.fold.isin(fl)])
                print(f"{k:22s} {grp:8s} err={err:.4f} top3 deciles={dl[-3:]}")
        print("\nquantile coverage (share of r_gross <= predicted quantile; target 0.25/0.50/0.75):")
        for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS)):
            cov = {}
            for k in ("q25", "q50", "q75"):
                q = pd.concat([rd(k, f, "test").assign(fold=f) for f, _, _ in FOLDS])
                q = q[q.fold.isin(fl)].merge(meta[["g", "side", "r_gross"]], on=["g", "side"])
                cov[k] = round(float((q.r_gross <= q.pred).mean()), 4)
            print(f"  {grp}: {cov}")
        print("\n=== tails (descriptive, top q% by edge within fold) ===")
        tl = {(k, grp): tails(best_side(p[p.fold.isin(fl) & np.isfinite(p.edge)]))
              for k, p in P.items() for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}
        print(pd.DataFrame(tl).T.drop(columns=["decile_gross"]).astype(float).round(4).to_string())
        print(f"\n=== acceptance: {PRIMARY}, P1 ===")
        for k, v in cond.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        print(f"  matched-random edge cells: { {k: round(v, 4) for k, v in cells.items()} }")
        print(f"  VAL daily mean CI95: ({ci_val[0]:.4f}, {ci_val[1]:.4f}); vs control: ({ci_ctrl[0]:.4f}, {ci_ctrl[1]:.4f})")
        print(f"  improvement over E2 primary, VAL daily CI95: ({ci_e2[0]:.4f}, {ci_e2[1]:.4f})")
        print(f"  VAL year sums: {yr_sum.round(2).to_dict()}; top10 shares: {yrs}")
        print(f"  DSR={dsr_v:.4f} (N={len(sr_trials)}, SR trials daily={np.round(sr_trials, 4).tolist()})")
        print(f"  VERDICT: {'PASS' if passed else 'FAIL'}; surprise flag (leak suspicion): {surprise}")
        allT = {**{f"E2 {k}": v for k, v in e2_T.items()}, **T}
        oos = pd.concat({c: daily_series(v, days["DEV-OOS"].append(days["VAL"])) for c, v in allT.items()}, axis=1)
        print(f"\nPBO (CSCV, 8 blocks, 14 configs, 2019-2025H1): {pbo(oos):.3f}")
        tp2 = tp.assign(year=pd.DatetimeIndex(tp.tday).year)
        print("\nC1 trades by year:")
        print(tp2.groupby("year").agg(n=("r_net", "size"), net=("r_net", "mean"), gross=("r_gross", "mean"),
                                       c_hat=("c_hat", "mean")).round(4).T.to_string())
        print(f"\nseconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "e4_eval.txt").write_text(text, encoding="utf-8")
    verdict = {"plan_sha256": plan_sha, "commit": git_commit(), "verdict": "PASS" if passed else "FAIL",
               "conditions": cond, "surprise_flag": surprise, "dsr": dsr_v, "cells": cells,
               "ci_val": ci_val, "ci_vs_control": ci_ctrl, "ci_vs_e2": ci_e2}
    (REPORTS / "e4_verdict.json").write_text(json.dumps(verdict, indent=2, default=str), encoding="utf-8")
    log_run("E4_eval", "ok", plan=plan_sha[:12], verdict=verdict["verdict"], surprise=surprise)
    print(text)


if __name__ == "__main__":
    main()
