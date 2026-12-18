"""E3 evaluation: per-config calibration, selector S12 with second-stage calibration, fixed horizons,
references, acceptance (plan: gold_ai/plans/E3_PLAN.md sections 4-9).

Run after e3_train: python -m gold_ai.experiments.e3_eval -> gold_ai/reports/e3_eval.txt, e3_verdict.json
VAL is evaluated once; nothing here is tuned on the output.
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
from ..settings import REPORTS
from .e2_data import DEV_OOS, FOLDS, VAL_FOLDS, load_rows
from .e2_eval import CONFIGS as E2_CONFIGS, META, by_group, preds as e2_preds
from .e2_metrics import (best_side, block_boot_ci, daily_series, dsr, matched_random_edge, pbo, policy_p1, tails)
from .e3_train import CONFIGS, OUT, PLAN, base_frames, config_rows, tag

KEEP = ["g", "side", "r_gross", "r_net", "r_net_x2", "c_hat", "tday", "t_dec", "month", "fold", "H", "m"]
PRIMARY = "S12 selector"
FOLD_DT = pd.CategoricalDtype(["", *[f for f, _, _ in FOLDS]])
MONTH_DT = pd.CategoricalDtype([str(p) for p in pd.period_range("2016-01", "2025-12", freq="M")])
TAG_DT = pd.CategoricalDtype([tag(h, m) for h, m in CONFIGS])


def _rd(kind, t, f, where):
    return pd.read_parquet(OUT / f"{kind}_{t}__{f}__{where}.parquet")


def calibrated(kind: str, h: int, m: float, rows: pd.DataFrame):
    """Per fold: linear calibration from the inner holdout, applied to inner and test predictions.
    Returns (test rows with mu/edge, inner rows with mu/edge/fold_for, params)."""
    t = tag(h, m)
    y = rows.set_index(["g", "side"])
    test, inner, par = [], [], {}
    for f, _, _ in FOLDS:
        pi, pt = _rd(kind, t, f, "inner"), _rd(kind, t, f, "test")
        xi = pi.join(y[["r_gross", "c_hat"]], on=["g", "side"])
        b, a = np.polyfit(xi["pred"].to_numpy(np.float64), xi["r_gross"].to_numpy(np.float64), 1)
        par[f] = (round(a, 4), round(b, 4))
        xi["mu"] = a + b * xi["pred"]
        xi["edge"] = xi["mu"] - xi["c_hat"]
        xi["fold_for"] = pd.Series(f, index=xi.index).astype(FOLD_DT)
        xi["mu"], xi["edge"] = xi["mu"].astype(np.float32), xi["edge"].astype(np.float32)
        inner.append(xi[["g", "side", "mu", "edge", "r_gross", "c_hat", "fold_for"]].assign(H=h, m=m))
        xt = pt.join(y[[c for c in KEEP if c not in ("g", "side")]], on=["g", "side"])
        xt["mu"] = a + b * xt["pred"]
        xt["edge"] = (xt["mu"] - xt["c_hat"]).astype(np.float32)
        xt["mu"] = xt["mu"].astype(np.float32)
        test.append(xt)
    return pd.concat(test, ignore_index=True), pd.concat(inner, ignore_index=True), par


def select(test: pd.DataFrame, inner: pd.DataFrame):
    """Best (config, side) per decision by edge; second-stage calibration from the inner holdout."""
    def pick(x):
        return x.sort_values(["g", "edge"], ascending=[True, False]).drop_duplicates("g")
    out, par = [], {}
    for f, _, _ in FOLDS:
        si = pick(inner[inner.fold_for == f])
        b2, a2 = np.polyfit(si["mu"].to_numpy(np.float64), si["r_gross"].to_numpy(np.float64), 1)
        par[f] = (round(a2, 4), round(b2, 4))
        st = pick(test[test.fold == f]).copy()
        st["mu_sel"] = st["mu"]
        st["pred"] = a2 + b2 * st["mu"]                      # second-stage calibrated expectation
        st["edge"] = st["pred"] - st["c_hat"]
        out.append(st)
    s = pd.concat(out, ignore_index=True)
    return s[s.edge > 0], s, par


def other_daily() -> dict:
    """Daily net R of the 8 E2 and 6 E4 configurations (P1), for DSR N and PBO. Frees its data."""
    from .e4_eval import build as e4_build
    df2, _ = load_rows()
    meta = df2.loc[df2.fold != "", META].copy()
    meta["cdec"] = meta.groupby("fold")["c_hat"].transform(lambda s: pd.qcut(s.rank(method="first"), 10, labels=False))
    alldays = pd.DatetimeIndex(np.sort(meta["tday"].unique()))
    out = {f"E2 {c}": daily_series(policy_p1(e2_preds(j, meta)), alldays) for c, j in E2_CONFIGS.items()}
    S, _, _ = e4_build(df2, meta)
    out.update({f"E4 {k}": daily_series(policy_p1(v), alldays) for k, v in S.items()})
    del df2, meta, S
    gc.collect()
    return out


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("E3_eval", "started", plan=plan_sha[:12], commit=git_commit())
    oth_daily = other_daily()                                         # E2 (8) + E4 (6), computed first (memory)
    g, F, Fs = base_frames()
    b = prepare_bars(load_m1())
    gold_day = b.groupby("tday").apply(lambda x: x["close"].iloc[-1] - x["open"].iloc[0])
    gold_day.index = pd.to_datetime(gold_day.index)

    TEST, INNER, CT, CI, PAR, ROWS = [], [], [], [], {}, {}
    for h, m in CONFIGS:
        rows = config_rows(h, m, g, F, Fs, with_x=False)[KEEP]
        rows["fold"], rows["month"] = rows["fold"].astype(FOLD_DT), rows["month"].astype(MONTH_DT)
        rows["H"], rows["m"] = rows["H"].astype(np.int16), rows["m"].astype(np.float32)
        te, inn, par = calibrated("mean", h, m, rows)
        TEST.append(te)
        INNER.append(inn)
        PAR[tag(h, m)] = par
        if m == 1.5:
            cte, cin, cpar = calibrated("ctrl", h, m, rows)
            CT.append(cte)
            CI.append(cin)
            PAR["ctrl_" + tag(h, m)] = cpar
            ROWS[h] = rows[rows.fold != ""]
    test, inner = pd.concat(TEST, ignore_index=True), pd.concat(INNER, ignore_index=True)
    del TEST, INNER, F, Fs, b, g
    gc.collect()
    test["tagc"] = pd.Series([tag(h, m) for h, m in zip(test.H, test.m)], index=test.index).astype(TAG_DT)
    dec = test.groupby(["tagc", "fold"], observed=True)["c_hat"].transform(
        lambda s: pd.qcut(s.rank(method="first"), 10, labels=False))
    test["cdec"] = (test["tagc"].cat.codes.astype(np.int32) * 10 + dec).astype(np.int32)   # config x c_hat decile
    days = {grp: pd.DatetimeIndex(np.sort(test.loc[test.fold.isin(fl), "tday"].unique()))
            for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}

    T, extra = {}, {}
    T[PRIMARY], s_all, par2 = select(test, inner)
    m15 = test.m == 1.5
    s4, _, par2_4 = select(test[m15], inner[inner.m == 1.5])
    ctl, cin = pd.concat(CT, ignore_index=True), pd.concat(CI, ignore_index=True)
    del CT, CI
    ctl = ctl.merge(test[m15][["g", "side", "H", "cdec"]], on=["g", "side", "H"], how="left")
    c4, _, par2_c = select(ctl, cin)
    for h in (15, 30, 60, 120):
        T[f"F{h} (H{h} m1.5)"] = policy_p1(test[(test.H == h) & m15])
    rng = np.random.default_rng(0)
    code = test["tagc"].cat.codes
    pairs = pd.DataFrame({"g": test["g"].to_numpy(), "c": code.to_numpy()}).drop_duplicates()
    pairs["r"] = rng.random(len(pairs))
    chosen = pairs.sort_values("r").drop_duplicates("g", keep="last").set_index("g")["c"]
    rr = test[code.to_numpy() == chosen.reindex(test["g"]).to_numpy()]                 # one random config per decision
    T["R12 random config"] = policy_p1(rr)
    M = {k: by_group(v, days, gold_day) for k, v in T.items()}
    ref = {"S4 (S12 with m=1.5 only)": s4, "control S4 (calibrated, same selector)": c4}
    r120 = ROWS[120]
    rnd = pd.Series(rng.choice([1, -1], r120.g.nunique()), index=np.sort(r120.g.unique()))
    one = r120[r120.side.to_numpy() == rnd.reindex(r120.g).to_numpy()]
    ref["cost filter H120 m1.5, random side"] = pd.concat(
        [one[one.fold == f].nsmallest(int((T[PRIMARY].fold == f).sum()), "c_hat") for f, _, _ in FOLDS])
    ref["always BUY H60 m1.5"], ref["always SELL H60 m1.5"] = ROWS[60][ROWS[60].side == 1], ROWS[60][ROWS[60].side == -1]
    RM = {k: by_group(v, days, gold_day) for k, v in ref.items()}
    fixed12 = {}
    for tg, x in test.groupby("tagc"):
        tr = policy_p1(x)
        fixed12[tg] = tr.groupby(pd.DatetimeIndex(tr.tday).year).r_net.mean().round(4).to_dict() | {"n/day VAL": round(
            (tr.fold.isin(VAL_FOLDS)).sum() / len(days["VAL"]), 1)}

    # ---- acceptance on S12
    tp, mv, md = T[PRIMARY], M[PRIMARY]["VAL"], M[PRIMARY]["DEV-OOS"]
    cells = {}
    for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS)):
        for side, sn in ((1, "BUY"), (-1, "SELL")):
            s = tp[tp.fold.isin(fl) & (tp.side == side)]
            cells[f"{grp}/{sn}"] = matched_random_edge(s, test[test.fold.isin(fl)]) if len(s) else np.nan
    dval = lambda tr: daily_series(tr[tr.fold.isin(VAL_FOLDS)], days["VAL"]).to_numpy()  # noqa: E731
    dv = dval(tp)
    ci_val, ci_ctrl = block_boot_ci(dv), block_boot_ci(dval(s4) - dval(c4))
    ci_f30 = block_boot_ci(dv - dval(T["F30 (H30 m1.5)"]))
    alldays = days["DEV-OOS"].append(days["VAL"])
    del inner, cin, ctl
    gc.collect()
    e3_daily = {f"E3 {k}": daily_series(v, alldays) for k, v in T.items()}
    oos = pd.concat({**{k: v.reindex(alldays, fill_value=0.0) for k, v in oth_daily.items()}, **e3_daily}, axis=1)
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
        "5 S4 beats calibrated control S4, CI>0": bool(ci_ctrl[0] > 0),
        "6 VAL median day>=0 & each year >0 with top10<50%": bool(
            mv["median_day"] >= 0 and all(yr_sum.get(y, 0) > 0 and (yrs.get(y) or 9) < 0.5 for y in (2024, 2025))),
        f"7 DSR>0.95 (N={len(sr_trials)})": bool(dsr_v > 0.95),
        "8 |corr gold| <0.15": bool(abs(mv["corr_gold"]) < 0.15),
    }
    passed = all(cond.values())
    top5 = max(tails(best_side(x[x.fold.isin(VAL_FOLDS)]))["top5%_gross"] for _, x in test.groupby("tagc"))
    surprise = bool((mv["sharpe"] or 0) > 3 or top5 > 0.2)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 250)
        pd.set_option("display.max_columns", 40)
        print(f"E3 evaluation. plan sha {plan_sha[:12]}, commit {git_commit()[:12]}. "
              f"DEV-OOS days {len(days['DEV-OOS'])}, VAL days {len(days['VAL'])}")
        print("\nper-config calibration (a, b) by fold:")
        print(pd.DataFrame(PAR).T.to_string())
        print(f"\nsecond-stage (a', b') S12: {par2}\nS4: {par2_4}\ncontrol S4: {par2_c}")
        drop = ["top10_share_by_year"]
        for grp in ("DEV-OOS", "VAL"):
            print(f"\n=== configurations, {grp} ===")
            print(pd.DataFrame({k: v[grp] for k, v in M.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
            print(f"\n--- references, {grp} ---")
            print(pd.DataFrame({k: v[grp] for k, v in RM.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
        print("\n=== all 12 fixed configs, P1 (mu - c_hat > 0): mean r_net per trade by year (descriptive) ===")
        print(pd.DataFrame(fixed12).T.to_string())
        print("\n=== S12 chosen configs by year (share of trades) ===")
        print(pd.crosstab(pd.DatetimeIndex(tp.tday).year, tp.tagc, normalize="index").round(3).to_string())
        st = np.sort(np.r_[tp.t_dec.astype("int64").to_numpy(), (tp.t_dec + pd.to_timedelta(tp.H.astype(int), "m")).astype("int64").to_numpy()])
        ev = np.r_[np.ones(len(tp)), -np.ones(len(tp))][np.argsort(np.r_[tp.t_dec.astype("int64").to_numpy(),
                                                                      (tp.t_dec + pd.to_timedelta(tp.H.astype(int), "m")).astype("int64").to_numpy()], kind="stable")]
        conc = np.cumsum(ev)
        print(f"\nS12 open positions (nominal window): mean while >0 = {conc[conc > 0].mean():.2f}, max = {conc.max():.0f}")
        print("\n=== calibration error (weighted |mean mu - mean r_gross| over deciles), VAL ===")
        for tg, x in test[test.fold.isin(VAL_FOLDS)].groupby("tagc"):
            dq = pd.qcut(x.mu.rank(method="first"), 10, labels=False)
            gq = x.groupby(dq).agg(mu=("mu", "mean"), a=("r_gross", "mean"))
            print(f"  {tg}: {float((gq.mu - gq.a).abs().mean()):.4f}")
        sv = s_all[s_all.fold.isin(VAL_FOLDS)]
        for col in ("mu_sel", "pred"):
            dq = pd.qcut(sv[col].rank(method="first"), 10, labels=False)
            gq = sv.groupby(dq).agg(mu=(col, "mean"), a=("r_gross", "mean"))
            print(f"  S12 chosen, {'before' if col == 'mu_sel' else 'after'} 2nd stage: {float((gq.mu - gq.a).abs().mean()):.4f}")
        print(f"\n=== acceptance: {PRIMARY} ===")
        for k, v in cond.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        print(f"  matched-random edge cells: { {k: round(v, 4) for k, v in cells.items()} }")
        print(f"  VAL daily mean CI95: ({ci_val[0]:.4f}, {ci_val[1]:.4f}); S4 vs control: ({ci_ctrl[0]:.4f}, {ci_ctrl[1]:.4f})")
        print(f"  S12 minus F30, VAL daily CI95: ({ci_f30[0]:.4f}, {ci_f30[1]:.4f})")
        print(f"  VAL year sums: {yr_sum.round(2).to_dict()}; top10 shares: {yrs}")
        print(f"  DSR={dsr_v:.4f} (N={len(sr_trials)})")
        print(f"  VERDICT: {'PASS' if passed else 'FAIL'}; surprise flag: {surprise} (max top5% gross VAL over configs {top5:.4f})")
        print(f"\nPBO (CSCV, 8 blocks, {oos.shape[1]} configs, 2019-2025H1): {pbo(oos):.3f}")
        tp2 = tp.assign(year=pd.DatetimeIndex(tp.tday).year)
        print("\nS12 trades by year:")
        print(tp2.groupby("year").agg(n=("r_net", "size"), net=("r_net", "mean"), gross=("r_gross", "mean"),
                                       c_hat=("c_hat", "mean")).round(4).T.to_string())
        print(f"\nseconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "e3_eval.txt").write_text(text, encoding="utf-8")
    verdict = {"plan_sha256": plan_sha, "commit": git_commit(), "verdict": "PASS" if passed else "FAIL",
               "conditions": cond, "surprise_flag": surprise, "dsr": dsr_v, "cells": cells,
               "ci_val": ci_val, "ci_s4_vs_control": ci_ctrl, "ci_vs_f30": ci_f30}
    (REPORTS / "e3_verdict.json").write_text(json.dumps(verdict, indent=2, default=str), encoding="utf-8")
    log_run("E3_eval", "ok", plan=plan_sha[:12], verdict=verdict["verdict"], surprise=surprise)
    print(text)


if __name__ == "__main__":
    main()
