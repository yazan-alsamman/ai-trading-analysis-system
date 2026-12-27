"""Trial 6: COMPRESS as the partner of LEVELS. Rules: research/trials/T6_PREREG.md (frozen).

Run with the earlier project's environment:
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t6.py
The COMPRESS rule is copied from D:/trading_senior/scripts/lockbox_candidates.py (section 1), unchanged.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_t4 import COST, CUT, OUT, ROOT, STRESS, trading_day, window  # noqa: E402
from tsr.backtest import apply_swap, simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.levels import build_levels, htf_atr  # noqa: E402
from tsr.portfolio import run_portfolio  # noqa: E402

N_PLACEBO = 200
START = pd.Timestamp("2019-01-01", tz="UTC")


def compress_events(bars, lv):
    """Returns (setup events, no-setup events): one row per trading day, the earliest qualifying break."""
    mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
    c = bars.close.to_numpy()
    hours = (mins >= 30) & (mins < 22 * 60)
    g = bars.groupby(day)
    D = pd.DataFrame({"h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
    D["rng"] = D.h - D.l
    pc = D.c.shift()
    tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
    D["nr7"] = D.rng == D.rng.rolling(7).min()
    D["volc"] = tr.rolling(5).mean() / tr.rolling(20).mean() <= 0.75
    P = D.shift(1)
    gw = bars.groupby(week)
    W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
    W["nr4"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
    PW = W.shift(1)
    ph, pl = P.h.reindex(day).to_numpy(), P.l.reindex(day).to_numpy()

    def brk(hi, lo, active, grp):
        up, dn = active & (c > hi), active & (c < lo)
        ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
        ev["g"] = grp[ev.i.to_numpy()]
        return ev.sort_values("i").drop_duplicates("g")[["i", "s"]]

    nr7 = P.nr7.reindex(day).to_numpy() == True  # noqa: E712
    volc = P.volc.reindex(day).to_numpy() == True  # noqa: E712
    nr4 = PW.nr4.reindex(week).to_numpy() == True  # noqa: E712
    ev = pd.concat([brk(ph, pl, hours & nr7, day),
                    brk(PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(), hours & nr4, week),
                    brk(ph, pl, hours & volc, day)]).sort_values("i")
    ev["d"] = day[ev.i.to_numpy()]
    ev = ev.drop_duplicates("d")
    # placebo pool: the same prior-day breakout on days with no setup at all
    none = hours & ~nr7 & ~volc & ~nr4 & np.isfinite(ph)
    pv = brk(ph, pl, none, day)
    pv["d"] = day[pv.i.to_numpy()]
    return ev, pv


def trades(bars, ev, cost):
    idx = bars.index
    atr = htf_atr(bars, "1h", 24).to_numpy()
    si, side = ev.i.to_numpy(), ev.s.to_numpy()
    ok = si < len(idx) - 2
    si, side = si[ok], side[ok]
    o = pd.DataFrame({"ts": idx[si], "side": side, "entry_type": "market", "sl_dist": atr[si], "tp_r": 1.5,
                      "force_exit_ts": idx[si] + pd.Timedelta(hours=48)})
    t = simulate(bars, o, cost)
    t = apply_swap(t[t.filled], -6.3, 1.6).reset_index(drop=True)
    return t


def book(t, bars, cost):
    t = t[t.entry_time >= START].copy()
    if "period" not in t:
        t["period"] = ""
    d = run_portfolio(t.assign(p_raw=0.0), bars, cost, 3, "any")
    d["pnl"] = d.r
    return d


def day_series(d, days):
    return d.groupby(trading_day(d.entry_time)).pnl.sum().reindex(days, fill_value=0.0)


def stats(daily: pd.Series, n_trades: int | None = None) -> dict:
    act = daily[daily != 0]
    k = int(np.ceil(0.1 * len(act)))
    eq = daily.cumsum().to_numpy()
    dd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min())
    mo = daily.groupby(daily.index.to_period("M")).sum()
    return {"trades": n_trades, "active_days": len(act), "total_R": daily.sum(), "max_dd_R": dd,
            "ret/dd": daily.sum() / abs(dd) if dd < 0 else np.inf,
            "t_day": act.mean() / act.std(ddof=1) * np.sqrt(len(act)), "pos_days%": (act > 0).mean() * 100,
            "R_wo_top10%days": act.sort_values().iloc[:-k].sum(), "pos_months%": (mo > 0).mean() * 100,
            "daily_SR_ann": daily.mean() / daily.std(ddof=1) * np.sqrt(252)}


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/trials/T6_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/trials/T6_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time()
    lines = [f"=== Trial 6 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen)"]
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[bars.index < CUT]
    lv = build_levels(bars, 25.0)
    ev, pv = compress_events(bars, lv)
    t = trades(bars, ev, COST)
    tS = trades(bars, ev, STRESS)
    d = book(t, bars, COST)
    dS = book(tS, bars, STRESS)
    d.to_parquet(f"{OUT}/t6_compress_book.parquet")
    L = pd.read_parquet(f"{OUT}/t4_book_main.parquet")

    days = pd.DatetimeIndex(sorted(set(lv.loc[(lv.index >= START), "day"])))
    old_m, rec_m = days < pd.Timestamp("2024-01-01"), days >= pd.Timestamp("2024-01-01")
    sL, sC = day_series(L, days), day_series(d, days)
    combos = {"LEVELS": sL, "COMPRESS (1R)": sC, "LEVELS + 0.5 COMPRESS": sL + 0.5 * sC, "LEVELS + 1.0 COMPRESS": sL + sC}
    d["win"] = window(d.entry_time)
    dS["win"] = window(dS.entry_time)
    lines.append(f"COMPRESS trades 2019-26H1: {len(d)} ({len(d) / len(days) * 5:.2f}/week); setup days {len(ev)}, placebo pool {len(pv)}")
    alone = d.groupby("win").r.agg(["size", "mean", lambda x: (x > 0).mean() * 100]).rename(columns={"<lambda_0>": "win%"})
    alone.loc["ALL"] = [len(d), d.r.mean(), (d.r > 0).mean() * 100]
    alone["cost x2 mean"] = list(dS.groupby("win").r.mean()) + [dS.r.mean()]
    lines += ["\nCOMPRESS alone (R per trade):", alone.round(3).to_string()]
    yearly = d.groupby(d.entry_time.dt.year).r.agg(["size", "mean", "sum"]).round(3)
    lines += ["by year:", yearly.T.to_string()]

    tab = {}
    for name, s in combos.items():
        for wname, m in (("ALL", slice(None)), ("OLD", old_m), ("RECENT", rec_m)):
            tab[(name, wname)] = stats(s[m])
    T = pd.DataFrame(tab).T
    lines += ["\nbooks (daily R by entry day, all trading days):", T.drop(columns="trades").round(3).to_string()]

    corr_d = np.corrcoef(sL, sC)[0, 1]
    mL, mC = sL.groupby(sL.index.to_period("M")).sum(), sC.groupby(sC.index.to_period("M")).sum()
    corr_m = np.corrcoef(mL, mC)[0, 1]
    lose = mL < 0
    lines.append(f"\ncorrelation daily {corr_d:+.3f}, monthly {corr_m:+.3f}; LEVELS losing months {lose.sum()}: "
                 f"COMPRESS {mC[lose].sum():+.1f}R there, positive in {(mC[lose] > 0).mean() * 100:.0f}%")

    # placebo: same breakout rule on no-setup days, same yearly counts
    tp = trades(bars, pv, COST)
    tp = tp[tp.entry_time >= START].reset_index(drop=True)
    cnt = d.entry_time.dt.year.value_counts()
    rng = np.random.default_rng(20261207)
    yrs = tp.entry_time.dt.year.to_numpy()
    pl = []
    for _ in range(N_PLACEBO):
        pick = np.concatenate([rng.choice(np.flatnonzero(yrs == y), min(n, (yrs == y).sum()), replace=False)
                               for y, n in cnt.items()])
        b = book(tp.iloc[np.sort(pick)], bars, COST)
        pl.append(b.r.mean())
    pl = np.array(pl)
    lines.append(f"placebo (no-setup-day breakouts, same yearly counts) mean R: median {np.median(pl):+.4f} "
                 f"p95 {np.quantile(pl, .95):+.4f} p99 {np.quantile(pl, .99):+.4f}; all no-setup breakouts mean {tp.r.mean():+.4f} (n {len(tp)})")

    A = alone
    cb, lv_ = "LEVELS + 0.5 COMPRESS", "LEVELS"
    crit = {
        "C1 COMPRESS >0 OLD & RECENT, > placebo p95": A.loc["OLD 2019-23", "mean"] > 0 and A.loc["RECENT 2024-26H1", "mean"] > 0
        and A.loc["ALL", "mean"] > np.quantile(pl, 0.95),
        "C2 corr daily & monthly <= 0.10": corr_d <= 0.10 and corr_m <= 0.10,
        "C3 combined ret/dd > LEVELS & pos months >= LEVELS (OLD, RECENT)": all(
            T.loc[(cb, w), "ret/dd"] > T.loc[(lv_, w), "ret/dd"] and T.loc[(cb, w), "pos_months%"] >= T.loc[(lv_, w), "pos_months%"]
            for w in ("OLD", "RECENT")),
        "C4 COMPRESS cost x2 mean > 0": dS.r.mean() > 0,
        "C5 combined pos months >= 70% & R w/o top10% days > 0 (ALL, RECENT)": all(
            T.loc[(cb, w), "pos_months%"] >= 70 and T.loc[(cb, w), "R_wo_top10%days"] > 0 for w in ("ALL", "RECENT")),
    }
    lines.append("\ncriteria:")
    lines += [f"  [{'P' if v else 'F'}] {k}" for k, v in crit.items()]
    v = list(crit.values())
    verdict = "PARTNER MEETS OUR BAR" if all(v) else ("USEFUL PARTNER" if all(v[:4]) else "FAIL")
    lines.append(f"\n=== VERDICT trial 6: {verdict}   (total {time.time()-t0:.0f}s)")
    reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
    pd.DataFrame([{"trial": 6, "date": str(pd.Timestamp.now()), "generator": "COMPRESS NR7/NR4w/VOLC breakouts",
                   "geometry": "SL 1 H1ATR, TP 1.5R, 48h", "features": "none", "model": "rule + LEVELS book",
                   "coverage": round(len(d) / len(days) * 5, 2), "delta": A.loc["ALL", "mean"], "verdict": verdict}]).to_csv(
        reg, mode="a", header=not os.path.exists(reg), index=False)
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/t6_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
