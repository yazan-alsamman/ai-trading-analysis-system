"""Trial 5: LEVELS with level-story features x monthly retrain (2x2). Rules: research/trials/T5_PREREG.md (frozen).

Run with the earlier project's environment:
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t5.py
Writes research/trials/out/t5_*.parquet and t5_result.txt; appends the trial registry.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from level_story import NAMES, day_first_index, story_features  # noqa: E402
from run_t4 import COST, CUT, OUT, ROOT, STRESS, book, by_window, placebo, trading_day, window  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import LEVEL_COLS  # noqa: E402
from tsr.levels import build_levels, htf_atr  # noqa: E402
from tsr.pipeline import PARAMS, build_trades, walk_forward  # noqa: E402

N_PLACEBO = 200


def monthly_wf(t: pd.DataFrame, X: pd.DataFrame) -> np.ndarray:
    """Model for month M trained on trades that exited before M; scores entries in M (2018-01 .. 2026-06)."""
    y = (t.r > 0).astype(int).to_numpy()
    ent = t.entry_time.dt.tz_convert(None)
    ext = t.exit_time.dt.tz_convert(None)
    p = np.full(len(t), np.nan)
    for M in pd.period_range("2018-01", "2026-06", freq="M"):
        m0, m1 = M.start_time, (M + 1).start_time
        te = ((ent >= m0) & (ent < m1)).to_numpy()
        if not te.any():
            continue
        tr = (ext < m0).to_numpy()
        p[te] = LGBMClassifier(**PARAMS).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    return p


def select(t: pd.DataFrame, p: np.ndarray, freq: str) -> np.ndarray:
    """Causal thresholds: per period (year 'Y' or month 'M'), percentiles of all OOS scores from 2018-01 to the period start."""
    per = t.entry_time.dt.tz_convert(None).dt.to_period(freq)
    w = np.zeros(len(t))
    for P in per[per >= pd.Period("2019-01", "M").asfreq(freq)].unique():
        ref = p[(per < P).to_numpy() & np.isfinite(p)]
        m = (per == P).to_numpy()
        thr5, thr2 = np.quantile(ref, 0.95), np.quantile(ref, 0.98)
        w[m] = np.select([p[m] >= thr2, p[m] >= thr5], [2.0, 1.0], 0.0)
    return w


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/trials/T5_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/trials/T5_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time()
    lines = [f"=== Trial 5 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen)"]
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
    print(f"trades {len(t):,}, features built ({time.time()-t0:.0f}s)", flush=True)
    lines.append("new features (2019+ breaks): " + pd.DataFrame(S, columns=NAMES)[(t.entry_time.dt.year >= 2019).to_numpy()]
                 .describe().loc[["mean", "50%", "max"]].round(2).to_string().replace("\n", "\n  "))

    years = range(2018, 2027)
    arms = {}
    p0, _ = walk_forward(t, X, years=years)
    arms["A0 old/yearly"] = (p0, "Y")
    p2, models2 = walk_forward(t, Xn, years=years)
    arms["A2 new/yearly"] = (p2, "Y")
    print(f"yearly done ({time.time()-t0:.0f}s)", flush=True)
    arms["A1 old/monthly"] = (monthly_wf(t, X), "M")
    print(f"monthly old done ({time.time()-t0:.0f}s)", flush=True)
    arms["A3 new/monthly"] = (monthly_wf(t, Xn), "M")
    print(f"monthly new done ({time.time()-t0:.0f}s)", flush=True)

    imp = pd.Series(models2[2026].booster_.feature_importance("gain"), index=Xn.columns)
    imp = (imp / imp.sum() * 100).sort_values(ascending=False)
    lines.append("\nA2 gain importance % (2026 model): new features total "
                 f"{imp[NAMES].sum():.1f}%\n  " + imp.round(1).to_string().replace("\n", "\n  "))

    keep = (t.entry_time.dt.year >= 2018).to_numpy()
    tk, tsk = t[keep].reset_index(drop=True), ts_[keep].reset_index(drop=True)
    tday_all = trading_day(tk.entry_time)
    ndays = {"ALL 2019-26H1": tday_all[tk.entry_time.dt.year >= 2019].nunique()}
    for wname in ("OLD 2019-23", "RECENT 2024-26H1"):
        m = (window(tk.entry_time) == wname) & (tk.entry_time.dt.year >= 2019).to_numpy()
        ndays[wname] = tday_all[m].nunique()
    res = {}
    for name, (p, freq) in arms.items():
        pk = p[keep]
        w = select(tk, pk, freq)
        d = book(tk, pk, w, bars)
        d["win"] = window(d.entry_time)
        s = by_window(d)
        s["days_cov%"] = [s.loc[k, "days"] / ndays[k] * 100 for k in s.index]
        dS = book(tsk, pk, w, bars)
        dS["win"] = window(dS.entry_time)
        sS = by_window(dS)
        # diagnostic: best-scored break of each day on days this arm skips
        ev = tk[(tk.entry_time.dt.year >= 2019).to_numpy()].assign(p=pk[(tk.entry_time.dt.year >= 2019).to_numpy()])
        ev["tday"] = trading_day(ev.entry_time)
        skip = ~ev.tday.isin(set(trading_day(d.entry_time)))
        best = ev[skip].loc[lambda x: x.groupby("tday").p.idxmax()]
        rng = np.random.default_rng(20261207)
        P = pd.DataFrame([placebo(tk, w, bars, rng) for _ in range(N_PLACEBO)])
        res[name] = dict(w=w, d=d, s=s, sS=sS, P=P, skip_best=best.r.mean(), skip_days=len(best))
        d.to_parquet(f"{OUT}/t5_book_{name.split()[0]}.parquet")
        lines += [f"\n--- {name} ---", s.round(3).to_string(),
                  f"cost x2 R/risk: " + ", ".join(f"{k} {v:+.3f}" for k, v in sS.R_per_risk.items()),
                  f"placebo R/risk ALL: median {P['ALL'].median():+.4f} p95 {P['ALL'].quantile(.95):+.4f} p99 {P['ALL'].quantile(.99):+.4f}",
                  f"skipped days: {len(best)}, best-scored break of each skipped day mean r {best.r.mean():+.4f}"]
        yearly = d.groupby(d.entry_time.dt.year).apply(lambda g: pd.Series({"trades": len(g), "R_per_risk": g.pnl.sum() / g.w.sum(),
                                                                                "total_R": g.pnl.sum()})).round(3)
        lines.append("by year:\n  " + yearly.T.to_string().replace("\n", "\n  "))
        print(f"{name} booked ({time.time()-t0:.0f}s)", flush=True)

    b = res["A0 old/yearly"]["s"]
    lines.append("\ncriteria (arms A1..A3; P3 compares with A0):")
    passed = {}
    for name in ("A1 old/monthly", "A2 new/yearly", "A3 new/monthly"):
        r = res[name]
        s, sS, P = r["s"], r["sS"], r["P"]
        A, O, R_ = s.loc["ALL 2019-26H1"], s.loc["OLD 2019-23"], s.loc["RECENT 2024-26H1"]
        crit = {
            "P1 days >= 35%": A["days_cov%"] >= 35,
            "P2 R/risk ALL >= 0.15, OLD>0, RECENT>0": A.R_per_risk >= 0.15 and O.R_per_risk > 0 and R_.R_per_risk > 0,
            "P3 total R & pos months >= A0 in OLD and RECENT": all(
                s.loc[k, "total_R"] >= b.loc[k, "total_R"] and s.loc[k, "pos_months%"] >= b.loc[k, "pos_months%"]
                for k in ("OLD 2019-23", "RECENT 2024-26H1")),
            "P4 > placebo p95": A.R_per_risk > P["ALL"].quantile(0.95),
            "P5 cost x2 > 0": sS.loc["ALL 2019-26H1"].R_per_risk > 0,
            "P6 day t >= 2": A.t_day >= 2.0,
        }
        bar = all(s.loc[k, "pos_months%"] >= 70 and s.loc[k, "R_wo_top10%days"] > 0 for k in ("ALL 2019-26H1", "RECENT 2024-26H1"))
        ok = all(crit.values())
        passed[name] = (ok, bar, A["R_wo_top10%days"])
        lines.append(f"  {name}: " + " ".join(f"[{'P' if v else 'F'}] {k.split()[0]}" for k, v in crit.items())
                     + f" => {'IMPROVES LEVELS' if ok else 'FAIL'}{' + MEETS OUR BAR' if ok and bar else ''}")
    win = [k for k, v in passed.items() if v[0]]
    verdict = "FAIL" if not win else f"PASS ({max(win, key=lambda k: passed[k][2])}{', meets our bar' if passed[max(win, key=lambda k: passed[k][2])][1] else ''})"
    lines.append(f"\n=== VERDICT trial 5: {verdict}   (total {time.time()-t0:.0f}s)")
    reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
    best = max(passed, key=lambda k: passed[k][2])
    A = res[best]["s"].loc["ALL 2019-26H1"]
    pd.DataFrame([{"trial": 5, "date": str(pd.Timestamp.now()), "generator": "LEVELS breaks",
                   "geometry": "v1.2 (SL 1.5 H1ATR, no TP)", "features": "v1.2 + level story (8)",
                   "model": "2x2 yearly/monthly", "coverage": round(A["days_cov%"], 1),
                   "delta": A.R_per_risk, "verdict": verdict}]).to_csv(reg, mode="a", header=not os.path.exists(reg), index=False)
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/t5_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
