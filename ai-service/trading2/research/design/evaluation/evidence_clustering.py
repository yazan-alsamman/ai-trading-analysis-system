"""Evidence for DESIGN.md: are candidate outcomes on the same day independent?
What does a fixed probability threshold do to trades per day? Are raw model
probabilities calibrated?

Proxy candidates: research/output/ml_oos.parquet, target y_bar (which comes
first: +0.15 or -0.15 daily ATR), one decision every 15 minutes inside trading
hours, out-of-sample LightGBM probabilities (walk-forward, folds 2018..2023 and
VAL). Side = the side the model prefers, p_win = max(p, 1 - p), win = the
barrier on that side came first. GROSS (no costs): a methodology check, not a
strategy result. HOLDOUT is not in the file (ends 2025-06-30).

Run: python research/design/evaluation/evidence_clustering.py
Writes research/design/evaluation/evidence_clustering.txt
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import report as rp  # noqa: E402

ROOT = HERE.parents[2]
pd.set_option("display.width", 200)


def main():
    o = pd.read_parquet(ROOT / "research/output/ml_oos.parquet")
    o = o[(o["target"] == "y_bar") & o["y_bar"].notna()].copy()
    assert o["t"].max() < pd.Timestamp("2025-07-01")
    p = o["p_lgb"].to_numpy()
    o["side"] = np.where(p >= 0.5, 1, -1)
    o["p_win"] = np.maximum(p, 1 - p)
    o["win"] = np.where(o["side"] > 0, o["y_bar"] == 1, o["y_bar"] == 0).astype(int)
    o["r"] = np.where(o["win"] == 1, 1.0, -1.0)                  # symmetric barrier: +1 / -1 (gross)
    o["entry_time"] = o["exit_time"] = o["t"]
    o["day"] = o["t"].dt.normalize()
    lines = []
    say = lines.append

    say("== 1. Candidates per day (all decision points with a barrier outcome)")
    cpd = o.groupby("day").size()
    say(f"days {len(cpd)}, candidates/day mean {cpd.mean():.1f}, p10 {cpd.quantile(.1):.0f}, p90 {cpd.quantile(.9):.0f}")

    say("\n== 2. Intraday clustering of outcomes")
    up = rp.intraday_icc(o["y_bar"].to_numpy(), o["day"].to_numpy())
    say(f"label 'up barrier first' : ICC {up['icc']:.3f}, m {up['m']:.1f}, design effect {up['design_effect']:.2f}")
    w = rp.intraday_icc(o["win"].to_numpy(), o["day"].to_numpy())
    say(f"model 'win' (all)        : ICC {w['icc']:.3f}, m {w['m']:.1f}, design effect {w['design_effect']:.2f}")

    say("\n== 3. Threshold for ~5.5 trades/day. prev_abs = absolute p threshold from the PREVIOUS fold's model")
    say("   (a naive retrain loop); same_q = quantile of the SAME fold (look-ahead, shown only for the shape of")
    say("   the per-day count distribution and the clustering of the selected trades)")
    folds = ["2018", "2019", "2020", "2021", "2022", "2023", "VAL"]
    sel_all = []
    rows = []
    for prev, cur in zip(folds[:-1], folds[1:]):
        a, b = o[o["fold"] == prev], o[o["fold"] == cur]
        days = pd.DatetimeIndex(b["day"].unique())
        th_prev = a["p_win"].quantile(1 - 5.5 * a["day"].nunique() / len(a))
        th_same = b["p_win"].quantile(1 - 5.5 * len(days) / len(b))
        for mode, th in (("prev_abs", th_prev), ("same_q", th_same)):
            s = b[b["p_win"] >= th]
            k = s.groupby("day").size().reindex(days).fillna(0)
            row = {"fold": cur, "mode": mode, "threshold": round(th, 4), "trades/day": k.mean(),
                   "zero_days%": 100 * (k == 0).mean(), "tpd_p10": k.quantile(.1), "tpd_p50": k.median(),
                   "tpd_p90": k.quantile(.9), "tpd_max": k.max(), "base_win%_all": 100 * b["win"].mean()}
            if len(s) > 50 and s["day"].nunique() > 2:
                icc = rp.intraday_icc(s["win"].to_numpy(), s["day"].to_numpy())
                se_naive = np.sqrt(s["win"].mean() * (1 - s["win"].mean()) / len(s))
                rng = np.random.default_rng(0)
                g = {d: x["win"].to_numpy() for d, x in s.groupby("day")}
                arrs = [g.get(d, np.empty(0)) for d in days]
                bs = [np.concatenate([arrs[i] for i in rng.integers(0, len(arrs), len(arrs))]).mean()
                      for _ in range(400)]
                row.update({"win%": 100 * s["win"].mean(), "icc": icc["icc"], "se_naive_pp": 100 * se_naive,
                            "se_dayboot_pp": 100 * np.std(bs), "se_ratio": np.std(bs) / se_naive})
                if mode == "same_q":
                    sel_all.append(s)
            rows.append(row)
    say(pd.DataFrame(rows).round(3).to_string(index=False))

    say("\n== 4. Calibration of raw p_win = max(p, 1-p) (no calibration step), per fold")
    cal_rows = []
    for f in folds:
        x = o[o["fold"] == f]
        _, c = rp.calibration(x["p_win"].to_numpy(), x["win"].to_numpy())
        cal_rows.append({"fold": f, **{k: c[k] for k in ("n", "base_rate", "brier", "brier_skill", "ece",
                                                          "cal_intercept", "cal_slope")}})
    say(pd.DataFrame(cal_rows).round(4).to_string(index=False))
    tab, c = rp.calibration(o["p_win"].to_numpy(), o["win"].to_numpy(), n_bins=10)
    say("\nreliability (all folds pooled):")
    say(tab.round(4).to_string())

    say("\n== 5. Selected set pooled (2019..VAL): day-block bootstrap of the gross R")
    s = pd.concat(sel_all)
    days = pd.DatetimeIndex(o.loc[o["fold"] != "2018", "day"].unique())
    say(rp.day_block_bootstrap(s, days, n_boot=300).round(3).to_string())
    out = HERE / "evidence_clustering.txt"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
