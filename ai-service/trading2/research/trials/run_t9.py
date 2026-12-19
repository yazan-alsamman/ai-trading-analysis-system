"""Trial 9: move-size model at level touches + OCO stop orders. Rules: research/trials/T9_PREREG.md (frozen).

Run with the earlier project's environment:
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t9.py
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
from run_t4 import COST, CUT, OUT, ROOT, STRESS, book, by_window, placebo, window  # noqa: E402
from run_t6 import START, day_series  # noqa: E402
from run_t6 import stats as dstats  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import LEVEL_COLS, context_arrays, event_features, next_news_utc  # noqa: E402
from tsr.levels import build_levels, day_end_utc, htf_atr  # noqa: E402
from tsr.pipeline import GROUP_CODE, PARAMS  # noqa: E402
from tsr.setups import level_events  # noqa: E402

N_PLACEBO = 200
SIGNED = ["day_move", "prev_day_ret", "trend_h1", "trend_h4", "slope_h4", "mom_15", "mom_60", "mom_240", "break_body"]
KEEP = ["vol_regime", "m1_vs_h1_atr", "h1_vs_d1_atr", "day_range_rel", "hour", "mins", "dow", "tickvol_rel", "spread_rel",
        "group", "breaks_before", "pos_in_prev_day"]
STORY = ["rng30", "rng120", "dwell60", "touch240", "touch_day", "cross_day"]


def auc(y, s):
    y = np.asarray(y)
    r = pd.Series(s).rank().to_numpy()
    n1, n0 = y.sum(), len(y) - y.sum()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def oco(bars, ev, A, cost):
    """Simulate both legs; return one trade per event (earliest fill; same bar -> worse result)."""
    idx = bars.index
    c = bars.close.to_numpy()
    i = ev.i.to_numpy()
    base = pd.DataFrame({"ts": idx[i], "entry_type": "stop", "expiry_bars": 60, "sl_dist": A[i], "tp_r": 1.5,
                         "force_exit_ts": ev.force_exit_ts.to_numpy()})
    legs = []
    for s in (1, -1):
        o = base.assign(side=s, entry_price=c[i] + s * 0.5 * A[i])
        legs.append(simulate(bars, o, cost))
    b, s_ = legs
    fb, fs = b.filled.to_numpy(), s_.filled.to_numpy()
    eb = np.where(fb, b.entry_idx, np.iinfo(np.int64).max)
    es = np.where(fs, s_.entry_idx, np.iinfo(np.int64).max)
    take_b = (eb < es) | ((eb == es) & fb & (b.r.to_numpy() <= s_.r.to_numpy()))
    t = pd.concat([b[take_b], s_[~take_b]]).sort_index()
    t = t[(fb | fs)]
    t["eid"] = t.index
    t["group"] = ev.group.to_numpy()[t.index]
    t["period"] = ""
    return t.reset_index(drop=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/trials/T9_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/trials/T9_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time()
    lines = [f"=== Trial 9 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen)"]
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    idx = bars.index
    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    h_, l_, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()

    ev = level_events(bars, lv)
    ev = ev[ev.kind.str.startswith("touch")].sort_values("i").reset_index(drop=True)
    ev = ev[(ev.i < len(bars) - 130) & np.isfinite(A[ev.i.to_numpy()])].reset_index(drop=True)
    ev["breaks_before"] = ev.groupby("day").cumcount()
    i = ev.i.to_numpy()
    app = np.where(ev.kind == "touch_from_below", 1, -1)
    # label: big move either way within 120 bars
    fmax = pd.Series(h_).rolling(120).max().shift(-120).to_numpy()
    fmin = pd.Series(l_).rolling(120).min().shift(-120).to_numpy()
    y = ((fmax[i] - c[i] >= 1.5 * A[i]) | (c[i] - fmin[i] >= 1.5 * A[i])).astype(int)
    # features
    arr = context_arrays(bars, lv)
    F = event_features(arr, i, np.ones(len(i), dtype=np.int64), ev.level.to_numpy(),
                       ev.group.map(GROUP_CODE).fillna(-1).to_numpy(), ev.breaks_before.to_numpy())
    X = F[KEEP].copy()
    for k in SIGNED:
        X["abs_" + k] = F[k].abs()
    S = story_features(h_, l_, c, A, day_first_index(lv["day"].to_numpy().astype("int64")), lv[LEVEL_COLS].to_numpy(),
                       i, app, ev.level.to_numpy())
    S = pd.DataFrame(S, columns=NAMES)
    for k in STORY:
        X[k] = S[k].to_numpy()
    sig_ts = idx[i]
    nxt = next_news_utc(cal, sig_ts + pd.Timedelta(minutes=1))
    X["mins_to_news"] = np.minimum(((nxt - sig_ts).total_seconds() / 60).fillna(1440).to_numpy(), 1440)
    X = X.reset_index(drop=True)
    fe = day_end_utc(ev.day.to_numpy())
    nn = nxt - pd.Timedelta(minutes=5)
    ev["force_exit_ts"] = fe.where(~np.asarray(nn.notna() & (nn < fe)), nn)
    print(f"locations {len(ev):,}, big-move rate {y.mean():.3f} ({time.time()-t0:.0f}s)", flush=True)

    # monthly walk-forward size model
    st = pd.Series(sig_ts.tz_convert(None))
    p = np.full(len(ev), np.nan)
    for M in pd.period_range("2018-01", "2026-06", freq="M"):
        m0, m1 = M.start_time, (M + 1).start_time
        te = ((st >= m0) & (st < m1)).to_numpy()
        if te.any():
            tr = (st < m0 - pd.Timedelta(days=2)).to_numpy()
            p[te] = LGBMClassifier(**PARAMS).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    print(f"size model done ({time.time()-t0:.0f}s)", flush=True)
    per = st.dt.to_period("M")
    pct = np.full(len(ev), np.nan)
    for M in per[per >= pd.Period("2019-01", "M")].unique():
        ref = np.sort(p[((per >= pd.Period("2018-01", "M")) & (per < M)).to_numpy()])
        m = (per == M).to_numpy()
        pct[m] = np.searchsorted(ref, p[m], side="right") / len(ref)
    ev19 = (st >= pd.Timestamp("2019-01-01")).to_numpy()
    win_ev = window(pd.Series(sig_ts))
    lines.append(f"locations 2019+: {ev19.sum():,}; big-move rate {y[ev19].mean():.3f}")
    for wn in ("OLD 2019-23", "RECENT 2024-26H1"):
        m = ev19 & (win_ev == wn)
        lines.append(f"size-model OOS AUC {wn}: {auc(y[m], p[m]):.3f}")
    auc_old = auc(y[ev19 & (win_ev == 'OLD 2019-23')], p[ev19 & (win_ev == 'OLD 2019-23')])
    auc_rec = auc(y[ev19 & (win_ev == 'RECENT 2024-26H1')], p[ev19 & (win_ev == 'RECENT 2024-26H1')])

    # OCO trades
    T = oco(bars, ev, A, COST)
    TS = oco(bars, ev, A, STRESS)
    for tt in (T, TS):
        tt["p"], tt["pct"] = p[tt.eid], pct[tt.eid]
    T = T[T.entry_time >= START].reset_index(drop=True)
    TS = TS[TS.entry_time >= START].reset_index(drop=True)
    T.to_parquet(f"{OUT}/t9_oco_trades.parquet")
    lines.append(f"OCO filled trades 2019+: {len(T):,} (fill rate {len(T) / ev19.sum():.2f}); all, no model: mean r {T.r.mean():+.4f}")
    big_by_dec = pd.DataFrame({"dec": pd.qcut(T.pct, 10, labels=False, duplicates="drop"), "r": T.r}).groupby("dec").r.agg(["size", "mean"])
    lines += ["OCO mean r by score decile (2019+):", big_by_dec.round(3).T.to_string()]

    glv = build_levels(load_bars("XAUUSD", allow_lockbox=True).loc[lambda d: d.index < CUT], 25.0)
    days = pd.DatetimeIndex(sorted(set(glv.loc[glv.index >= START, "day"])))
    L = pd.read_parquet(f"{OUT}/t4_book_main.parquet")
    Cb = pd.read_parquet(f"{OUT}/t6_compress_book.parquet")
    core = day_series(L, days) + 0.5 * day_series(Cb, days)
    old_m, rec_m = days < pd.Timestamp("2024-01-01"), days >= pd.Timestamp("2024-01-01")

    res = {}
    for name, q in (("MAIN top20%", 0.80), ("top10% (info)", 0.90), ("top40% (info)", 0.60), ("all (info)", 0.0)):
        w = (T.pct.to_numpy() >= q).astype(float)
        d = book(T, T.p.to_numpy(), w, bars)
        d["win"] = window(d.entry_time)
        s = by_window(d)
        dS = book(TS, TS.p.to_numpy(), (TS.pct.to_numpy() >= q).astype(float), bars)
        sS = dS.pnl.sum() / dS.w.sum()
        res[name] = (w, d, s, sS)
        d.to_parquet(f"{OUT}/t9_book_{name.split()[0]}.parquet")
        yearly = d.groupby(d.entry_time.dt.year).apply(lambda g: pd.Series({"trades": len(g), "R": g.pnl.mean(), "total": g.pnl.sum()})).round(3)
        lines += [f"\n--- {name} ---", s.round(3).to_string(), f"cost x2 R/risk ALL {sS:+.3f}",
                  "by year:\n  " + yearly.T.to_string().replace("\n", "\n  ")]
    print(f"books done ({time.time()-t0:.0f}s)", flush=True)

    w, d, s, sS = res["MAIN top20%"]
    rng = np.random.default_rng(20261207)
    P = pd.DataFrame([placebo(T, w, bars, rng) for _ in range(N_PLACEBO)])
    lines.append(f"\nplacebo (MAIN counts) R/risk ALL: median {P['ALL'].median():+.4f} p95 {P['ALL'].quantile(.95):+.4f}")
    eng = day_series(d, days)
    books = {"CORE": core, "CORE + 0.5 ENG": core + 0.5 * eng, "ENG alone": eng}
    TB = pd.DataFrame({(n, wn): dstats(bk[m]) for n, bk in books.items()
                       for wn, m in (("ALL", slice(None)), ("OLD", old_m), ("RECENT", rec_m))}).T.drop(columns="trades")
    cd = np.corrcoef(core, eng)[0, 1]
    mc, me = core.groupby(core.index.to_period("M")).sum(), eng.groupby(eng.index.to_period("M")).sum()
    cm = np.corrcoef(mc, me)[0, 1]
    lines += [f"corr with CORE daily {cd:+.3f}, monthly {cm:+.3f}", "books:", TB.round(3).to_string()]
    A_, O, R_ = s.loc["ALL 2019-26H1"], s.loc["OLD 2019-23"], s.loc["RECENT 2024-26H1"]
    cb = "CORE + 0.5 ENG"
    crit = {
        "S0 size AUC >= 0.60 OLD & RECENT": auc_old >= 0.60 and auc_rec >= 0.60,
        "S1 >0 OLD&RECENT, t>=2, > placebo p95": O.R_per_risk > 0 and R_.R_per_risk > 0 and A_.t_day >= 2
        and A_.R_per_risk > P["ALL"].quantile(0.95),
        "S2 cost x2 > 0": sS > 0,
        "S3 corr daily & monthly <= 0.10": cd <= 0.10 and cm <= 0.10,
        "S4 combined beats CORE (OLD, RECENT)": all(
            TB.loc[(cb, x), "ret/dd"] > TB.loc[("CORE", x), "ret/dd"] and TB.loc[(cb, x), "pos_months%"] >= TB.loc[("CORE", x), "pos_months%"]
            for x in ("OLD", "RECENT")),
        "S5 combined pos months >= 70% & R w/o top10% > 0 (ALL, RECENT)": all(
            TB.loc[(cb, x), "pos_months%"] >= 70 and TB.loc[(cb, x), "R_wo_top10%days"] > 0 for x in ("ALL", "RECENT")),
    }
    v = list(crit.values())
    verdict = "MEETS OUR BAR" if all(v) else ("USEFUL ENGINE" if all(v[:5]) else "FAIL")
    lines.append("criteria:")
    lines += [f"  [{'P' if x else 'F'}] {k}" for k, x in crit.items()]
    lines.append(f"\n=== VERDICT trial 9: {verdict}   (total {time.time()-t0:.0f}s)")
    reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
    pd.DataFrame([{"trial": 9, "date": str(pd.Timestamp.now()), "generator": "level touches (direction-free)",
                   "geometry": "OCO +-0.5A, SL 1A, TP 1.5R", "features": "direction-free + story", "model": "size clf monthly top20%",
                   "coverage": np.nan, "delta": A_.R_per_risk, "verdict": verdict}]).to_csv(
        reg, mode="a", header=not os.path.exists(reg), index=False)
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/t9_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
