"""Seed check for the LEVELS model. Plan: SEED_PLAN.md (frozen, sha in SEED_PLAN.sha256). Descriptive, not a trial.
    D:/trading_senior/.venv/Scripts/python.exe research/seeds/seed_check.py
Data cut at trial-11 CUT (2026-06-30 21:00 UTC). Judged: 2019-23 and 2024..2026-06.
"""
from __future__ import annotations

import hashlib
import itertools
import os
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
TRI = os.path.join(HERE, "..", "trials")
sys.path.insert(0, TRI)
import run_t11 as T11  # noqa: E402
from run_t4 import COST, CUT, OUT, book, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import PARAMS, build_trades  # noqa: E402

SEEDS = list(range(1, 11))
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}
RES = os.path.join(HERE, "out")


def score(t, X, seed):
    y = (t.r > 0).astype(int).to_numpy()
    kw = dict(PARAMS) if seed is None else dict(PARAMS, random_state=seed)
    p = np.full(len(t), np.nan)
    for s, e in T11.periods("Y"):
        tr = ((t.entry_time < s) & (t.exit_time < s)).to_numpy()
        te = ((t.entry_time >= s) & (t.entry_time < e)).to_numpy()
        if te.any():
            p[te] = LGBMClassifier(**kw).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    return p


def q90_95(t, p):
    """per month: trailing-12m 90% and 95% quantiles (same reference set as T11.weights)."""
    lo, hi = np.full(len(t), np.nan), np.full(len(t), np.nan)
    et = t.entry_time
    for s, e in T11.periods("M"):
        if s < T11.EVAL0:
            continue
        ref = p[((et >= s - pd.DateOffset(months=12)) & (et < s)).to_numpy()]
        ref = ref[np.isfinite(ref)]
        m = ((et >= s) & (et < e)).to_numpy()
        if len(ref) and m.any():
            lo[m], hi[m] = np.quantile(ref, 0.90), np.quantile(ref, 0.95)
    return lo, hi


def keys(d):
    d = d.sort_values(["entry_idx", "side"], kind="stable")
    k = d.groupby(["entry_idx", "side"]).cumcount()
    return set(zip(d.entry_idx, d.side, k))


