"""Trial 11: LEVELS with monthly retraining and an R label. Rules and pass/fail: research/trials/T11_PREREG.md (frozen).

    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t11.py [--smoke]
Engine code in D:/trading_senior/src/tsr is only imported. Writes out/t11_*.parquet and t11_result.txt; appends trials.csv.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_t4 import COST, CUT, OUT, ROOT, STRESS, book, stats, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import PARAMS, build_trades  # noqa: E402

SMOKE = "--smoke" in sys.argv
TAG = "t11s" if SMOKE else "t11"
END = pd.Timestamp("2019-07-01", tz="UTC") if SMOKE else CUT
EVAL0 = pd.Timestamp("2019-01-01", tz="UTC")
RECENT0 = pd.Timestamp("2024-01-01", tz="UTC")
ARMS = {"Y_C": ("Y", "C"), "M_R": ("M", "R"), "Y_R": ("Y", "R"), "M_C": ("M", "C")}
P = "D:/trading_senior/data/processed/"


def periods(kind):
    """(start, end) of each scored period from 2018-01 to END."""
    starts = pd.date_range(pd.Timestamp("2018-01-01", tz="UTC"), END, freq="YS" if kind == "Y" else "MS")
    return [(s, min(s + (pd.DateOffset(years=1) if kind == "Y" else pd.DateOffset(months=1)), END)) for s in starts if s < END]


def score(t, X, kind, label):
    y = (t.r > 0).astype(int).to_numpy() if label == "C" else t.r.clip(-1.5, 4.0).to_numpy()
    p = np.full(len(t), np.nan)
    for s, e in periods(kind):
        tr = ((t.entry_time < s) & (t.exit_time < s)).to_numpy()
        te = ((t.entry_time >= s) & (t.entry_time < e)).to_numpy()
        if not te.any():
            continue
        if label == "C":
            m = LGBMClassifier(**PARAMS).fit(X[tr], y[tr]); p[te] = m.predict_proba(X[te])[:, 1]
        else:
            m = LGBMRegressor(**PARAMS).fit(X[tr], y[tr]); p[te] = m.predict(X[te])
    return p


def weights(t, p):
    """month M: 95th / 98th percentile of this arm's OOS scores in the 12 months before M."""
    w = np.zeros(len(t))
    et = t.entry_time
    for s, e in periods("M"):
        if s < EVAL0:
            continue
        ref = p[((et >= s - pd.DateOffset(months=12)) & (et < s)).to_numpy()]
        ref = ref[np.isfinite(ref)]
        m = ((et >= s) & (et < e)).to_numpy()
        if not len(ref) or not m.any():
            continue
        t5, t2 = np.quantile(ref, 0.95), np.quantile(ref, 0.98)
        w[m] = np.select([p[m] >= t2, p[m] >= t5], [2.0, 1.0], 0.0)
    return w


def win(ts):
    return np.where(ts < RECENT0, "OLD 2019-23", "RECENT 2024-26H1")


def table(d):
    rows = {"ALL": stats(d)}
    for k, g in d.groupby("win"):
        rows[k] = stats(g)
    T = pd.DataFrame(rows).T
    T["ret/dd"] = T.total_R / T.max_dd_R.abs()
    return T


def daily(d):
    return d.groupby(trading_day(d.entry_time)).pnl.sum()


