"""Threshold scale fix for LEVELS. Plan: THRESHOLD_PLAN.md (frozen, sha in THRESHOLD_PLAN.sha256). Fix, not a trial.
    D:/trading_senior/.venv/Scripts/python.exe research/threshold/threshold_check.py
Canonical version, data to CUT (no HOLDOUT). Live yearly scores per seed come from research/seeds/out/seed_canon_scores.parquet.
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
for d in ("common", "trials"):
    sys.path.insert(0, os.path.join(HERE, "..", d))
import run_t11 as T11  # noqa: E402
from canon import canonical  # noqa: E402
from run_t4 import COST, CUT, book, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import PARAMS, build_trades  # noqa: E402

SEEDS = list(range(1, 11))
YEARS = range(2019, 2027)
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}
RES = os.path.join(HERE, "out")


def oof_scores(t, X, seed):
    """{year: array of OOF scores for the 12 months before Jan 1 of that year (NaN elsewhere)}."""
    y = (t.r > 0).astype(int).to_numpy()
    kw = dict(PARAMS) if seed is None else dict(PARAMS, random_state=seed)
    et, xt = t.entry_time, t.exit_time
    out = {}
    for yr in YEARS:
        s = pd.Timestamp(f"{yr}-01-01", tz="UTC")
        o = np.full(len(t), np.nan)
        for q in range(4):
            a, b = s - pd.DateOffset(months=12 - 3 * q), s - pd.DateOffset(months=9 - 3 * q)
            te = ((et >= a) & (et < b)).to_numpy()
            inq = te | ((xt >= a) & (xt < b)).to_numpy()
            tr = ((et < s) & (xt < s)).to_numpy() & ~inq
            o[te] = LGBMClassifier(**kw).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        out[yr] = o
    return out


def weights_fixed(t, p, oof):
    w = np.zeros(len(t)); et = t.entry_time
    for s, e in T11.periods("M"):
        if s < T11.EVAL0:
            continue
        ys = pd.Timestamp(f"{s.year}-01-01", tz="UTC")
        old = ((et >= s - pd.DateOffset(months=12)) & (et < ys)).to_numpy()
        cur = ((et >= ys) & (et < s)).to_numpy()
        ref = np.r_[oof[s.year][old], p[cur]]
        ref = ref[np.isfinite(ref)]
        m = ((et >= s) & (et < e)).to_numpy()
        if len(ref) and m.any():
            t5, t2 = np.quantile(ref, 0.95), np.quantile(ref, 0.98)
            w[m] = np.select([p[m] >= t2, p[m] >= t5], [2.0, 1.0], 0.0)
    return w


def stats(d, days, a, b):
    z = d[(d.entry_time >= a) & (d.entry_time < b)]
    dd = days[(days >= pd.Timestamp(a)) & (days < pd.Timestamp(b))]
    daily = z.groupby(trading_day(z.entry_time)).pnl.sum().reindex(dd, fill_value=0.0)
    eq = z.pnl.cumsum().to_numpy()
    return {"n": len(z), "meanR": z.r.mean(), "total_R": z.pnl.sum(), "sharpe": daily.mean() / daily.std() * np.sqrt(252),
            "max_dd": float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(z) else 0.0}


def jumps(t, w):
    mo = t.entry_time.dt.tz_convert(None).dt.to_period("M")
    rate = pd.Series(w > 0).groupby(mo.to_numpy()).mean() * 100
    out = []
    for yr in range(2020, 2027):
        after = rate[[pd.Period(f"{yr}-{m:02d}", "M") for m in (1, 2, 3)]].mean()
        before = rate[[pd.Period(f"{yr-1}-{m:02d}", "M") for m in (10, 11, 12)]].mean()
        out.append(after - before)
    return np.array(out), rate


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "THRESHOLD_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "THRESHOLD_PLAN.sha256")).read().split()[0], "plan changed"
    os.makedirs(RES, exist_ok=True); t0 = time.time()
    bars = load_bars("XAUUSD", allow_lockbox=True); bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    t, X = canonical(*build_trades(bars, cal, COST, 25.0))
    S = pd.read_parquet(os.path.join(HERE, "..", "seeds", "out", "seed_canon_scores.parquet"))
    assert (S.entry_time.to_numpy() == t.entry_time.to_numpy()).all() and (S.side.to_numpy() == t.side.to_numpy()).all()
    days = pd.Index(sorted(set(trading_day(pd.Series(bars.index)))))
    L = [f"=== threshold fix {pd.Timestamp.now()}  plan {h[:16]} (matches frozen); canonical; data to {bars.index[-1]} (no HOLDOUT)"]
    res, J, H, OOF = {}, {}, {}, {}
    arms = [(s, S[f"p_{s}"].to_numpy()) for s in SEEDS] + [("default", S["p_default"].to_numpy())]
    for s, p in arms:
        oof = oof_scores(t, X, None if s == "default" else s); OOF[s] = oof
        wc, wf = T11.weights(t, p), weights_fixed(t, p, oof)
        bc, bf = book(t, p, wc, bars), book(t, p, wf, bars)
        res[s] = {"cur": {pn: stats(bc, days, a, b) for pn, (a, b) in PER.items()}, "fix": {pn: stats(bf, days, a, b) for pn, (a, b) in PER.items()}}
        jc, rc = jumps(t, wc); jf, rf = jumps(t, wf); J[s] = (jc, jf)
        H[s] = {}
        for pn, (a, b) in PER.items():
            ms = rc[(rc.index >= pd.Period(a[:7], "M")) & (rc.index < pd.Period(b[:7], "M"))]
            hot = set(ms[ms >= ms.quantile(2 / 3)].index)
            bm = lambda d: int(d.entry_time.dt.tz_convert(None).dt.to_period("M").isin(hot).sum())  # noqa: E731
            H[s][pn] = (bm(bc), bm(bf))
        y = t.entry_time.dt.year.to_numpy()
        res[s]["rate"] = (pd.Series(wc > 0).groupby(y).mean() * 100, pd.Series(wf > 0).groupby(y).mean() * 100)
        print("arm", s, "done", f"{time.time()-t0:.0f}s", flush=True)
    # bagged (info): mean of seed scores, OOF = mean of seed OOF
    pm = S["p_mean"].to_numpy()
    oofm = {yr: np.nanmean(np.vstack([OOF[s][yr] for s in SEEDS]), axis=0) for yr in YEARS}
    bmc, bmf = book(t, pm, T11.weights(t, pm), bars), book(t, pm, weights_fixed(t, pm, oofm), bars)
    res["MEAN"] = {"cur": {pn: stats(bmc, days, a, b) for pn, (a, b) in PER.items()}, "fix": {pn: stats(bmf, days, a, b) for pn, (a, b) in PER.items()}}

    rows = []
    for s in SEEDS + ["default", "MEAN"]:
        for pn in PER:
            c, f = res[s]["cur"][pn], res[s]["fix"][pn]
            rows.append({"arm": s, "period": pn, "n cur": c["n"], "n fix": f["n"], "R cur": c["total_R"], "R fix": f["total_R"],
                         "sharpe cur": c["sharpe"], "sharpe fix": f["sharpe"], "dd cur": c["max_dd"], "dd fix": f["max_dd"],
                         "meanR cur": c["meanR"], "meanR fix": f["meanR"]})
    T = pd.DataFrame(rows).set_index(["arm", "period"])
    L += ["\n--- per arm (book after cap 3)", T.round(3).to_string()]
    jc = np.abs(np.vstack([J[s][0] for s in SEEDS])); jf = np.abs(np.vstack([J[s][1] for s in SEEDS]))
    L.append("\n--- jump at model switch: rate(Jan-Mar y) - rate(Oct-Dec y-1), pre-cap %, years 2020..2026, mean over 10 seeds")
    L.append("current: " + " ".join(f"{v:+.2f}" for v in np.vstack([J[s][0] for s in SEEDS]).mean(0)))
    L.append("fixed:   " + " ".join(f"{v:+.2f}" for v in np.vstack([J[s][1] for s in SEEDS]).mean(0)))
    c1 = jf.mean() <= 0.5 * jc.mean()
    L.append(f"mean |jump|: current {jc.mean():.2f}  fixed {jf.mean():.2f}  (ratio {jf.mean()/jc.mean():.2f}) -> rule 1 {'PASS' if c1 else 'FAIL'}")
    rc_ = pd.concat([res[s]["rate"][0] for s in SEEDS], axis=1).mean(1); rf_ = pd.concat([res[s]["rate"][1] for s in SEEDS], axis=1).mean(1)
    L.append("selection rate by year (info), mean of seeds: current " + str(rc_.loc[2019:].round(2).to_dict()) + "\n                                               fixed   " + str(rf_.loc[2019:].round(2).to_dict()))
    c2, c3 = True, True
    for pn in PER:
        hc = sum(H[s][pn][0] for s in SEEDS); hf = sum(H[s][pn][1] for s in SEEDS)
        ok2 = hf >= 0.9 * hc; c2 &= ok2
        dR = np.array([res[s]["fix"][pn]["total_R"] - res[s]["cur"][pn]["total_R"] for s in SEEDS])
        dS = np.array([res[s]["fix"][pn]["sharpe"] - res[s]["cur"][pn]["sharpe"] for s in SEEDS])
        base = np.mean([res[s]["cur"][pn]["total_R"] for s in SEEDS])
        ok3 = dR.mean() > -0.05 * base and dS.mean() > -0.05; c3 &= ok3
        L.append(f"{pn}: hot-month trades fixed/current {hf}/{hc} = {hf/hc*100:.1f}% -> {'ok' if ok2 else 'FAIL'} | "
                 f"paired dR mean {dR.mean():+.1f} (SE {dR.std(ddof=1)/np.sqrt(10):.1f}; {dR.mean()/base*100:+.1f}% of {base:.1f}), "
                 f"dSharpe mean {dS.mean():+.3f} (SE {dS.std(ddof=1)/np.sqrt(10):.3f}) -> {'ok' if ok3 else 'FAIL'}")
    L.append(f"\nrules: 1 jump halves {'PASS' if c1 else 'FAIL'} | 2 hot months >= 90% {'PASS' if c2 else 'FAIL'} | 3 not worse {'PASS' if c3 else 'FAIL'}")
    L.append(f"=> {'ADOPT the out-of-fold threshold reference' if (c1 and c2 and c3) else 'KEEP the current threshold (jump known and accepted)'}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(RES, "threshold_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
