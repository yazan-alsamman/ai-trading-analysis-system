"""Step 2 (descriptive, not a trial): TP-before-SL classifier on 12 families + CONTROL. Rules: STEP2_PLAN.md (frozen).
    D:/trading_senior/.venv/Scripts/python.exe research/pullback/step2_model.py
Bars only up to CUT (2026-06-30). HOLDOUT never read.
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
sys.path.insert(0, os.path.join(HERE, "..", "trials")); sys.path.insert(0, os.path.join(HERE, "..", "cands"))
import step1_raw as S1  # noqa: E402
from run_t4 import COST, CUT, NY, trading_day  # noqa: E402
from screen_candidates import reject_events  # noqa: E402
from screen_new_families import fam_stretch, fam_usdlead  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import CostModel  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

OUTD = os.path.join(HERE, "out")
SEED = 20261210
NEW3 = ["PB_RESUME", "RETEST_HOLD", "STRETCH_CONT"]
OLD9 = ["PULLBACK", "LEVEL", "DAYEXT", "COMPRESS", "IMPULSE", "PREVBAR", "REJECT", "STRETCH", "USDLEAD"]
FAMS = NEW3 + OLD9
CONS = ["same30", "opp30", "fams_same30", "fams_opp30"]
FEATS = intra5.CTX + ["side", "stop_a", "cost_r"] + CONS
SEEDS = [1, 2, 3, 4, 5]
YEARS = list(range(2018, 2027))
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}
ZERO = CostModel(commission_per_lot_side=0.0, spread_mult=0.0, spread_add=0.0, min_spread=0.0, slip_market=0.0, slip_stop=0.0)


def sim(bars, cal, b, D):
    """Like step1 run(): stop floor/cap, news block, horizon; adds exit_time and gross R (zero-cost simulation)."""
    A = b["A"]; idx = bars.index
    D = D.copy()
    D = D[np.isfinite(A[D.i.to_numpy()])]
    a = A[D.i.to_numpy()]
    D["dist"] = np.maximum(D.dist.to_numpy(), S1.SL_MIN * a)
    D = D[D.dist.to_numpy() <= S1.SL_MAX * A[D.i.to_numpy()]].reset_index(drop=True)
    i = D.i.to_numpy()
    sig_close = idx[i] + pd.Timedelta(minutes=1)
    nxt = next_news_utc(cal, pd.DatetimeIndex(sig_close)) - pd.Timedelta(minutes=5)
    blocked = np.asarray(nxt.notna() & (nxt <= pd.DatetimeIndex(sig_close)))
    fe = pd.Series(pd.DatetimeIndex(day_end_utc(b["day"][i])).tz_convert("UTC"))
    h4 = pd.Series(pd.DatetimeIndex(sig_close + pd.Timedelta(hours=4)))
    force = fe.where(fe < h4, h4)
    nn = pd.Series(pd.DatetimeIndex(nxt))
    force = force.where(~(nn.notna() & (nn < force)), nn)
    o = pd.DataFrame({"ts": idx[i], "side": D.side.to_numpy(), "sl_dist": D.dist.to_numpy(), "tp_r": S1.TP_R,
                      "force_exit_ts": force.to_numpy()})
    t = simulate(bars, o, COST); t0 = simulate(bars, o, ZERO)
    D["hit"] = (t.reason == "tp").to_numpy().astype(float)
    D["r"] = t.r.to_numpy(); D["r0"] = t0.r.to_numpy()
    spr = np.asarray(COST.effective_spread(bars["spread"]))[i]
    D["cost_r"] = (spr + 2 * COST.commission_per_unit_side) / D.dist.to_numpy()
    D["sig_time"] = idx[i]; D["exit_time"] = t.exit_time.to_numpy()
    D["day"] = trading_day(pd.Series(idx[i])).to_numpy()
    keep = t.filled.to_numpy() & t0.filled.to_numpy() & ~blocked
    D = D[keep].reset_index(drop=True)
    D["stop_a"] = D.dist / A[D.i.to_numpy()]
    return D


def old9(bars, b, okm):
    N = len(bars)
    F = pd.concat([intraf.families(bars, b), reject_events(bars, b), fam_stretch(bars, b), fam_usdlead(bars, b)],
                  ignore_index=True)[["i", "trig", "family"]]
    F = F[(F.i > 30) & (F.i < N - 2)].drop_duplicates(["i", "family"])
    F = F[okm[F.i.to_numpy()]]
    return pd.DataFrame({"i": F.i.to_numpy(), "side": F.trig.to_numpy().astype(int),
                         "dist": 1.0 * b["A"][F.i.to_numpy()], "family": F.family.to_numpy()})


def consensus(rows, sig):
    """Counts of the 12 families' signals in [i-29, i], same and opposite side (as in trial 10)."""
    i, s = rows.i.to_numpy(), rows.side.to_numpy()
    same = np.zeros(len(rows)); opp = np.zeros(len(rows)); fs = np.zeros(len(rows)); fo = np.zeros(len(rows))
    for f in FAMS:
        for sd in (1, -1):
            arr = np.sort(sig.i.to_numpy()[(sig.family == f).to_numpy() & (sig.side == sd).to_numpy()])
            w = np.searchsorted(arr, i, side="right") - np.searchsorted(arr, i - 29, side="left")
            ms, mo = s == sd, s == -sd
            same[ms] += w[ms]; fs[ms] += (w[ms] > 0); opp[mo] += w[mo]; fo[mo] += (w[mo] > 0)
    return same, opp, fs, fo


