"""Trial 8: LEVELS breaks selected by a Huber regression on clipped R, absolute threshold. Rules: T8_PREREG.md (frozen).

Run with the earlier project's environment:
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t8.py
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from level_story import NAMES, day_first_index, story_features  # noqa: E402
from run_t4 import COST, CUT, OUT, ROOT, STRESS, book, by_window, placebo, trading_day, window  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import LEVEL_COLS  # noqa: E402
from tsr.levels import build_levels, htf_atr  # noqa: E402
from tsr.pipeline import PARAMS, build_trades  # noqa: E402

N_PLACEBO = 200
TAU_MAIN, TAU_INFO = 0.10, (0.05, 0.15)
RPARAMS = {k: v for k, v in PARAMS.items()}
RPARAMS.update(objective="huber", alpha=1.0)


def monthly_reg(t: pd.DataFrame, X: pd.DataFrame) -> np.ndarray:
    y = t.r.clip(-1.5, 4.0).to_numpy()
    ent, ext = t.entry_time.dt.tz_convert(None), t.exit_time.dt.tz_convert(None)
    p = np.full(len(t), np.nan)
    for M in pd.period_range("2018-01", "2026-06", freq="M"):
        m0, m1 = M.start_time, (M + 1).start_time
        te = ((ent >= m0) & (ent < m1)).to_numpy()
        if te.any():
            tr = (ext < m0).to_numpy()
            p[te] = LGBMRegressor(**RPARAMS).fit(X[tr], y[tr]).predict(X[te])
    return p


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/trials/T8_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/trials/T8_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time()
    lines = [f"=== Trial 8 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen)"]
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    t, X = build_trades(bars, cal, COST, 25.0)
    ts_, _ = build_trades(bars, cal, STRESS, 25.0)
    assert len(ts_) == len(t) and (ts_.entry_idx.to_numpy() == t.entry_idx.to_numpy()).all()
    lv = build_levels(bars, 25.0)
    S = story_features(bars["high"].to_numpy(), bars["low"].to_numpy(), bars["close"].to_numpy(),
                       htf_atr(bars, "1h", 24).to_numpy(), day_first_index(lv["day"].to_numpy().astype("int64")),
                       lv[LEVEL_COLS].to_numpy(), t.sig_i.to_numpy(), t.side.to_numpy(), t.level.to_numpy())
    Xn = pd.concat([X, pd.DataFrame(S, columns=NAMES)], axis=1)
    print(f"trades {len(t):,} ({time.time()-t0:.0f}s)", flush=True)
    p = monthly_reg(t, Xn)
    print(f"monthly regression done ({time.time()-t0:.0f}s)", flush=True)

    keep = (t.entry_time.dt.year >= 2018).to_numpy()
    tk, tsk, pk = t[keep].reset_index(drop=True), ts_[keep].reset_index(drop=True), p[keep]
    tk.assign(pred=pk).to_parquet(f"{OUT}/t8_all_breaks.parquet")
    ev = (tk.entry_time.dt.year >= 2019).to_numpy()
    tday = trading_day(tk.entry_time)
    win_all = window(tk.entry_time)
    ndays = {"ALL 2019-26H1": tday[ev].nunique(), "OLD 2019-23": tday[ev & (win_all == "OLD 2019-23")].nunique(),
             "RECENT 2024-26H1": tday[ev & (win_all == "RECENT 2024-26H1")].nunique()}

    # calibration 2019+
    cal_df = pd.DataFrame({"pred": pk[ev], "r": tk.r.to_numpy()[ev], "win": win_all[ev]})
    cal_df["dec"] = pd.qcut(cal_df.pred, 10, labels=False)
    calib = cal_df.groupby("dec").agg(n=("r", "size"), pred=("pred", "mean"), real_r=("r", "mean"),
                                      real_old=("r", lambda x: x[cal_df.loc[x.index, "win"] == "OLD 2019-23"].mean()),
                                      real_recent=("r", lambda x: x[cal_df.loc[x.index, "win"] == "RECENT 2024-26H1"].mean()))
    lines += ["calibration (deciles of predicted R, 2019+, real r unclipped):", calib.round(3).to_string()]
    for tau in (TAU_MAIN,) + TAU_INFO:
        lines.append(f"breaks with pred >= {tau:+.2f}: {(pk[ev] >= tau).sum():,} of {ev.sum():,}")

    A0 = pd.read_parquet(f"{OUT}/t4_book_main.parquet")
    A0["win"] = window(A0.entry_time)
    b = by_window(A0)
    b["days_cov%"] = [b.loc[k, "days"] / ndays[k] * 100 for k in b.index]
    lines += ["\n--- A0 LEVELS (trial 4 main) ---", b.round(3).to_string()]

    res = {}
    for tau in (TAU_MAIN,) + TAU_INFO:
        w = (pk >= tau).astype(float)
        w[~((tk.entry_time.dt.year >= 2019).to_numpy())] = 0.0
        d = book(tk, pk, w, bars)
        d["win"] = window(d.entry_time)
        s = by_window(d)
        s["days_cov%"] = [s.loc[k, "days"] / ndays[k] * 100 for k in s.index]
        s["trades/day"] = [s.loc[k, "trades"] / ndays[k] for k in s.index]
        dS = book(tsk, pk, w, bars)
        sS = dS.pnl.sum() / dS.w.sum()
        res[tau] = (w, d, s, sS)
        d.to_parquet(f"{OUT}/t8_book_tau{int(tau * 100):02d}.parquet")
        yearly = d.groupby(d.entry_time.dt.year).apply(lambda g: pd.Series({"trades": len(g), "R_per_risk": g.pnl.mean(),
                                                                              "total_R": g.pnl.sum()})).round(3)
        lines += [f"\n--- pred >= {tau:+.2f} {'(MAIN)' if tau == TAU_MAIN else '(info)'} ---", s.round(3).to_string(),
                  f"cost x2 R/risk ALL {sS:+.3f}", "by year:\n  " + yearly.T.to_string().replace("\n", "\n  ")]
    print(f"books done ({time.time()-t0:.0f}s)", flush=True)

    w, d, s, sS = res[TAU_MAIN]
    rng = np.random.default_rng(20261207)
    P = pd.DataFrame([placebo(tk, w, bars, rng) for _ in range(N_PLACEBO)])
    lines.append(f"\nplacebo (MAIN counts) R/risk ALL: median {P['ALL'].median():+.4f} p95 {P['ALL'].quantile(.95):+.4f} "
                 f"p99 {P['ALL'].quantile(.99):+.4f}")
    A, O, R_ = s.loc["ALL 2019-26H1"], s.loc["OLD 2019-23"], s.loc["RECENT 2024-26H1"]
    crit = {
        "P1 days >= 35%": A["days_cov%"] >= 35,
        "P2 R/risk ALL >= 0.15, OLD>0, RECENT>0": A.R_per_risk >= 0.15 and O.R_per_risk > 0 and R_.R_per_risk > 0,
        "P3 total R & pos months >= A0 (OLD, RECENT)": all(
            s.loc[k, "total_R"] >= b.loc[k, "total_R"] and s.loc[k, "pos_months%"] >= b.loc[k, "pos_months%"]
            for k in ("OLD 2019-23", "RECENT 2024-26H1")),
        "P4 > placebo p95": A.R_per_risk > P["ALL"].quantile(0.95),
        "P5 cost x2 > 0": sS > 0,
        "P6 day t >= 2": A.t_day >= 2.0,
    }
    bar = all(s.loc[k, "pos_months%"] >= 70 and s.loc[k, "R_wo_top10%days"] > 0 for k in ("ALL 2019-26H1", "RECENT 2024-26H1"))
    ok = all(crit.values())
    lines.append("criteria (MAIN, pred >= +0.10):")
    lines += [f"  [{'P' if v else 'F'}] {k}" for k, v in crit.items()]
    verdict = ("PASS" + (" + MEETS OUR BAR" if bar else "")) if ok else "FAIL"
    lines.append(f"\n=== VERDICT trial 8: {verdict}   (total {time.time()-t0:.0f}s)")
    reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
    pd.DataFrame([{"trial": 8, "date": str(pd.Timestamp.now()), "generator": "LEVELS breaks",
                   "geometry": "v1.2 (SL 1.5 H1ATR, no TP)", "features": "v1.2 + level story",
                   "model": "lgb huber on clipped R, monthly, pred>=0.10", "coverage": round(A["days_cov%"], 1),
                   "delta": A.R_per_risk, "verdict": verdict}]).to_csv(reg, mode="a", header=not os.path.exists(reg), index=False)
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/t8_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
