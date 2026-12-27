"""Event placebo for LEVELS. Plan: EVENT_PLAN.md (frozen, sha in EVENT_PLAN.sha256). Descriptive, not a trial.
    D:/trading_senior/.venv/Scripts/python.exe research/placebo/event_placebo.py
Data cut at trial-11 CUT (2026-06-30 21:00 UTC). Judged: 2019-23 and 2024..2026-06, each on its own.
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
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
import run_t11 as T11  # noqa: E402
from run_t4 import COST, CUT, OUT, book, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import LEVEL_COLS  # noqa: E402
from tsr.levels import build_levels, htf_atr  # noqa: E402
from tsr.pipeline import GROUP_CODE, PARAMS, build_trades, trades_from_events  # noqa: E402

SEED = 20261209
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}
RES = os.path.join(HERE, "out")
NY = "America/New_York"
NMIN, NDRAW, NBOOT = 100, 200, 2000


def yearly_models(t, X):
    y = (t.r > 0).astype(int).to_numpy()
    M = {}
    for s, e in T11.periods("Y"):
        tr = ((t.entry_time < s) & (t.exit_time < s)).to_numpy()
        M[(s, e)] = LGBMClassifier(**PARAMS).fit(X[tr], y[tr])
    return M


def apply_models(M, t, X):
    p = np.full(len(t), np.nan)
    for (s, e), m in M.items():
        te = ((t.entry_time >= s) & (t.entry_time < e)).to_numpy()
        if te.any():
            p[te] = m.predict_proba(X[te])[:, 1]
    return p


def weights_from(t, p, t_ref, p_ref):
    """month M: 95/98% quantiles of p_ref over the 12 months before M, applied to p (info arm)."""
    w = np.zeros(len(t)); et, er = t.entry_time, t_ref.entry_time
    for s, e in T11.periods("M"):
        if s < T11.EVAL0:
            continue
        ref = p_ref[((er >= s - pd.DateOffset(months=12)) & (er < s)).to_numpy()]
        ref = ref[np.isfinite(ref)]
        m = ((et >= s) & (et < e)).to_numpy()
        if len(ref) and m.any():
            t5, t2 = np.quantile(ref, 0.95), np.quantile(ref, 0.98)
            w[m] = np.select([p[m] >= t2, p[m] >= t5], [2.0, 1.0], 0.0)
    return w


def h1_events(bars):
    hk = bars.index.floor("h")
    pos = pd.Series(np.arange(len(bars)), index=bars.index)
    g = pos.groupby(hk)
    last, first = g.max().to_numpy(), g.min().to_numpy()
    o, c = bars.open.to_numpy()[first], bars.close.to_numpy()[last]
    side = np.sign(c - o)
    k = side != 0
    return pd.DataFrame({"i": last[k], "kind": np.where(side[k] > 0, "break_up", "break_down"), "level": o[k],
                         "group": "H1", "level_col": "h1"})


def rnd_events(bars, lv, t, rng):
    nyh = bars.index.tz_convert(NY).hour.to_numpy()
    day = lv["day"].to_numpy(); mins = lv["mins"].to_numpy()
    ok = np.flatnonzero((mins >= 30) & (mins < 22 * 60) & (np.arange(len(bars)) >= 1))
    pool = pd.Series(ok).groupby([day[ok], nyh[ok]]).apply(lambda s: s.to_numpy()).to_dict()
    sig = t.entry_idx.to_numpy() - 1
    picks = []
    for d_, h_ in zip(day[sig], nyh[sig]):
        arr = pool.get((d_, h_))
        if arr is not None and len(arr):
            picks.append(arr[rng.integers(len(arr))])
    i = np.unique(np.array(picks))
    ts = bars.index[i]
    j = bars.index.searchsorted(ts - pd.Timedelta(minutes=60), side="right") - 1
    k = j >= 0
    i, j = i[k], j[k]
    c = bars.close.to_numpy()
    side = np.sign(c[i] - c[j]); k = side != 0
    return pd.DataFrame({"i": i[k], "kind": np.where(side[k] > 0, "break_up", "break_down"), "level": c[j][k],
                         "group": "RND", "level_col": "rnd60"})


def daily_series(d, days, col="pnl"):
    return d.groupby(trading_day(d.entry_time))[col].sum().reindex(days, fill_value=0.0)


def sharpe(x):
    return x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "EVENT_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "EVENT_PLAN.sha256")).read().split()[0], "plan changed"
    os.makedirs(RES, exist_ok=True)
    t0 = time.time(); rng = np.random.default_rng(SEED)
    bars = load_bars("XAUUSD", allow_lockbox=True); bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    lv = build_levels(bars, round_step=25.0); atr = np.asarray(htf_atr(bars, "1h", 24), dtype="float64")
    t, X = build_trades(bars, cal, COST, 25.0)
    alldays = pd.Index(sorted(set(trading_day(pd.Series(bars.index)))))
    L = [f"=== event placebo {pd.Timestamp.now()}  plan {h[:16]} (matches frozen)", f"LEVELS candidates {len(t)}"]

    M = yearly_models(t, X); pL = apply_models(M, t, X)
    S = pd.read_parquet(os.path.join(OUT, "t11_scores.parquet"))
    rep = np.allclose(pL[:len(S)], S.p_Y_C.to_numpy(), equal_nan=True)
    L.append(f"REPRO LEVELS yearly models vs trial-11 scores: {'OK' if rep else 'MISMATCH'}"); assert rep
    LB = pd.read_parquet(os.path.join(OUT, "t11_book_Y_C.parquet"))
    lvdays = set(trading_day(LB.entry_time))
    dL = daily_series(LB, alldays)
    Lmean = {pn: LB[(LB.entry_time >= a) & (LB.entry_time < b)].r.mean() for pn, (a, b) in PER.items()}
    L.append("LEVELS reference (t11 book): " + ", ".join(f"{pn} n {((LB.entry_time >= a) & (LB.entry_time < b)).sum()} meanR {Lmean[pn]:.3f}" for pn, (a, b) in PER.items()))
    print("levels ok", f"{time.time()-t0:.0f}s", flush=True)

    # ---- alternative events, arms A and B
    EV = {"H1": h1_events(bars), "RND": rnd_events(bars, lv, t, rng)}
    verdict = {}
    for en, ev in EV.items():
        ta, Xa = trades_from_events(bars, cal, COST, ev, lv=lv, group_code=GROUP_CODE)
        assert list(Xa.columns) == list(X.columns)
        L.append(f"\n##### events {en}: raw {len(ev)}, trades {len(ta)} ({len(ta)/len(alldays):.1f}/day)")
        pA = apply_models(M, ta, Xa)
        pB = T11.score(ta, Xa, "Y", "C")
        arms = {"A own-thr": (pA, T11.weights(ta, pA)), "A LEVELS-thr (info)": (pA, weights_from(ta, pA, t, pL)),
                "B retrained": (pB, T11.weights(ta, pB))}
        for an, (p, w) in arms.items():
            d = book(ta, p, w, bars)
            d["lvday"] = trading_day(d.entry_time).isin(lvdays).to_numpy()
            dA = daily_series(d, alldays)
            rows = []
            for pn, (a, b) in PER.items():
                z = d[(d.entry_time >= a) & (d.entry_time < b)]
                dm = (alldays >= pd.Timestamp(a)) & (alldays < pd.Timestamp(b))
                for dt, zz in (("all days", z), ("LEVELS days", z[z.lvday]), ("no-LEVELS days", z[~z.lvday])):
                    rows.append({"period": pn, "days": dt, "n": len(zz), "meanR": zz.r.mean(), "win%": (zz.r > 0).mean() * 100,
                                 "sumRw": zz.pnl.sum()})
                rows[-3].update({"sharpe": sharpe(dA[dm]), "corr_LEVELS": np.corrcoef(dA[dm], dL[dm])[0, 1],
                                 "sharpe_LEVELS": sharpe(dL[dm]), "sharpe_LEVELS+arm": sharpe(dL[dm] + dA[dm])})
                if "info" not in an:
                    zz = z[~z.lvday]
                    if len(zz) < NMIN:
                        st = "inconclusive"
                    else:
                        st = "pass" if (zz.r.mean() >= 0.10 and zz.r.mean() >= Lmean[pn] - 0.05) else "fail"
                    verdict.setdefault((en, an), {})[pn] = st
            R = pd.DataFrame(rows).set_index(["period", "days"])
            L += [f"--- {en} | {an}  (selected pre-cap {np.mean(w[np.isfinite(p) & (ta.entry_time >= '2019').to_numpy()] > 0)*100:.2f}%)", R.round(3).to_string()]
            print(en, an, "done", f"{time.time()-t0:.0f}s", flush=True)

    # ---- arm C: twins
    tk = t.assign(k=t.groupby(["entry_idx", "side"]).cumcount())
    tk = tk[tk.k == 0].set_index(["entry_idx", "side"])
    R0 = LB[(LB.entry_time < "2026-07-01")].reset_index(drop=True)
    fe = pd.DatetimeIndex(tk.loc[list(zip(R0.entry_idx, R0.side)), "force_exit_ts"].to_numpy())
    fe = fe.tz_localize("UTC") if fe.tz is None else fe
    day = lv["day"].to_numpy(); mins = lv["mins"].to_numpy(); idx = bars.index
    c = bars.close.to_numpy(); LVm = lv[LEVEL_COLS].to_numpy()
    dist = np.abs(LVm - c[:, None]); dist[~np.isfinite(dist)] = np.inf
    farok = dist.min(axis=1) > 0.25 * atr
    okbar = (mins >= 30) & (mins < 22 * 60) & farok & np.isfinite(atr)
    cand = []
    for r_, (ei, sd) in enumerate(zip(R0.entry_idx.to_numpy(), R0.side.to_numpy())):
        si = ei - 1; ts = idx[si]
        lo = idx.searchsorted(ts - pd.Timedelta(minutes=90)); hi = idx.searchsorted(ts + pd.Timedelta(minutes=90), side="right")
        j = np.arange(lo, hi)
        dt = np.abs((idx[j] - ts).total_seconds()) / 60
        nxt = np.minimum(j + 1, len(idx) - 1)
        j = j[(dt >= 30) & (day[j] == day[si]) & okbar[j] & (idx[nxt] < fe[r_]) & (j + 1 < len(idx))]
        cand += [(r_, jj, sd) for jj in j]
    C = pd.DataFrame(cand, columns=["rid", "i", "side"])
    U = C.drop_duplicates(["i", "side"]).reset_index(drop=True)
    evc = pd.DataFrame({"i": U.i, "kind": np.where(U.side > 0, "break_up", "break_down"), "level": c[U.i], "group": "TWIN",
                        "level_col": "twin", "tkey": U.i * 2 + (U.side > 0)})
    tc, _ = trades_from_events(bars, cal, COST, evc, lv=lv, group_code=GROUP_CODE)
    rmap = pd.Series(tc.r.to_numpy(), index=tc.tkey.to_numpy())
    rmap = rmap[~rmap.index.duplicated()]
    C["r"] = rmap.reindex((C.i * 2 + (C.side > 0)).to_numpy()).to_numpy()
    C = C[np.isfinite(C.r)]
    tw = np.full(len(R0), np.nan); nel = np.zeros(len(R0), int)
    for r_, g in C.groupby("rid"):
        v = g.r.to_numpy(); nel[r_] = len(v)
        tw[r_] = v[rng.integers(len(v), size=NDRAW)].mean()
    R0["twin"] = tw; R0["n_elig"] = nel; R0["diff"] = R0.r - R0.twin
    R0["day"] = trading_day(R0.entry_time)
    L.append(f"\n##### arm C twins: real trades {len(R0)}, without any eligible twin minute (dropped) {int(np.isnan(tw).sum())}, "
             f"eligible minutes per trade median {int(np.median(nel[nel > 0]))}")
    cver = {}
    for pn, (a, b) in PER.items():
        z = R0[(R0.entry_time >= a) & (R0.entry_time < b) & np.isfinite(R0["diff"])]
        g = z.groupby("day")["diff"].agg(["sum", "size"])
        bi = rng.integers(len(g), size=(NBOOT, len(g)))
        bm = g["sum"].to_numpy()[bi].sum(1) / g["size"].to_numpy()[bi].sum(1)
        lo, hi = np.percentile(bm, [2.5, 97.5]); md = z["diff"].mean()
        st = "adds" if (md >= 0.05 and lo > 0) else ("equivalent" if (lo >= -0.03 and hi <= 0.03) else "inconclusive")
        cver[pn] = st
        L.append(f"{pn}: n {len(z)} days {len(g)} | real meanR {z.r.mean():.3f}  twin meanR {z.twin.mean():.3f}  "
                 f"paired diff {md:+.3f}  95% CI [{lo:+.3f}, {hi:+.3f}] (half-width {(hi-lo)/2:.3f}) -> {st}")
        L.append(f"   by side: " + ", ".join(f"{'long' if s > 0 else 'short'} n {len(q)} diff {q['diff'].mean():+.3f}" for s, q in z.groupby("side")))
        L.append(f"   by group: " + ", ".join(f"{gname} n {len(q)} diff {q['diff'].mean():+.3f}" for gname, q in z.groupby("group")))

    # ---- decisions
    L.append("\n##### decision (EVENT_PLAN section 6)")
    ctx = False
    for k_, v in verdict.items():
        L.append(f"  context {k_[0]} {k_[1]}: {v}")
        if all(x == "pass" for x in v.values()):
            ctx = True
    lvl = "adds" if all(v == "adds" for v in cver.values()) else ("equivalent" if all(v == "equivalent" for v in cver.values()) else "inconclusive")
    L.append(f"  level timing (arm C): {cver} -> {lvl}")
    if lvl == "adds" and not ctx:
        out = "LEVEL ADDS, CONTEXT DOES NOT TRANSFER -> 'more events' door closed"
    elif ctx and lvl == "equivalent":
        out = "CONTEXT TRANSFERS, LEVEL EQUIVALENT -> write a formal trial for extra candidates"
    else:
        out = f"other combination (context transfers: {ctx}, level: {lvl}) -> record as is, no trial"
    L.append(f"=> {out}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(RES, "event_result.txt"), "w", encoding="utf-8").write(txt)
    R0.to_parquet(os.path.join(RES, "twins.parquet"))


if __name__ == "__main__":
    main()