def pstats(d, days):
    out = {}
    for pn, (a, b) in PER.items():
        z = d[(d.entry_time >= a) & (d.entry_time < b)]
        dd = days[(days >= pd.Timestamp(a)) & (days < pd.Timestamp(b))]
        daily = z.groupby(trading_day(z.entry_time)).pnl.sum().reindex(dd, fill_value=0.0)
        eq = z.pnl.cumsum().to_numpy()
        mdd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(z) else 0.0
        out[pn] = {"n": len(z), "meanR": z.r.mean(), "total_R": z.pnl.sum(),
                   "sharpe": daily.mean() / daily.std() * np.sqrt(252), "max_dd": mdd}
    return out


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "SEED_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "SEED_PLAN.sha256")).read().split()[0], "plan changed"
    os.makedirs(RES, exist_ok=True)
    t0 = time.time()
    bars = load_bars("XAUUSD", allow_lockbox=True); bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    t, X = build_trades(bars, cal, COST, 25.0)
    days = pd.Index(sorted(set(trading_day(pd.Series(bars.index)))))
    L = [f"=== seed check {pd.Timestamp.now()}  plan {h[:16]} (matches frozen)", f"candidates {len(t)}  bars .. {bars.index[-1]}"]

    P, W, Bk = {}, {}, {}
    for sd in [None] + SEEDS:
        p = score(t, X, sd); w = T11.weights(t, p)
        P[sd], W[sd], Bk[sd] = p, w, book(t, p, w, bars)
        print("seed", sd, "done", len(Bk[sd]), f"{time.time()-t0:.0f}s", flush=True)
    old = pd.read_parquet(os.path.join(OUT, "t11_book_Y_C.parquet"))
    rep = len(Bk[None]) == len(old) and np.isclose(Bk[None].pnl.sum(), old.pnl.sum())
    L.append(f"REPRO default seed vs trial 11: trades {len(Bk[None])} vs {len(old)}, pnl {Bk[None].pnl.sum():.3f} vs {old.pnl.sum():.3f} -> {'OK' if rep else 'MISMATCH'}")
    assert rep, "default seed does not reproduce trial 11"
    pm = np.nanmean(np.vstack([P[s] for s in SEEDS]), axis=0)
    pm[np.all(np.isnan(np.vstack([P[s] for s in SEEDS])), axis=0)] = np.nan
    wm = T11.weights(t, pm); Bm = book(t, pm, wm, bars)

    # 2 + 4: per-seed stats and mean arm
    rows = {("default" if s is None else f"seed{s}"): pstats(Bk[s], days) for s in [None] + SEEDS}
    rows["MEAN of 10"] = pstats(Bm, days)
    ST = pd.DataFrame({(k, pn): v for k, d in rows.items() for pn, v in d.items()}).T
    L += ["\n--- per seed (book after cap 3; total_R weighted)", ST.round(3).to_string()]
    dec = {}
    for pn in PER:
        tot = np.array([rows[f"seed{s}"][pn]["total_R"] for s in SEEDS]); sh = np.array([rows[f"seed{s}"][pn]["sharpe"] for s in SEEDS])
        spread = tot.std(ddof=1) / tot.mean() * 100
        mr = rows["MEAN of 10"][pn]
        L.append(f"{pn}: total_R seeds mean {tot.mean():.1f} sd {tot.std(ddof=1):.1f} ({spread:.1f}% of mean) min {tot.min():.1f} max {tot.max():.1f}; "
                 f"sharpe mean {sh.mean():.2f} [{sh.min():.2f}..{sh.max():.2f}]; MEAN arm total {mr['total_R']:.1f} (beats {int((tot < mr['total_R']).sum())}/10 seeds), "
                 f"sharpe {mr['sharpe']:.2f} (beats {int((sh < mr['sharpe']).sum())}/10), dd {mr['max_dd']:.1f}")
        dec[pn] = {"spread": spread}

    # 1: Jaccard on book trades
    for pn, (a, b) in PER.items():
        ks = {s: keys(Bk[s][(Bk[s].entry_time >= a) & (Bk[s].entry_time < b)]) for s in SEEDS}
        jj = np.array([len(ks[i] & ks[j]) / len(ks[i] | ks[j]) for i, j in itertools.combinations(SEEDS, 2)]) * 100
        kd = keys(Bk[None][(Bk[None].entry_time >= a) & (Bk[None].entry_time < b)])
        jd = np.array([len(kd & ks[s]) / len(kd | ks[s]) for s in SEEDS]) * 100
        L.append(f"{pn}: Jaccard book trades, seed pairs: median {np.median(jj):.1f}% [{jj.min():.1f}..{jj.max():.1f}]; default vs seeds median {np.median(jd):.1f}%")
        dec[pn]["jacc"] = np.median(jj)

    # 3: all-seed vs some-seed trades (unweighted r)
    U = pd.concat([Bk[s].assign(k=Bk[s].sort_values(["entry_idx", "side"], kind="stable").groupby(["entry_idx", "side"]).cumcount(), seed=s) for s in SEEDS])
    G = U.groupby(["entry_idx", "side", "k"]).agg(cnt=("seed", "nunique"), r=("r", "first"), entry_time=("entry_time", "first"))
    L.append("\n--- trades by how many of the 10 seeds picked them (unweighted mean r)")
    for pn, (a, b) in PER.items():
        g = G[(G.entry_time >= a) & (G.entry_time < b)]
        bands = pd.cut(g.cnt, [0, 3, 6, 9, 10], labels=["1-3", "4-6", "7-9", "all 10"])
        L.append(pn + "\n" + g.groupby(bands, observed=True).r.agg(["size", "mean"]).round(3).to_string())

    # 5: near-miss band (between trailing q90 and q95), uncapped, unweighted
    L.append("\n--- near-miss band: candidates between trailing 90% and 95% (unweighted r, no cap)")
    for pn, (a, b) in PER.items():
        m = ((t.entry_time >= a) & (t.entry_time < b)).to_numpy()
        vals = []
        for s in SEEDS:
            lo, hi = q90_95(t, P[s]); sel = m & (P[s] >= lo) & (P[s] < hi); vals.append((sel.sum(), t.r[sel].mean()))
        lo, hi = q90_95(t, pm); sel = m & (pm >= lo) & (pm < hi)
        L.append(f"{pn}: single seeds mean r {np.mean([v[1] for v in vals]):.3f} [{min(v[1] for v in vals):.3f}..{max(v[1] for v in vals):.3f}] n~{int(np.mean([v[0] for v in vals]))}; "
                 f"MEAN arm {t.r[sel].mean():.3f} n {sel.sum()}")

    # 6: actual selection rate (pre-cap, w>0) per seed per year
    y = t.entry_time.dt.year
    SR = pd.DataFrame({("default" if s is None else f"s{s}"): pd.Series(W[s] > 0).groupby(y.to_numpy()).mean() * 100 for s in [None] + SEEDS})
    SR["MEAN"] = pd.Series(wm > 0).groupby(y.to_numpy()).mean() * 100
    L += ["\n--- actual selection rate % (pre-cap, score >= trailing 95%) by year", SR.loc[2019:].round(2).to_string()]

    ok = all(dec[pn]["jacc"] >= 90 and dec[pn]["spread"] <= 5 for pn in PER)
    L.append("\nrule: median Jaccard >= 90% AND total-R sd <= 5% of mean, both periods")
    L += [f"  {pn}: Jaccard {dec[pn]['jacc']:.1f}%  spread {dec[pn]['spread']:.1f}%" for pn in PER]
    L.append(f"=> {'noise small: bagging topic closed' if ok else 'noise not small: write a formal bagging trial (30-50 seeds), judged on return/DD and Sharpe'}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(RES, "seed_result.txt"), "w", encoding="utf-8").write(txt)
    pd.DataFrame({**{f"p_{'default' if s is None else s}": P[s] for s in [None] + SEEDS}, "p_mean": pm,
                  "entry_time": t.entry_time, "side": t.side, "r": t.r}).to_parquet(os.path.join(RES, "seed_scores.parquet"))


if __name__ == "__main__":
    main()
