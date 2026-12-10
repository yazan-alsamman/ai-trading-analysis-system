"""Prototype of the filter protocol on placeholder events (DEV only).

  python research/design/filter/run_prototype.py            # main run (lgb, lr, lgb_reg)
  python research/design/filter/run_prototype.py --control  # shuffled-label control
  python research/design/filter/run_prototype.py --variant lcb|platt|noweight|rolling
Outputs in research/design/filter/output/.
"""
import argparse
import sys
import time
from pathlib import Path

import warnings

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pipeline import (Config, calib_z, ece, resolved_outcome_features, side_align, summarize,  # noqa: E402
                      walk_forward)
from pseudo_events import build_pseudo_events  # noqa: E402

OUT = HERE / "output"
pd.set_option("display.width", 200)
warnings.filterwarnings("ignore")


def load():
    pe, px = OUT / "pseudo_events.parquet", OUT / "pseudo_X.parquet"
    if pe.exists():
        ev, X = pd.read_parquet(pe), pd.read_parquet(px)
    else:
        ev, X = build_pseudo_events()
        ev.to_parquet(pe)
        X.to_parquet(px)
    assert ev["t"].max() < pd.Timestamp("2024-01-01"), "DEV only"
    F = side_align(X, ev["side"].to_numpy())
    F = pd.concat([F, ev[["ev_cost_r"]], resolved_outcome_features(ev)], axis=1)
    return ev, F


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--control", action="store_true")
    ap.add_argument("--variant", default="main")
    ap.add_argument("--models", default="lgb,lr,lgb_reg")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    t0 = time.time()
    ev, F = load()
    print(f"events {len(ev):,}  features {F.shape[1]}  ({time.time()-t0:.0f}s)")
    cfg = Config(seed=a.seed)
    if a.variant == "lcb":
        cfg.thr_mode = "lcb"
    elif a.variant == "platt":
        cfg.calib = "platt"
    elif a.variant == "noweight":
        cfg.use_weights = False
    elif a.variant == "rolling":
        cfg.window_years = 3
    elif a.variant == "annual":
        cfg.retrain = "YS"
    tag = (f"control_s{a.seed}" if a.seed != 7 else "control") if a.control else a.variant
    models = tuple(a.models.split(","))
    oos, ft = walk_forward(ev, F, cfg, models=models, shuffle_control=a.control)
    oos.to_parquet(OUT / f"oos_{tag}.parquet")
    ft.to_csv(OUT / f"folds_{tag}.csv", index=False)

    lines = [f"variant={tag} cfg: retrain={cfg.retrain} thr={cfg.thr_mode} calib={cfg.calib} "
             f"weights={cfg.use_weights} window={cfg.window_years}", ""]
    base = summarize(oos, np.ones(len(oos), bool))
    lines.append("ALL candidates      " + fmt(base))
    for m in models:
        lines.append(f"{m:8s} selected     " + fmt(summarize(oos, oos[f'sel_{m}'].to_numpy())))
    lines.append("")
    # per-year at the chosen thresholds
    yr = oos["t"].dt.year
    for m in models:
        for y in sorted(yr.unique()):
            k = (yr == y).to_numpy()
            lines.append(f"{m:8s} {y}  " + fmt(summarize(oos[k], oos.loc[k, f'sel_{m}'].to_numpy()))
                         + f"   all r {oos.loc[k, 'r'].mean():+.3f} win {oos.loc[k, 'win'].mean():.3f}")
        lines.append("")
    # grades
    for m in models:
        for g in ("A", "B", "C"):
            k = (oos[f"grade_{m}"] == g).to_numpy()
            if k.any():
                lines.append(f"{m:8s} grade {g}  " + fmt(summarize(oos, k)))
        lines.append("")
    # calibration quality OOS
    for m in models:
        if m == "lgb_reg":
            continue
        p, y = oos[f"p_{m}"].to_numpy(), oos["win"].to_numpy()
        sel = oos[f"sel_{m}"].to_numpy()
        lines.append(f"{m:8s} OOS Brier {np.mean((p-y)**2):.4f} (base {np.mean((y.mean()-y)**2):.4f})  "
                     f"ECE {ece(p, y):.4f}  ECE_selected {ece(p[sel], y[sel]):.4f}  "
                     f"mean p_sel {p[sel].mean():.3f} vs win_sel {y[sel].mean():.3f}")
        z = calib_z(p[sel], y[sel], 150)
        lines.append(f"{m:8s} drift z(150 trades): min {np.nanmin(z):+.2f}  share z<-2 {np.nanmean(z < -2):.3f}  "
                     f"share z<-3 {np.nanmean(z < -3):.3f}")
    lines.append("")
    lines.append(ft.groupby("model")[["auc_test", "rate_cal", "rate_test", "win_test_sel", "r_test_sel",
                                       "r_test_all", "best_iter"]].mean().round(4).to_string())
    # precision / coverage curve on calibrated p (pooled OOS, fixed grid: no tuning)
    curves = []
    for m in models:
        key = "s_lgb_reg" if m == "lgb_reg" else f"p_{m}"
        v = oos[key].to_numpy()
        for q in [0.0, 0.5, 0.75, 0.85, 0.9, 0.925, 0.95, 0.96, 0.97, 0.98, 0.99, 0.995]:
            thr = np.quantile(v, q)
            s = summarize(oos, v >= thr) if q > 0 else base
            curves.append({"model": m, "top_share": 1 - q, "thr": thr, **s})
    cv = pd.DataFrame(curves)
    cv.to_csv(OUT / f"curve_{tag}.csv", index=False)
    lines += ["", "precision/coverage (pooled OOS, threshold = OOS quantile: DIAGNOSTIC ONLY, not tradable)",
              cv[["model", "top_share", "thr", "n", "per_day", "win", "mean_r", "r_lo", "r_hi", "pf"]]
              .round(3).to_string(index=False)]
    # reliability table for lgb
    if "lgb" in models:
        p = oos["p_lgb"].to_numpy()
        b = pd.cut(p, [0, .35, .40, .45, .50, .55, .60, 1])
        rel = oos.groupby(b, observed=True).agg(n=("win", "size"), p_mean=("p_lgb", "mean"), win=("win", "mean"),
                                                mean_r=("r", "mean"))
        lines += ["", "reliability lgb (OOS)", rel.round(3).to_string()]
    txt = "\n".join(lines)
    (OUT / f"report_{tag}.txt").write_text(txt, encoding="utf-8")
    print(txt)
    print(f"done in {time.time()-t0:.0f}s")


def fmt(s):
    return (f"n {s['n']:7d}  {s['per_day']:5.2f}/day  zero-days {s['zero_days']:.2f}  win {s['win']:.3f} "
            f"[{s['win_lo']:.3f},{s['win_hi']:.3f}]  mean_r {s['mean_r']:+.3f} [{s['r_lo']:+.3f},{s['r_hi']:+.3f}]  "
            f"PF {s['pf']:.2f}")


if __name__ == "__main__":
    main()
