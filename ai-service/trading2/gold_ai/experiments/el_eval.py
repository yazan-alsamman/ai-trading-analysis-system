"""EL evaluation (plan: gold_ai/plans/EL_PLAN.md sections 5-10).

Per config: linear calibration from the inner holdout, policy P1 (mu - c_hat > 0, best side, one trade per decision).
Acceptance on L-inf-B. References: matched random, calibrated control, cost filter, always BUY/SELL, E4-C1, LEVELS
(book cut at 2025-06-30). DSR over 26 configurations (E2 8 + E4 6 + E3 6 + EL 6), PBO over the same.
Run after el_train: python -m gold_ai.experiments.el_eval -> gold_ai/reports/el_eval.txt, el_verdict.json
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
from .common import decisions
from .e2_data import DEV_OOS, FOLDS, VAL_FOLDS
from .e2_eval import by_group
from .e2_metrics import best_side, block_boot_ci, daily_series, dsr, matched_random_edge, pbo, policy_p1, tails
from .el_train import CONFIGS, OUT, PLAN, rows, tag

PRIMARY = "Linf-B"
LEVELS_BOOK = PKG.parent / "research" / "trials" / "out" / "t12_engine_trades.parquet"
LEVELS_CUT = pd.Timestamp("2025-06-30")
KEEP = ["g", "side", "r_gross", "r_net", "r_net_x2", "c_hat", "cost_r", "tday", "t_dec", "t_exit", "held", "reason",
        "month", "fold"]


def e3_daily() -> dict:
    """Daily net R of the 6 E3 configurations, rebuilt exactly as in e3_eval (for DSR N and PBO)."""
    g, F, Fs = E3.base_frames()
    TEST, INNER = [], []
    for h, m in E3.CONFIGS:
        r = E3.config_rows(h, m, g, F, Fs, with_x=False)[E3.KEEP]
        r["fold"], r["month"] = r["fold"].astype(E3.FOLD_DT), r["month"].astype(E3.MONTH_DT)
        r["H"], r["m"] = r["H"].astype(np.int16), r["m"].astype(np.float32)
        te, inn, _ = E3.calibrated("mean", h, m, r)
        TEST.append(te)
        INNER.append(inn)
    del F, Fs
    gc.collect()
    test, inner = pd.concat(TEST, ignore_index=True), pd.concat(INNER, ignore_index=True)
    del TEST, INNER
    test["tagc"] = pd.Series([E3.tag(h, m) for h, m in zip(test.H, test.m)], index=test.index).astype(E3.TAG_DT)
    alldays = pd.DatetimeIndex(np.sort(test["tday"].unique()))
    T = {"S12 selector": E3.select(test, inner)[0]}
    m15 = test.m == 1.5
    for h in (15, 30, 60, 120):
        T[f"F{h} (H{h} m1.5)"] = policy_p1(test[(test.H == h) & m15])
    rng = np.random.default_rng(0)
    code = test["tagc"].cat.codes
    pairs = pd.DataFrame({"g": test["g"].to_numpy(), "c": code.to_numpy()}).drop_duplicates()
    pairs["r"] = rng.random(len(pairs))
    chosen = pairs.sort_values("r").drop_duplicates("g", keep="last").set_index("g")["c"]
    T["R12 random config"] = policy_p1(test[code.to_numpy() == chosen.reindex(test["g"]).to_numpy()])
    out = {f"E3 {k}": daily_series(v, alldays) for k, v in T.items()}
    del test, inner, T
    gc.collect()
    return out


def calibrated(kind: str, t: str, rw: pd.DataFrame):
    y = rw.set_index(["g", "side"])
    keep = [c for c in KEEP if c not in ("g", "side")]
    test, par = [], {}
    for f, _, _ in FOLDS:
        pi = pd.read_parquet(OUT / f"{kind}_{t}__{f}__inner.parquet")
        pt = pd.read_parquet(OUT / f"{kind}_{t}__{f}__test.parquet")
        xi = pi.join(y[["r_gross"]], on=["g", "side"])
        if xi["r_gross"].isna().any():
            raise RuntimeError(f"inner holdout rows without labels: {t} {f}")
        b, a = np.polyfit(xi["pred"].to_numpy(np.float64), xi["r_gross"].to_numpy(np.float64), 1)
        par[f] = (round(float(a), 4), round(float(b), 4))
        xt = pt.join(y[keep], on=["g", "side"])
        xt["mu"] = (a + b * xt["pred"]).astype(np.float32)
        xt["edge"] = (xt["mu"] - xt["c_hat"]).astype(np.float32)
        xt = xt.rename(columns={"pred": "pred_raw"})
        xt["pred"] = xt["mu"]                       # tails() reports the calibrated expectation
        test.append(xt)
    x = pd.concat(test, ignore_index=True)
    x["cdec"] = x.groupby("fold")["c_hat"].transform(lambda s: pd.qcut(s.rank(method="first"), 10, labels=False))
    return x, par


def one_at_a_time(tr: pd.DataFrame) -> pd.DataFrame:
    """Secondary policy P1-one: take a signal only if no trade is open."""
    tr = tr.sort_values("t_dec")
    keep, free = [], pd.Timestamp.min.tz_localize("UTC")
    for k, (t0, t1) in enumerate(zip(tr["t_dec"], tr["t_exit"])):
        if t0 >= free:
            keep.append(k)
            free = t1
    return tr.iloc[keep]


def concurrency(tr: pd.DataFrame) -> tuple[float, int]:
    a = tr["t_dec"].astype("int64").to_numpy()
    z = tr["t_exit"].astype("int64").to_numpy()
    ev = np.r_[np.ones(len(a)), -np.ones(len(z))][np.argsort(np.r_[a, z], kind="stable")]
    c = np.cumsum(ev)
    return (float(c[c > 0].mean()) if (c > 0).any() else 0.0), int(c.max() if len(c) else 0)


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("EL_eval", "started", plan=plan_sha[:12], commit=git_commit())
    oth = E3.other_daily()                                  # E2 (8) + E4 (6)
    oth.update(e3_daily())                                  # E3 (6)
    b = prepare_bars(load_m1())
    gold_day = b.groupby("tday").apply(lambda x: x["close"].iloc[-1] - x["open"].iloc[0])
    gold_day.index = pd.to_datetime(gold_day.index)
    del b
    gc.collect()

    g = decisions()
    g = g[g["period"].isin(["DEV", "VAL"])]
    P, PAR, BASE = {}, {}, {}
    for m in (np.inf, 3.0, 2.0):
        full = rows(m, g)[KEEP]                     # inner holdouts reach back before 2019 (fold "")
        BASE[m] = full[full["fold"] != ""].reset_index(drop=True)
        for arm in ("B", "A"):
            t = tag(m, arm)
            P[t], PAR[t] = calibrated("mean", t, full)
        if not np.isfinite(m):
            ctl, PAR["control Linf-B"] = calibrated("ctrl", PRIMARY, full)
        del full
    days = {grp: pd.DatetimeIndex(np.sort(BASE[np.inf].loc[BASE[np.inf].fold.isin(fl), "tday"].unique()))
            for grp, fl in (("DEV-OOS", DEV_OOS), ("VAL", VAL_FOLDS))}
    alldays = days["DEV-OOS"].append(days["VAL"])

    T = {k: policy_p1(v) for k, v in P.items()}
    M = {k: by_group(v, days, gold_day) for k, v in T.items()}
    tp = T[PRIMARY]
    ref = {"control Linf-B (calibrated)": policy_p1(ctl), "P1-one (Linf-B, one open trade)": one_at_a_time(tp)}
    rng = np.random.default_rng(0)
    base = BASE[np.inf]
    rnd = pd.Series(rng.choice([1, -1], base.g.nunique()), index=np.sort(base.g.unique()))
    one = base[base.side.to_numpy() == rnd.reindex(base.g).to_numpy()]
    ref["cost filter Linf, random side"] = pd.concat(
        [one[one.fold == f].nsmallest(int((tp.fold == f).sum()), "c_hat") for f, _, _ in FOLDS])
    ref["always BUY Linf"], ref["always SELL Linf"] = base[base.side == 1], base[base.side == -1]
    RM = {k: by_group(v, days, gold_day) for k, v in ref.items()}

    # LEVELS (descriptive): weighted net R per day, book cut at 2025-06-30
    lv = pd.read_parquet(LEVELS_BOOK)
    lv = lv[(lv["src"] == "P1") & (pd.to_datetime(lv["day"]) <= LEVELS_CUT)]
    lv_day = lv.groupby(pd.to_datetime(lv["day"]))["pnl"].sum()
    lev = {}
    for grp in ("DEV-OOS", "VAL"):
        d_lv = lv_day.reindex(days[grp], fill_value=0.0)
        d_pr = daily_series(tp[tp.fold.isin(DEV_OOS if grp == "DEV-OOS" else VAL_FOLDS)], days[grp])
        sh = lambda d: d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else np.nan  # noqa: E731
        lev[grp] = {"LEVELS trades": int(lv[pd.to_datetime(lv["day"]).isin(days[grp])].shape[0]),
                    "LEVELS sharpe": sh(d_lv), "LEVELS total R": d_lv.sum(), "LEVELS pos_days%": (d_lv > 0).mean() * 100,
                    "Linf-B sharpe": sh(d_pr), "corr daily (Linf-B, LEVELS)": d_pr.corr(d_lv),
                    "LEVELS days unmatched": int((~lv_day.index.isin(days[grp]) & lv_day.index.isin(
                        pd.date_range(days[grp][0], days[grp][-1]))).sum())}

    # acceptance on Linf-B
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
    ci_ctrl = block_boot_ci(dv - dval(ref["control Linf-B (calibrated)"]))
    ci_ba = {"VAL": block_boot_ci(dv - dval(T["Linf-A"])), "DEV-OOS": block_boot_ci(ddev(tp) - ddev(T["Linf-A"]))}
    el_daily = {f"EL {k}": daily_series(v, alldays) for k, v in T.items()}
    oos = pd.concat({**{k: v.reindex(alldays, fill_value=0.0) for k, v in oth.items()}, **el_daily}, axis=1)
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
    surprise = bool((mv["sharpe"] or 0) > 3 or top5 > 0.4)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 250)
        pd.set_option("display.max_columns", 40)
        print(f"EL evaluation. plan sha {plan_sha[:12]}, commit {git_commit()[:12]}. "
              f"DEV-OOS days {len(days['DEV-OOS'])}, VAL days {len(days['VAL'])}")
        print("\ncalibration (a, b) by fold:")
        print(pd.DataFrame(PAR).T.to_string())
        drop = ["top10_share_by_year"]
        for grp in ("DEV-OOS", "VAL"):
            print(f"\n=== configurations (P1), {grp} ===")
            print(pd.DataFrame({k: v[grp] for k, v in M.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
            print(f"\n--- references, {grp} ---")
            print(pd.DataFrame({k: v[grp] for k, v in RM.items()}).T.drop(columns=drop).astype(float).round(4).to_string())
        e4k = [k for k in oth if k.startswith("E4 C1")]
        for k in e4k:
            d = oth[k].reindex(days["VAL"], fill_value=0.0)
            print(f"\nE4-C1 reference ({k}) VAL daily sharpe: {d.mean() / d.std() * np.sqrt(252):.3f}, total R {d.sum():.1f}")
        print("\n=== LEVELS (descriptive; book src=P1 cut at 2025-06-30; pnl = weighted net R incl. its slippage) ===")
        print(pd.DataFrame(lev).T.round(3).to_string())
        print("\n=== selected trades: exit reasons, holding, concurrency (VAL) ===")
        for k, v in T.items():
            x = v[v.fold.isin(VAL_FOLDS)]
            if not len(x):
                continue
            mc, mx = concurrency(x)
            print(f"  {k}: reasons {x.reason.value_counts(normalize=True).round(3).to_dict()}, "
                  f"held median {x.held.median():.0f}m, open positions mean {mc:.1f} max {mx}")
        print("\n=== calibration error (weighted |mean mu - mean r_gross| over deciles), VAL ===")
        for k, v in P.items():
            x = v[v.fold.isin(VAL_FOLDS)]
            dq = pd.qcut(x.mu.rank(method="first"), 10, labels=False)
            gq = x.groupby(dq).agg(mu=("mu", "mean"), a=("r_gross", "mean"))
            print(f"  {k}: {float((gq.mu - gq.a).abs().mean()):.4f}  top decile mu {gq.mu.iloc[-1]:.4f} actual {gq.a.iloc[-1]:.4f}")
        print("\n=== tails (descriptive, top q% of decisions by edge within fold) ===")
        print(pd.DataFrame({(k, grp): {kk: vv for kk, vv in TL[k][grp].items() if kk != "decile_gross"}
                            for k in TL for grp in TL[k]}).T.astype(float).round(4).to_string())
        imp = pd.read_parquet(OUT / "importance_B.parquet")
        from ..features.breaks import NAMES as BRK
        share = imp.loc[BRK].sum() / imp.sum()
        print(f"\nbreak-feature share of total gain (arm B, mean over folds/configs): {share.mean():.3f}")
        print(imp.loc[BRK].div(imp.sum(), axis=1).mean(axis=1).sort_values(ascending=False).round(4).to_string())
        print(f"\nB minus A (Linf), daily CI95: VAL {tuple(round(x, 4) for x in ci_ba['VAL'])}, "
              f"DEV-OOS {tuple(round(x, 4) for x in ci_ba['DEV-OOS'])}")
        print(f"\n=== acceptance: {PRIMARY} ===")
        for k, v in cond.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        print(f"  matched-random edge cells: { {k: round(v, 4) for k, v in cells.items()} }")
        print(f"  VAL daily mean CI95: ({ci_val[0]:.4f}, {ci_val[1]:.4f}); vs control: ({ci_ctrl[0]:.4f}, {ci_ctrl[1]:.4f})")
        print(f"  VAL year sums: {yr_sum.round(2).to_dict()}; top10 shares: {yrs}")
        print(f"  DSR={dsr_v:.4f} (N={len(sr_trials)})")
        print(f"  VERDICT: {'PASS' if passed else 'FAIL'}; surprise flag: {surprise} (max top5% gross VAL {top5:.4f})")
        print(f"\nPBO (CSCV, 8 blocks, {oos.shape[1]} configs, 2019-2025H1): {pbo(oos):.3f}")
        tp2 = tp.assign(year=pd.DatetimeIndex(tp.tday).year)
        print("\nLinf-B trades by year:")
        print(tp2.groupby("year").agg(n=("r_net", "size"), net=("r_net", "mean"), gross=("r_gross", "mean"),
                                       c_hat=("c_hat", "mean"), buy_share=("side", lambda s: (s > 0).mean()))
              .round(4).T.to_string())
        print(f"\nseconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "el_eval.txt").write_text(text, encoding="utf-8")
    verdict = {"plan_sha256": plan_sha, "commit": git_commit(), "verdict": "PASS" if passed else "FAIL",
               "conditions": cond, "surprise_flag": surprise, "dsr": dsr_v, "cells": cells, "ci_val": ci_val,
               "ci_vs_control": ci_ctrl, "ci_B_minus_A": ci_ba, "levels": lev}
    (REPORTS / "el_verdict.json").write_text(json.dumps(verdict, indent=2, default=str), encoding="utf-8")
    log_run("EL_eval", "ok", plan=plan_sha[:12], verdict=verdict["verdict"], surprise=surprise)
    print(text)


if __name__ == "__main__":
    main()
