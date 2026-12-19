"""Trial 4: TRIAD's LEVELS brain (v1.2) on all history. Rules and pass/fail: research/trials/T4_PREREG.md (frozen).

Run with the earlier project's environment (the engine needs numba):
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t4.py
The engine code in D:/trading_senior/src/tsr is only imported, never changed.
Writes research/trials/out/t4_*.parquet and t4_result.txt; appends the trial registry.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, "D:/trading_senior/src")
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST, CostModel  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import build_trades, walk_forward  # noqa: E402
from tsr.portfolio import run_portfolio  # noqa: E402

OUT = os.path.join(ROOT, "research/trials/out")
CUT = pd.Timestamp("2026-06-30 21:00", tz="UTC")        # = 2026-07-01 00:00 server; HOLDOUT not used
STRESS = CostModel(spread_mult=2.0, spread_add=0.10, min_spread=0.16, slip_market=0.04, slip_stop=0.10,
                   commission_per_lot_side=7.0)
YEARS = range(2018, 2027)
N_PLACEBO = 200
NY = "America/New_York"


def trading_day(ts: pd.Series) -> pd.Series:
    return (ts.dt.tz_convert(NY) + pd.Timedelta(hours=6)).dt.tz_localize(None).dt.normalize()


def window(ts: pd.Series) -> np.ndarray:
    return np.where(ts < pd.Timestamp("2024-01-01", tz="UTC"), "OLD 2019-23", "RECENT 2024-26H1")


def select(t: pd.DataFrame, p: np.ndarray, causal: bool) -> pd.DataFrame:
    """Weights per trade (0/1/2) from score percentiles. causal: reference = WF scores of years 2018..Y-1."""
    yr = t.entry_time.dt.year.to_numpy()
    w = np.zeros(len(t))
    if causal:
        for Y in range(2019, 2027):
            ref = p[(yr >= 2018) & (yr < Y)]
            m = yr == Y
            thr5, thr2 = np.quantile(ref, 0.95), np.quantile(ref, 0.98)
            w[m] = np.select([p[m] >= thr2, p[m] >= thr5], [2.0, 1.0], 0.0)
    else:
        ref = p[(yr >= 2019) & (yr <= 2025)]
        thr5, thr2 = np.quantile(ref, 0.95), np.quantile(ref, 0.98)
        w = np.select([p >= thr2, p >= thr5], [2.0, 1.0], 0.0)
        w[yr < 2019] = 0.0
    return w


def book(t: pd.DataFrame, p: np.ndarray, w: np.ndarray, bars: pd.DataFrame) -> pd.DataFrame:
    cand = t.assign(p_raw=p, w=w)
    cand = cand[cand.w > 0]
    d = run_portfolio(cand, bars, COST, max_pos=3, direction="any")
    d = d.merge(cand[["entry_idx", "side", "w", "group"]].drop_duplicates(["entry_idx", "side"]),
                on=["entry_idx", "side"])
    d["pnl"] = d.w * d.r
    return d


def stats(d: pd.DataFrame) -> dict:
    if d.empty:
        return {"trades": 0}
    eq = d.pnl.cumsum().to_numpy()
    dd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min())
    daily = d.groupby(trading_day(d.entry_time)).pnl.sum()
    k = int(np.ceil(0.1 * len(daily)))
    months = daily.groupby(daily.index.to_period("M")).sum()
    win, loss = d.r[d.r > 0].sum(), -d.r[d.r < 0].sum()
    top20 = daily.sort_values(ascending=False).iloc[:20].sum()
    return {"trades": len(d), "days": len(daily), "R_per_risk": d.pnl.sum() / d.w.sum(), "total_R": d.pnl.sum(),
            "max_dd_R": dd, "worst_day_R": daily.min(), "flat_avg_r": d.r.mean(), "pf": win / max(loss, 1e-9),
            "win%": (d.r > 0).mean() * 100, "t_day": daily.mean() / (daily.std(ddof=1) / np.sqrt(len(daily))),
            "pos_days%": (daily > 0).mean() * 100, "R_wo_top10%days": daily.sort_values(ascending=False).iloc[k:].sum(),
            "pos_months%": (months > 0).mean() * 100, "top20days_share": top20 / d.pnl.sum() if d.pnl.sum() else np.nan}


def by_window(d: pd.DataFrame) -> pd.DataFrame:
    rows = {"ALL 2019-26H1": stats(d)}
    for wname, g in d.groupby("win"):
        rows[wname] = stats(g)
    return pd.DataFrame(rows).T


def placebo(t: pd.DataFrame, w: np.ndarray, bars: pd.DataFrame, rng) -> dict:
    yr = t.entry_time.dt.year.to_numpy()
    idx, ww = [], []
    for Y in range(2019, 2027):
        pool = np.flatnonzero(yr == Y)
        n2, n1 = int((w[pool] == 2).sum()), int((w[pool] == 1).sum())
        pick = rng.choice(pool, n1 + n2, replace=False)
        idx.append(pick)
        ww.append(rng.permutation(np.r_[np.full(n2, 2.0), np.full(n1, 1.0)]))
    idx, ww = np.concatenate(idx), np.concatenate(ww)
    wfull = np.zeros(len(t))
    wfull[idx] = ww
    d = book(t, rng.random(len(t)), wfull, bars)
    d["win"] = window(d.entry_time)
    out = {"ALL": d.pnl.sum() / d.w.sum()}
    for wname, g in d.groupby("win"):
        out[wname] = g.pnl.sum() / g.w.sum()
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/trials/T4_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/trials/T4_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time()
    lines = [f"=== Trial 4 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen)"]
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    lines.append(f"bars {bars.index[0]} .. {bars.index[-1]} ({len(bars):,})")

    t, X = build_trades(bars, cal, COST, 25.0)
    ts_, _ = build_trades(bars, cal, STRESS, 25.0)
    assert len(ts_) == len(t) and (ts_.entry_idx.to_numpy() == t.entry_idx.to_numpy()).all()
    print(f"trades built {len(t):,} ({time.time()-t0:.0f}s)", flush=True)
    p, _ = walk_forward(t, X, years=YEARS)
    keep = (t.entry_time.dt.year >= 2018).to_numpy()
    t, X, ts_, p = t[keep].reset_index(drop=True), X[keep].reset_index(drop=True), ts_[keep].reset_index(drop=True), p[keep]
    print(f"walk-forward done ({time.time()-t0:.0f}s)", flush=True)
    t["p_raw"] = p
    t.to_parquet(f"{OUT}/t4_all_breaks.parquet")

    ev = t[t.entry_time.dt.year >= 2019].copy()
    ev["win"] = window(ev.entry_time)
    lift = ev.groupby("win").r.agg(["size", "mean"]).rename(columns={"size": "all breaks", "mean": "mean r (no model)"})
    lift.loc["ALL 2019-26H1"] = [len(ev), ev.r.mean()]

    res = {}
    for name, causal in (("MAIN causal thresholds", True), ("SECONDARY thresholds from WF 2019-25", False)):
        w = select(t, p, causal)
        d = book(t, p, w, bars)
        d["win"] = window(d.entry_time)
        s = by_window(d)
        dS = book(ts_, p, w, bars)
        dS["win"] = window(dS.entry_time)
        sS = by_window(dS)
        res[name] = (w, d, s, sS)
        lines += [f"\n--- {name} ---", s.round(3).to_string(), "\ncost x2:", sS[["trades", "R_per_risk", "flat_avg_r", "total_R"]].round(3).to_string()]
        yearly = d.groupby(d.entry_time.dt.year).apply(lambda g: pd.Series(stats(g))).round(3)
        lines += ["\nby year:", yearly[["trades", "R_per_risk", "total_R", "flat_avg_r", "win%", "pos_days%", "pos_months%", "max_dd_R"]].to_string()]
        d.to_parquet(f"{OUT}/t4_book_{'main' if causal else 'secondary'}.parquet")
        print(f"{name} done ({time.time()-t0:.0f}s)", flush=True)

    lines += ["\nmodel lift - all filled breaks with no model:", lift.round(4).to_string()]

    w, d, s, sS = res["MAIN causal thresholds"]
    rng = np.random.default_rng(20261207)
    P = pd.DataFrame([placebo(t, w, bars, rng) for _ in range(N_PLACEBO)])
    P.to_parquet(f"{OUT}/t4_placebo.parquet")
    q = P.quantile([0.5, 0.95, 0.99]).round(4)
    lines += [f"\nplacebo (random picks, same yearly counts and 2R/1R mix, same portfolio), {N_PLACEBO} runs, R per unit risk:",
              q.to_string()]

    A, R_, O = s.loc["ALL 2019-26H1"], s.loc["RECENT 2024-26H1"], s.loc["OLD 2019-23"]
    crit_a = {
        "A1 R/risk > 0 in OLD and RECENT": O.R_per_risk > 0 and R_.R_per_risk > 0,
        "A2 day t >= 2 (ALL)": A.t_day >= 2.0,
        "A3 > placebo p95 (ALL)": A.R_per_risk > P["ALL"].quantile(0.95),
        "A4 cost x2 R/risk > 0 (ALL)": sS.loc["ALL 2019-26H1"].R_per_risk > 0,
    }
    crit_b = {}
    for nm, row in (("ALL", A), ("RECENT", R_)):
        crit_b[f"B1 {nm} flat r >= 0.10 & PF >= 1.3"] = row.flat_avg_r >= 0.10 and row.pf >= 1.3
        crit_b[f"B2 {nm} pos days >= 55%"] = row["pos_days%"] >= 55
        crit_b[f"B3 {nm} R w/o top10% days > 0"] = row["R_wo_top10%days"] > 0
        crit_b[f"B4 {nm} pos months >= 70%"] = row["pos_months%"] >= 70
    lines.append("\ncriteria:")
    lines += [f"  [{'P' if v else 'F'}] {k}" for k, v in {**crit_a, **crit_b}.items()]
    a_ok, b_ok = all(crit_a.values()), all(crit_b.values())
    verdict = "MEETS OUR BAR" if a_ok and b_ok else ("REPLICATED (unstable)" if a_ok else "FAIL")
    lines.append(f"\n=== VERDICT trial 4: {verdict}   (total {time.time()-t0:.0f}s)")

    reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
    pd.DataFrame([{"trial": 4, "date": str(pd.Timestamp.now()), "generator": "LEVELS v1.2 level breaks",
                   "geometry": "SL 1.5 H1ATR, no TP, news/16:55 exit", "features": "v1.2 event_features",
                   "model": "lgb yearly WF, top5/2%", "coverage": round(A.trades / A.days, 2),
                   "delta": A.R_per_risk, "verdict": verdict}]).to_csv(reg, mode="a", header=not os.path.exists(reg), index=False)
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/t4_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
