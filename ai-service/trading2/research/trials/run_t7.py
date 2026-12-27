"""Trial 7: the LEVELS method on the S&P 500 (#USSPX500) as a third engine. Rules: research/trials/T7_PREREG.md (frozen).

Run with the earlier project's environment:
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t7.py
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
from run_t4 import CUT, OUT, ROOT, book, by_window, placebo, select, trading_day, window  # noqa: E402
from run_t6 import START, day_series  # noqa: E402
from run_t6 import stats as dstats  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import CostModel  # noqa: E402
from tsr.data import clean, load_bars  # noqa: E402
from tsr.levels import build_levels  # noqa: E402
from tsr.pipeline import build_trades, walk_forward  # noqa: E402

N_PLACEBO = 200
COSTS = {
    "A": CostModel(contract_size=1.0, commission_per_lot_side=0.0, spread_add=0.3, min_spread=0.5, slip_market=0.1, slip_stop=0.25),
    "B": CostModel(contract_size=1.0, commission_per_lot_side=1.5, spread_add=0.3, min_spread=0.5, slip_market=0.1, slip_stop=0.25),
    "A x2": CostModel(contract_size=1.0, commission_per_lot_side=0.0, spread_mult=2.0, spread_add=0.6, min_spread=1.0,
                      slip_market=0.2, slip_stop=0.5),
    "B x2": CostModel(contract_size=1.0, commission_per_lot_side=3.0, spread_mult=2.0, spread_add=0.6, min_spread=1.0,
                      slip_market=0.2, slip_stop=0.5),
}


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/trials/T7_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/trials/T7_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time()
    lines = [f"=== Trial 7 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen)"]
    raw = pd.concat([pd.read_parquet(config.PROCESSED / "drivers" / "USSPX500_M1.parquet"),
                     pd.read_parquet(config.LOCKBOX_DIR / "drivers" / "USSPX500_M1.parquet")])
    bars = clean(raw, "NAS100")
    bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    lines.append(f"SPX bars {bars.index[0]} .. {bars.index[-1]} ({len(bars):,}); spread median {bars.spread.median():.2f} pts")

    T, X = {}, None
    for k, cm in COSTS.items():
        t, x = build_trades(bars, cal, cm, "pct:0.01")
        T[k] = t
        if X is None:
            X = x
    for k in T:
        assert len(T[k]) == len(T["A"]) and (T[k].entry_idx.to_numpy() == T["A"].entry_idx.to_numpy()).all()
    print(f"trades {len(T['A']):,} ({time.time()-t0:.0f}s)", flush=True)
    p, _ = walk_forward(T["A"], X, years=range(2018, 2027))
    keep = (T["A"].entry_time.dt.year >= 2018).to_numpy()
    for k in T:
        T[k] = T[k][keep].reset_index(drop=True)
    p = p[keep]
    w = select(T["A"], p, causal=True)
    med_risk = T["A"].risk.median()
    lines.append(f"filled breaks 2018+: {len(T['A']):,}; median stop {med_risk:.1f} pts -> cost A ~{1.5 / med_risk:.3f}R, "
                 f"commission B adds {3.0 / med_risk:.3f}R per trade")
    ev = T["A"][(T["A"].entry_time.dt.year >= 2019).to_numpy()]
    lines.append(f"all breaks without model, mean r: A {ev.r.mean():+.4f}, B {T['B'].r[(T['B'].entry_time.dt.year >= 2019).to_numpy()].mean():+.4f}")

    # gold CORE = LEVELS + 0.5 COMPRESS on gold trading days
    glv = build_levels(load_bars("XAUUSD", allow_lockbox=True).loc[lambda d: d.index < CUT], 25.0)
    days = pd.DatetimeIndex(sorted(set(glv.loc[glv.index >= START, "day"])))
    L = pd.read_parquet(f"{OUT}/t4_book_main.parquet")
    C = pd.read_parquet(f"{OUT}/t6_compress_book.parquet")
    core = day_series(L, days) + 0.5 * day_series(C, days)
    old_m, rec_m = days < pd.Timestamp("2024-01-01"), days >= pd.Timestamp("2024-01-01")

    verdicts = {}
    for sc in ("A", "B"):
        d = book(T[sc], p, w, bars)
        d["win"] = window(d.entry_time)
        s = by_window(d)
        dS = book(T[f"{sc} x2"], p, w, bars)
        sS = dS.pnl.sum() / dS.w.sum()
        rng = np.random.default_rng(20261207)
        P = pd.DataFrame([placebo(T[sc], w, bars, rng) for _ in range(N_PLACEBO)])
        d.to_parquet(f"{OUT}/t7_spx_book_{sc}.parquet")
        spx = day_series(d, days)
        books = {"CORE": core, "CORE + 0.5 SPX": core + 0.5 * spx, "CORE + 1.0 SPX": core + spx, "SPX alone": spx}
        tab = {(n, wn): dstats(b[m]) for n, b in books.items() for wn, m in (("ALL", slice(None)), ("OLD", old_m), ("RECENT", rec_m))}
        TB = pd.DataFrame(tab).T.drop(columns="trades")
        cd = np.corrcoef(core, spx)[0, 1]
        mc, ms = core.groupby(core.index.to_period("M")).sum(), spx.groupby(spx.index.to_period("M")).sum()
        cm = np.corrcoef(mc, ms)[0, 1]
        lose = mc < 0
        yearly = d.groupby(d.entry_time.dt.year).apply(lambda g: pd.Series({"trades": len(g), "R_per_risk": g.pnl.sum() / g.w.sum(),
                                                                              "total_R": g.pnl.sum()})).round(3)
        lines += [f"\n######## scenario {sc} ({'no commission' if sc == 'A' else 'commission $1.5/lot/side'})",
                  s.round(3).to_string(), f"cost x2 R/risk ALL {sS:+.3f}",
                  f"placebo R/risk ALL: median {P['ALL'].median():+.4f} p95 {P['ALL'].quantile(.95):+.4f} p99 {P['ALL'].quantile(.99):+.4f}",
                  "by year:\n  " + yearly.T.to_string().replace("\n", "\n  "),
                  f"corr with CORE daily {cd:+.3f}, monthly {cm:+.3f}; CORE losing months {lose.sum()}: SPX {ms[lose].sum():+.1f}R, "
                  f"positive in {(ms[lose] > 0).mean() * 100:.0f}%",
                  "books:", TB.round(3).to_string()]
        A_, O, R_ = s.loc["ALL 2019-26H1"], s.loc["OLD 2019-23"], s.loc["RECENT 2024-26H1"]
        cb = "CORE + 0.5 SPX"
        crit = {
            "S1 SPX >0 OLD&RECENT, t>=2, > placebo p95": O.R_per_risk > 0 and R_.R_per_risk > 0 and A_.t_day >= 2
            and A_.R_per_risk > P["ALL"].quantile(0.95),
            "S2 cost x2 > 0": sS > 0,
            "S3 corr daily & monthly <= 0.10": cd <= 0.10 and cm <= 0.10,
            "S4 combined ret/dd > CORE & pos months >= CORE (OLD, RECENT)": all(
                TB.loc[(cb, x), "ret/dd"] > TB.loc[("CORE", x), "ret/dd"] and TB.loc[(cb, x), "pos_months%"] >= TB.loc[("CORE", x), "pos_months%"]
                for x in ("OLD", "RECENT")),
            "S5 combined pos months >= 70% & R w/o top10% days > 0 (ALL, RECENT)": all(
                TB.loc[(cb, x), "pos_months%"] >= 70 and TB.loc[(cb, x), "R_wo_top10%days"] > 0 for x in ("ALL", "RECENT")),
        }
        v = list(crit.values())
        verdicts[sc] = "THIRD ENGINE MEETS OUR BAR" if all(v) else ("USEFUL THIRD ENGINE" if all(v[:4]) else "FAIL")
        lines.append("criteria:")
        lines += [f"  [{'P' if x else 'F'}] {k}" for k, x in crit.items()]
        lines.append(f"  => scenario {sc}: {verdicts[sc]}")
        print(f"scenario {sc} done ({time.time()-t0:.0f}s)", flush=True)

    lines.append(f"\n=== VERDICT trial 7: A (no commission) {verdicts['A']} | B ($1.5/side) {verdicts['B']}   (total {time.time()-t0:.0f}s)")
    reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
    pd.DataFrame([{"trial": 7, "date": str(pd.Timestamp.now()), "generator": "LEVELS method on #USSPX500",
                   "geometry": "v1.2 (SL 1.5 H1ATR, no TP)", "features": "v1.2", "model": "lgb yearly WF top5/2%",
                   "coverage": np.nan, "delta": np.nan, "verdict": f"A {verdicts['A']} / B {verdicts['B']}"}]).to_csv(
        reg, mode="a", header=not os.path.exists(reg), index=False)
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/t7_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