def fit_scores(X, y, sig, ext):
    p = np.full(len(y), np.nan)
    for Y in YEARS:
        s0, s1 = pd.Timestamp(f"{Y}-01-01", tz="UTC"), pd.Timestamp(f"{Y+1}-01-01", tz="UTC")
        tr = (sig < s0) & (ext < s0); te = (sig >= s0) & (sig < s1)
        if tr.sum() < 1000 or not te.any():
            continue
        acc = np.zeros(te.sum())
        for sd in SEEDS:
            acc += LGBMClassifier(**dict(PARAMS, random_state=sd)).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        p[te] = acc / len(SEEDS)
    return p


def select(d):
    """Monthly threshold = 90th pct of the family's OOS scores over the previous 12 months."""
    m = pd.DatetimeIndex(d.sig_time).tz_convert(None).to_period("M")
    sel = np.zeros(len(d), bool); sc = d.score.to_numpy()
    for M in sorted(set(m)):
        if M < pd.Period("2019-01", "M"):
            continue
        prev = (m >= M - 12) & (m < M) & np.isfinite(sc)
        if prev.sum() < 50:
            continue
        tau = np.quantile(sc[prev], 0.90)
        cur = (m == M) & np.isfinite(sc)
        sel[cur] = sc[cur] >= tau
    return sel


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "STEP2_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "STEP2_PLAN.sha256")).read().split()[0], "STEP2_PLAN.md changed"
    h1 = hashlib.sha256(open(os.path.join(HERE, "FAMILY_DEFS.md"), "rb").read()).hexdigest()
    assert h1 == open(os.path.join(HERE, "FAMILY_DEFS.sha256")).read().split()[0], "FAMILY_DEFS.md changed"
    os.makedirs(OUTD, exist_ok=True); t0 = time.time()
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < CUT)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    okm = (b["mins"] >= 30) & (b["mins"] <= S1.LAST_MIN) & np.isfinite(b["A"])
    M5 = S1.m5(bars)
    raw = pd.concat([S1.fam_pb(bars, b, M5, okm), S1.fam_retest_hold(bars, b, M5, okm), S1.fam_stretch_cont(bars, b, okm),
                     old9(bars, b, okm)], ignore_index=True)
    print("raw signals", raw.family.value_counts().to_dict(), f"({time.time()-t0:.0f}s)", flush=True)
    F = sim(bars, cal, b, raw)
    rng = np.random.default_rng(SEED)
    pool = np.flatnonzero(okm)
    pm = pd.DatetimeIndex(bars.index[pool]).tz_localize(None).to_period("M")
    pool_by_m = pd.Series(pool).groupby(pm.to_numpy()).apply(np.asarray).to_dict()
    Fm = pd.DatetimeIndex(F.sig_time).tz_localize(None).to_period("M")
    ctrl = []
    for M, g in F.groupby(Fm.to_numpy()):
        k = g.i.nunique(); cand = pool_by_m.get(M)
        if cand is None:
            continue
        ii = rng.choice(cand, size=min(k, len(cand)), replace=False)
        ctrl.append(pd.DataFrame({"i": ii, "side": rng.choice([1, -1], size=len(ii)),
                                  "dist_a": rng.choice(g.stop_a.to_numpy(), size=len(ii), replace=True)}))
    C = pd.concat(ctrl, ignore_index=True)
    C = sim(bars, cal, b, pd.DataFrame({"i": C.i, "side": C.side, "dist": C.dist_a * b["A"][C.i.to_numpy()], "family": "CONTROL"}))
    R1 = S1.ref_month(F.rename(columns={"stop_a": "dist_a"}), pool, bars.index, rng)
    R1 = sim(bars, cal, b, pd.DataFrame({"i": R1.i, "side": R1.side, "dist": R1.dist_a * b["A"][R1.i.to_numpy()],
                                         "family": R1.family}))
    print(f"simulated: fam {len(F):,} control {len(C):,} ref1 {len(R1):,} ({time.time()-t0:.0f}s)", flush=True)

    # features
    a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    ALL = pd.concat([F, C], ignore_index=True)
    ctx = context_features(a, ALL.i.to_numpy(), ALL.side.to_numpy())[intra5.CTX].reset_index(drop=True)
    ALL = pd.concat([ALL, ctx], axis=1)
    ALL["same30"], ALL["opp30"], ALL["fams_same30"], ALL["fams_opp30"] = consensus(ALL, raw)
    print(f"features done ({time.time()-t0:.0f}s)", flush=True)

    # models
    ALL["score"] = np.nan
    sig_all = pd.DatetimeIndex(ALL.sig_time); ext_all = pd.DatetimeIndex(ALL.exit_time)
    for f in FAMS + ["CONTROL"]:
        m = (ALL.family == f).to_numpy()
        X = ALL.loc[m, FEATS].to_numpy(np.float32); y = ALL.loc[m, "hit"].to_numpy().astype(int)
        ALL.loc[m, "score"] = fit_scores(X, y, sig_all[m], ext_all[m])
        print(f"  model {f} rows {m.sum():,} ({time.time()-t0:.0f}s)", flush=True)
    ALL["sel"] = False
    for f in FAMS + ["CONTROL"]:
        m = (ALL.family == f).to_numpy()
        ALL.loc[m, "sel"] = select(ALL[m])
    ALL["M"] = pd.DatetimeIndex(ALL.sig_time).tz_convert(None).to_period("M")
    R1["M"] = pd.DatetimeIndex(R1.sig_time).tz_convert(None).to_period("M")
    base1 = R1.groupby(["family", "M", "side"]).hit.mean().rename("base")
    basec = ALL[ALL.family == "CONTROL"].groupby(["M", "side"]).hit.mean().rename("base")
    fam_rows = ALL[ALL.family != "CONTROL"].join(base1, on=["family", "M", "side"])
    ctl_rows = ALL[ALL.family == "CONTROL"].join(basec, on=["M", "side"])
    ALL2 = pd.concat([fam_rows, ctl_rows]); ALL2["ex"] = ALL2.hit - ALL2.base
    print(f"rows without a base (dropped from stats): {ALL2.base.isna().sum():,} of {len(ALL2):,}", flush=True)
    ALL2 = ALL2[ALL2.base.notna()]
    ALL2.drop(columns=intra5.CTX + ["M"]).to_parquet(os.path.join(OUTD, "step2_rows.parquet"))

    # context series
    bd = trading_day(pd.Series(bars.index, index=bars.index))
    g = bars.groupby(bd.to_numpy()).agg(o=("open", "first"), c=("close", "last")); gold = (g.c / g.o - 1) * 100
    LV = pd.read_parquet(os.path.join(HERE, "..", "common", "out", "levels_canonical_book.parquet"))
    LV = LV[LV.entry_time < CUT]; lvd = LV.groupby(trading_day(LV.entry_time)).pnl.sum()

    S = ALL2[ALL2.sel & (ALL2.day >= pd.Timestamp("2019-01-01")) & (ALL2.day < pd.Timestamp("2026-07-01"))]
    Sc = S[S.family == "CONTROL"]
    rows, gate = [], []
    for f in FAMS + ["CONTROL"]:
        allf = ALL2[ALL2.family == f]; s = S[S.family == f]; r1 = R1[R1.family == f] if f != "CONTROL" else None
        cells = []
        for pn, (a0, a1) in PER.items():
            a0, a1 = pd.Timestamp(a0), pd.Timestamp(a1)
            gd = gold[(gold.index >= a0) & (gold.index < a1)]
            sp = s[(s.day >= a0) & (s.day < a1)]; ap = allf[(allf.day >= a0) & (allf.day < a1)]
            daily = sp.groupby("day").r.sum().reindex(gd.index, fill_value=0.0)
            top = daily[daily > 0].sort_values(ascending=False); kk = int(np.ceil(0.10 * (daily != 0).sum()))
            spk = sp[~sp.day.isin(top.index[:kk])]
            ses = np.where((sp.sig_time.dt.tz_convert(NY).dt.hour >= 18) | (sp.sig_time.dt.tz_convert(NY).dt.hour < 3), "ASIA",
                           np.where(sp.sig_time.dt.tz_convert(NY).dt.hour < 8, "LON", "NY"))
            for sd, nm in ((1, "buy"), (-1, "sell"), (0, "all")):
                q = sp if sd == 0 else sp[sp.side == sd]; qa = ap if sd == 0 else ap[ap.side == sd]
                row = {"family": f, "period": pn, "side": nm, "all/day": len(qa) / len(gd), "sel/day": len(q) / len(gd),
                       "hit raw": qa.hit.mean() * 100, "ex raw": qa.ex.mean() * 100, "hit sel": q.hit.mean() * 100,
                       "base": q.base.mean() * 100, "ex sel": q.ex.mean() * 100, "R net": q.r.mean(), "R gross": q.r0.mean(),
                       "cost R": q.cost_r.mean()}
                if sd == 0:
                    row.update({"buy%": (sp.side == 1).mean() * 100, "ASIA%": (ses == "ASIA").mean() * 100,
                                "corr gold": np.corrcoef(daily, gd)[0, 1],
                                "corr LEVELS": np.corrcoef(daily, lvd.reindex(gd.index, fill_value=0.0))[0, 1],
                                "R no top10%d": spk.r.mean()})
                else:
                    cells.append(bool(q.ex.mean() > 0))
                rows.append(row)
        if f == "CONTROL":
            continue
        days = pd.Index(sorted(set(s.day) | set(Sc.day)))
        fd = s.groupby("day").ex.agg(["sum", "size"]).reindex(days, fill_value=0.0).to_numpy()
        cd = Sc.groupby("day").ex.agg(["sum", "size"]).reindex(days, fill_value=0.0).to_numpy()
        est = fd[:, 0].sum() / fd[:, 1].sum() - cd[:, 0].sum() / cd[:, 1].sum()
        brng = np.random.default_rng(SEED); bs = np.empty(2000)
        for k in range(2000):
            w = np.bincount(brng.integers(0, len(days), len(days)), minlength=len(days))
            bs[k] = (w @ fd[:, 0]) / max(w @ fd[:, 1], 1) - (w @ cd[:, 0]) / max(w @ cd[:, 1], 1)
        lo, hi = np.quantile(bs, [0.025, 0.975])
        rn = s[(s.day >= pd.Timestamp("2024-01-01"))].r.mean()
        rg = s[(s.day < pd.Timestamp("2024-01-01"))].r0.mean()
        ok = all(cells) and lo > 0 and rn > 0 and rg > 0
        gate.append(f"{f:13s} cells ex>0 {cells} | fam-CONTROL edge {est*100:+.2f} pts 95% CI [{lo*100:+.2f}, {hi*100:+.2f}] | "
                    f"net R 24-26 {rn:+.3f} | gross R 19-23 {rg:+.3f} -> {'PASS' if ok else 'FAIL'}")
    # calibration (2019-26/6, by score decile within family)
    cal_rows = []
    for f in FAMS + ["CONTROL"]:
        d = ALL2[(ALL2.family == f) & ALL2.score.notna() & (ALL2.day >= pd.Timestamp("2019-01-01"))]
        if len(d) < 100:
            continue
        q = pd.qcut(d.score.rank(method="first"), 10, labels=False)
        cal_rows.append(pd.Series(d.ex.groupby(q).mean().to_numpy() * 100, index=[f"D{k+1}" for k in range(10)], name=f))
    pd.set_option("display.width", 320); pd.set_option("display.max_columns", 40)
    L = [f"=== step 2 model {pd.Timestamp.now()}  plan {h[:16]} (matches frozen)", f"bars {bars.index[0]} .. {bars.index[-1]}",
         "\n--- table (hit/base/ex in % points; ex = hit minus same-month same-side random base; R per trade)",
         pd.DataFrame(rows).set_index(["family", "period", "side"]).round(3).to_string(),
         "\n--- calibration: excess hit (pts) by score decile, 2019-26/6", pd.DataFrame(cal_rows).round(2).to_string(),
         "\n--- gate (STEP2_PLAN 7)"] + gate
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUTD, "step2_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