def others():
    i5 = pd.read_parquet(P + "intra5_cd_tp2_book.parquet")
    sw = pd.read_parquet(P + "regime_gate_swarm_books.parquet"); sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
    t10 = pd.read_parquet(os.path.join(OUT, "t10_book_main.parquet"))
    out = {}
    for n, d, c in (("SWARM", sw, "r"), ("TREND", i5, "r_tp2"), ("T10", t10, "r")):
        s = pd.Series(d[c].to_numpy(), index=trading_day(pd.Series(pd.DatetimeIndex(d.entry_time)))).groupby(level=0).sum()
        out[n] = s
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(HERE, "T11_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "T11_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time()
    L = [f"=== Trial 11 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen){'  SMOKE' if SMOKE else ''}"]
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[bars.index < END]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < END + pd.Timedelta(days=2)]
    t, X = build_trades(bars, cal, COST, 25.0)
    tS, _ = build_trades(bars, cal, STRESS, 25.0)
    assert len(tS) == len(t) and (tS.entry_idx.to_numpy() == t.entry_idx.to_numpy()).all()
    L.append(f"bars {bars.index[0]} .. {bars.index[-1]}; trades {len(t):,}")
    print(f"trades built {len(t):,} ({time.time()-t0:.0f}s)", flush=True)

    books, P_ = {}, {}
    for arm, (kind, label) in ARMS.items():
        p = score(t, X, kind, label); P_[arm] = p
        w = weights(t, p)
        d = book(t, p, w, bars); d["win"] = win(d.entry_time)
        dS = book(tS, p, w, bars); dS["win"] = win(dS.entry_time)
        books[arm] = (d, dS)
        d.to_parquet(os.path.join(OUT, f"{TAG}_book_{arm}.parquet"))
        print(f"{arm} done: {len(d)} trades ({time.time()-t0:.0f}s)", flush=True)
    sc = t[["entry_time", "exit_time", "side", "r", "group"]].copy()
    for a in ARMS:
        sc["p_" + a] = P_[a]
    sc.to_parquet(os.path.join(OUT, f"{TAG}_scores.parquet"))

    keys = ["trades", "R_per_risk", "total_R", "max_dd_R", "ret/dd", "t_day", "flat_avg_r", "win%", "pos_days%",
            "pos_months%", "R_wo_top10%days"]
    for arm in ARMS:
        d, dS = books[arm]
        T = table(d); TS = table(dS)
        L += [f"\n--- {arm} ({'reference' if arm == 'Y_C' else 'JUDGED' if arm == 'M_R' else 'info'}) ---",
              T[keys].round(3).to_string(), "cost x2 R/risk: " + ", ".join(f"{k} {v:+.3f}" for k, v in TS.R_per_risk.items()),
              "by year R/risk: " + ", ".join(f"{y} {g.pnl.sum() / g.w.sum():+.3f} ({len(g)})" for y, g in d.groupby(d.entry_time.dt.year)),
              "long / short R/risk: " + ", ".join(f"{'L' if s > 0 else 'S'} {g.pnl.sum() / g.w.sum():+.3f} ({len(g)})" for s, g in d.groupby("side"))]
    # score overlap between arms: share of judged trades also in reference
    k = lambda d: set(zip(d.entry_idx, d.side))
    L.append(f"\ntrades of M_R also in Y_C: {len(k(books['M_R'][0]) & k(books['Y_C'][0])) / max(len(books['M_R'][0]), 1):.1%}")

    ref, jud = books["Y_C"][0], books["M_R"][0]
    Tr, Tj, TjS = table(ref), table(jud), table(books["M_R"][1])
    dr, dj = daily(ref), daily(jud)
    idx = dr.index.union(dj.index)
    D = dj.reindex(idx, fill_value=0) - dr.reindex(idx, fill_value=0)
    t_pair = D.mean() / (D.std(ddof=1) / np.sqrt(len(D))) if len(D) > 2 else np.nan
    L.append(f"\npaired daily difference M_R - Y_C: mean {D.mean():+.4f} R/day over {len(D)} days, t {t_pair:.2f}, sum {D.sum():+.1f}")

    ny = jud.entry_time.dt.tz_convert("America/New_York").dt.hour
    asia = jud.pnl[(ny >= 18) | (ny < 3)].sum() / jud.pnl.sum() if jud.pnl.sum() else np.nan
    corr = {}
    if not SMOKE:
        O = others()
        dj_r = dj[dj.index >= pd.Timestamp("2024-01-01")]
        for n, s in O.items():
            s = s[(s.index >= pd.Timestamp("2024-01-01")) & (s.index < pd.Timestamp("2026-07-01"))]
            ii = s.index.union(dj_r.index)
            corr[n] = float(np.corrcoef(dj_r.reindex(ii, fill_value=0), s.reindex(ii, fill_value=0))[0, 1])
        for arm in ("Y_C", "Y_R", "M_C"):
            da = daily(books[arm][0]); da = da[da.index >= pd.Timestamp("2024-01-01")]
            L.append(f"info corr {arm}: " + ", ".join(f"{n} {np.corrcoef(da.reindex(s.index.union(da.index), fill_value=0), s.reindex(s.index.union(da.index), fill_value=0))[0, 1]:+.3f}" for n, s in ((n, s[(s.index >= pd.Timestamp('2024-01-01')) & (s.index < pd.Timestamp('2026-07-01'))]) for n, s in O.items())))
    L.append(f"M_R independence: corr RECENT {', '.join(f'{k} {v:+.3f}' for k, v in corr.items())}; Asia share of R (ALL) {asia:.1%}")

    G = {"G1 R/risk > Y_C in OLD and RECENT": all(Tj.loc[w_, "R_per_risk"] > Tr.loc[w_, "R_per_risk"] for w_ in ("OLD 2019-23", "RECENT 2024-26H1") if w_ in Tj.index and w_ in Tr.index),
         "G2 paired daily t >= 2": t_pair >= 2.0,
         "G3 ret/dd ALL >= Y_C": Tj.loc["ALL", "ret/dd"] >= Tr.loc["ALL", "ret/dd"],
         "G4 cost x2 R/risk ALL > 0": TjS.loc["ALL", "R_per_risk"] > 0,
         "G5 corr < 0.20 with SWARM/TREND/T10 and Asia share <= 30%": bool(corr) and all(v < 0.20 for v in corr.values()) and asia <= 0.30}
    L.append("\ncriteria (M_R vs Y_C):")
    L += [f"  [{'P' if v else 'F'}] {k}" for k, v in G.items()]
    verdict = "PASS" if all(G.values()) else "FAIL"
    L.append(f"\n=== VERDICT trial 11: {verdict}   (total {time.time()-t0:.0f}s)")
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(OUT, f"{TAG}_result.txt"), "w", encoding="utf-8").write(txt)
    if not SMOKE:
        reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
        pd.DataFrame([{"trial": 11, "date": str(pd.Timestamp.now()), "generator": "LEVELS v1.2 level breaks",
                       "geometry": "SL 1.5 H1ATR, no TP, news/16:55 exit", "features": "v1.2 event_features",
                       "model": "lgb monthly expanding, R label clipped [-1.5,4], top5/2% (vs yearly classifier)",
                       "coverage": round(Tj.loc["ALL", "trades"] / Tj.loc["ALL", "days"], 2),
                       "delta": Tj.loc["ALL", "R_per_risk"] - Tr.loc["ALL", "R_per_risk"], "verdict": verdict}]
                     ).to_csv(reg, mode="a", header=not os.path.exists(reg), index=False)


if __name__ == "__main__":
    main()
