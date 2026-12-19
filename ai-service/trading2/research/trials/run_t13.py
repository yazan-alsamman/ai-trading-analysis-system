"""Trial 13: final demo version (canonical order, current threshold, mean of 30 seeds 101..130). Rules: T13_PREREG.md (frozen).
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t13.py
Phase 1 reads bars only up to CUT. Phase 2 (HOLDOUT, bag-30 only) runs only if the three phase-1 rules pass.
The month after the HOLDOUT (from 2026-11-06) is never read.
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
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "common"))
import run_t11 as T11  # noqa: E402
from canon import canonical  # noqa: E402
from run_t4 import COST, CUT, OUT, book, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import PARAMS, build_trades  # noqa: E402

SEEDS = list(range(101, 131))
NSPLIT, SPLIT_SEED = 20, 20261210
END = pd.Timestamp("2026-11-05 22:00", tz="UTC")
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}
HOLD = ("2026-07-01", "2026-11-06")


def load(E):
    bars = load_bars("XAUUSD", allow_lockbox=True); bars = bars[bars.index < E]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < E + pd.Timedelta(days=2)]
    t, X = canonical(*build_trades(bars, cal, COST, 25.0))
    return bars, t, X


def fit_models(t, X, seed):
    y = (t.r > 0).astype(int).to_numpy(); M = {}
    for s, e in T11.periods("Y"):
        tr = ((t.entry_time < s) & (t.exit_time < s)).to_numpy()
        M[s] = LGBMClassifier(**dict(PARAMS, random_state=seed)).fit(X[tr], y[tr])
    return M


def apply(M, t, X):
    p = np.full(len(t), np.nan)
    for s, e in T11.periods("Y"):
        te = ((t.entry_time >= s) & (t.entry_time < e)).to_numpy()
        if te.any():
            p[te] = M[s].predict_proba(X[te])[:, 1]
    return p


def keys(d):
    d = d.sort_values(["entry_idx", "side"], kind="stable")
    return set(zip(d.entry_idx, d.side, d.groupby(["entry_idx", "side"]).cumcount()))


def pstats(d, days, a, b):
    z = d[(d.entry_time >= a) & (d.entry_time < b)]
    dd = days[(days >= pd.Timestamp(a)) & (days < pd.Timestamp(b))]
    daily = z.groupby(trading_day(z.entry_time)).pnl.sum().reindex(dd, fill_value=0.0)
    eq = z.pnl.cumsum().to_numpy()
    return {"n": len(z), "meanR": z.r.mean(), "total_R": z.pnl.sum(), "sharpe": daily.mean() / daily.std() * np.sqrt(252),
            "max_dd": float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(z) else 0.0}


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "T13_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "T13_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time(); T11.END = CUT
    L = [f"=== Trial 13 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen)", "--- PHASE 1 (development, bars to CUT)"]
    bars, t, X = load(CUT)
    days = pd.Index(sorted(set(trading_day(pd.Series(bars.index)))))
    L.append(f"bars .. {bars.index[-1]}; candidates {len(t)}")
    MOD, P, B = {}, {}, {}
    for s in SEEDS:
        MOD[s] = fit_models(t, X, s); P[s] = apply(MOD[s], t, X); B[s] = book(t, P[s], T11.weights(t, P[s]), bars)
        print("seed", s, f"{time.time()-t0:.0f}s", flush=True)
    PM = np.vstack([P[s] for s in SEEDS])
    p30 = PM.mean(0); w30 = T11.weights(t, p30); B30 = book(t, p30, w30, bars)
    # rule 3
    ok3, rows = {}, []
    for pn, (a, b) in PER.items():
        single = pd.DataFrame([pstats(B[s], days, a, b) for s in SEEDS])
        bag = pstats(B30, days, a, b)
        ok3[pn] = bag["total_R"] >= 0.95 * single.total_R.mean() and bag["sharpe"] >= single.sharpe.mean() - 0.05
        rows.append({"period": pn, "bag30 n": bag["n"], "bag30 meanR": bag["meanR"], "bag30 total_R": bag["total_R"],
                     "bag30 sharpe": bag["sharpe"], "bag30 max_dd": bag["max_dd"], "single mean total_R": single.total_R.mean(),
                     "single sd total_R": single.total_R.std(), "single mean sharpe": single.sharpe.mean(),
                     "single worst dd": single.max_dd.min(), "rule3": ok3[pn]})
    L += ["\n--- rule 3: bag-30 vs mean of its 30 single seeds", pd.DataFrame(rows).set_index("period").round(3).to_string()]
    # rules 1 and 2
    rng = np.random.default_rng(SPLIT_SEED)
    J = {pn: [] for pn in PER}; G = {pn: [] for pn in PER}
    for k in range(NSPLIT):
        perm = rng.permutation(30); A, Bi = perm[:15], perm[15:]
        ba = book(t, PM[A].mean(0), T11.weights(t, PM[A].mean(0)), bars)
        bb = book(t, PM[Bi].mean(0), T11.weights(t, PM[Bi].mean(0)), bars)
        for pn, (a, b) in PER.items():
            za, zb = ba[(ba.entry_time >= a) & (ba.entry_time < b)], bb[(bb.entry_time >= a) & (bb.entry_time < b)]
            ka, kb = keys(za), keys(zb)
            J[pn].append(len(ka & kb) / len(ka | kb) * 100)
            G[pn].append(abs(za.pnl.sum() - zb.pnl.sum()) / ((za.pnl.sum() + zb.pnl.sum()) / 2) * 100)
        print("split", k, f"{time.time()-t0:.0f}s", flush=True)
    ok1 = {pn: np.mean(J[pn]) >= 85 for pn in PER}
    ok2 = {pn: np.mean(G[pn]) <= 5 and np.max(G[pn]) <= 15 for pn in PER}
    L.append("\n--- rules 1 and 2: 20 random 15/15 splits")
    for pn in PER:
        L.append(f"{pn}: Jaccard mean {np.mean(J[pn]):.1f}% [min {np.min(J[pn]):.1f}, max {np.max(J[pn]):.1f}] -> {'ok' if ok1[pn] else 'FAIL'} | "
                 f"|total R gap| mean {np.mean(G[pn]):.1f}% worst split {np.max(G[pn]):.1f}% -> {'ok' if ok2[pn] else 'FAIL'}")
    # descriptive
    L.append("\n--- descriptive (no decision): bag-30, mean r by weight")
    for pn, (a, b) in PER.items():
        m = ((t.entry_time >= a) & (t.entry_time < b)).to_numpy()
        z = B30[(B30.entry_time >= a) & (B30.entry_time < b)]
        L.append(f"{pn}: pre-cap  top2% (w2) n {(m & (w30 == 2)).sum()} r {t.r[m & (w30 == 2)].mean():+.3f} | 2-5% (w1) n {(m & (w30 == 1)).sum()} r {t.r[m & (w30 == 1)].mean():+.3f}"
                 f"  || book  w2 n {(z.w == 2).sum()} r {z.r[z.w == 2].mean():+.3f} | w1 n {(z.w == 1).sum()} r {z.r[z.w == 1].mean():+.3f}")
    mo = t.entry_time.dt.tz_convert(None).dt.to_period("M")
    rate = (pd.Series(w30 > 0).groupby(mo.to_numpy()).mean() * 100)
    rate = rate[(rate.index >= pd.Period("2019-01", "M")) & (rate.index < pd.Period("2026-07", "M"))]
    L.append(f"monthly pre-cap selection rate 2019-01..2026-06 (bag-30): min {rate.min():.2f}% p1 {rate.quantile(.01):.2f}% p5 {rate.quantile(.05):.2f}% "
             f"median {rate.median():.2f}% p95 {rate.quantile(.95):.2f}% p99 {rate.quantile(.99):.2f}% max {rate.max():.2f}%")
    passed = all(ok1.values()) and all(ok2.values()) and all(ok3.values())
    L.append(f"\nPHASE 1: rule1 {ok1} rule2 {ok2} rule3 {ok3} -> {'PASS' if passed else 'FAIL'}")
    pd.DataFrame({"entry_time": t.entry_time, "side": t.side, "r": t.r, "p30": p30, "w30": w30}).to_parquet(os.path.join(OUT, "t13_dev_scores.parquet"))
    B30.to_parquet(os.path.join(OUT, "t13_bag30_dev_book.parquet"))
    if not passed:
        L.append("=> rules failed: HOLDOUT NOT opened. Demo runs the DEFAULT seed on the canonical version; "
                 "expectation = seed mean (+0.125R/trade, +45R/yr, Sharpe 1.27), not that seed's book.")
    else:
        L.append("\n--- PHASE 2 (HOLDOUT, bag-30 only, same phase-1 models)")
        T11.END = END
        bars2, t2, X2 = load(END)
        n0 = len(t)
        same = (t2.entry_idx.to_numpy()[:n0] == t.entry_idx.to_numpy()).all() and (t2.level_col.to_numpy()[:n0] == t.level_col.to_numpy()).all()
        assert same, "development rows differ between CUT and END builds"
        p2 = np.vstack([apply(MOD[s], t2, X2) for s in SEEDS]).mean(0)
        assert np.allclose(p2[:n0], p30, equal_nan=True)
        B2 = book(t2, p2, T11.weights(t2, p2), bars2)
        z = B2[(B2.entry_time >= HOLD[0]) & (B2.entry_time < HOLD[1])]
        sr = z.r.mean()
        L.append(f"HOLDOUT bag-30 book (after cap 3): trades {len(z)}  unweighted mean r {sr:+.3f}  win {(z.r > 0).mean()*100:.1f}%  "
                 f"weighted total {z.pnl.sum():+.1f}R  (safety rule: unweighted mean r >= -0.10)")
        if sr >= -0.10:
            L.append("=> PASS: demo runs the bag-30 version; expectation = seed mean (+0.125R/trade, +45R/yr, Sharpe 1.27). "
                     "Passing the safety check is not proof; the forward (trial 14) is.")
        else:
            L.append("=> SAFETY HIT: stop and review before the demo (not 'the system is dead').")
        B2.to_parquet(os.path.join(OUT, "t13_bag30_book_to_holdout.parquet"))
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUT, "t13_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
