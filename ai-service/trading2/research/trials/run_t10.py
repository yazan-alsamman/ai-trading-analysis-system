"""Trial 10: many near-zero candidates (9 families, both sides) + per-family monthly LightGBM, fixed top-score rule.
Rules: T10_PREREG.md (frozen). Run with the earlier project's environment:
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t10.py            # full run
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t10.py --smoke    # mechanics check on 2019 only
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "cands"))
from run_t4 import COST, CUT, OUT, ROOT, STRESS  # noqa: E402
from run_t6 import day_series, stats  # noqa: E402
from screen_candidates import reject_events  # noqa: E402
from screen_new_families import fam_stretch, fam_usdlead  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

SMOKE = "--smoke" in sys.argv
FAMS = ["PULLBACK", "LEVEL", "DAYEXT", "COMPRESS", "IMPULSE", "PREVBAR", "REJECT", "STRETCH", "USDLEAD"]
CONS = ["same30", "opp30", "fams_same30", "fams_opp30"]
FEATS = intra5.CTX + ["side", "with_trigger", "cost_r"] + CONS
PICKS, MAXOPEN, SIDECAP, W_RISK, KILL = 5, 3, 4, 0.5, 0.08
MAIN = (pd.Timestamp("2024-01-01"), pd.Timestamp("2026-07-01"))
INFO = (pd.Timestamp("2019-01-01"), pd.Timestamp("2024-01-01"))
if SMOKE:
    MAIN, INFO = (pd.Timestamp("2019-07-01"), pd.Timestamp("2019-10-01")), (pd.Timestamp("2019-04-01"), pd.Timestamp("2019-07-01"))
N_PLACEBO = 5 if SMOKE else 200
if SMOKE:
    KILL = 9.0   # 2019 costs would switch everything off; smoke checks mechanics only
TAG = "t10s" if SMOKE else "t10"


def month_of(ts):
    return pd.DatetimeIndex(ts).tz_localize(None).to_period("M")


# ---------------------------------------------------------------- candidates, pairs, features
def build(bars, cal, b):
    idx = bars.index
    N = len(idx)
    F = pd.concat([intraf.families(bars, b), reject_events(bars, b), fam_stretch(bars, b), fam_usdlead(bars, b)],
                  ignore_index=True)[["i", "trig", "family"]]
    F = F[(F.i > 30) & (F.i < N - 2)].drop_duplicates(["i", "family"]).reset_index(drop=True)
    # CONTROL: per month as many random allowed minutes as unique real minutes
    rng = np.random.default_rng(20261207)
    pool = np.flatnonzero(b["okm"] & np.isfinite(b["A"]))
    pool = pool[(pool > 30) & (pool < N - 2)]
    pm, um = month_of(idx[pool]), month_of(idx[np.unique(F.i)])
    need = pd.Series(1, index=um).groupby(level=0).size()
    ctrl = []
    for m, k in need.items():
        cand = pool[pm == m]
        ctrl.append(rng.choice(cand, size=min(k, len(cand)), replace=False))
    ci = np.sort(np.concatenate(ctrl))
    C = pd.DataFrame({"i": ci, "trig": rng.choice([1, -1], size=len(ci)), "family": "CONTROL"})
    # consensus counts from real families
    cs = {}
    for f in FAMS:
        for sd in (1, -1):
            x = np.zeros(N, np.int32)
            x[F.i.to_numpy()[(F.family == f).to_numpy() & (F.trig == sd).to_numpy()]] = 1
            cs[(f, sd)] = np.r_[0, np.cumsum(x)]
    # unique (minute, side) pairs: simulation + context
    U = np.unique(np.r_[F.i.to_numpy(), ci])
    P = pd.DataFrame({"i": np.repeat(U, 2), "side": np.tile([1, -1], len(U))})
    i, s = P.i.to_numpy(), P.side.to_numpy()
    sig_close = idx[i] + pd.Timedelta(minutes=1)
    nxt = next_news_utc(cal, pd.DatetimeIndex(sig_close)) - pd.Timedelta(minutes=5)
    blocked = np.asarray(nxt.notna() & (nxt <= pd.DatetimeIndex(sig_close)))
    fe = day_end_utc(b["day"][i])
    force = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    o = pd.DataFrame({"ts": idx[i], "side": s, "sl_dist": b["A"][i], "partial_r": 1.5, "partial_frac": 0.5,
                      "force_exit_ts": force})
    t = simulate(bars, o, COST)
    tS = simulate(bars, o, STRESS)
    P["r"], P["r_s"], P["filled"] = t.r.to_numpy(), tS.r.to_numpy(), (t.filled & tS.filled).to_numpy()
    P["entry_time"], P["exit_time"] = t.entry_time.reset_index(drop=True), t.exit_time.reset_index(drop=True)
    P["blocked"] = blocked
    a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    P = pd.concat([P, context_features(a, i, s)[intra5.CTX].reset_index(drop=True)], axis=1)
    spr = COST.effective_spread(bars["spread"])
    P["cost_r"] = (spr[i] + 2 * COST.commission_per_unit_side) / b["A"][i]
    lo = np.maximum(i - 29, 0)
    same = np.zeros(len(P)); opp = np.zeros(len(P)); fs = np.zeros(len(P)); fo = np.zeros(len(P))
    for f in FAMS:
        for sd in (1, -1):
            w = cs[(f, sd)][i + 1] - cs[(f, sd)][lo]
            m_same, m_opp = s == sd, s == -sd
            same[m_same] += w[m_same]; fs[m_same] += (w[m_same] > 0)
            opp[m_opp] += w[m_opp]; fo[m_opp] += (w[m_opp] > 0)
    P["same30"], P["opp30"], P["fams_same30"], P["fams_opp30"] = same, opp, fs, fo
    P["sig_time"] = idx[i]
    P["day"] = pd.DatetimeIndex(b["day"][i])
    P = P[P.filled & ~P.blocked].reset_index(drop=True)
    # family rows
    FC = pd.concat([F, C], ignore_index=True)
    R = pd.concat([FC.assign(side=1), FC.assign(side=-1)], ignore_index=True)
    R["with_trigger"] = (R.side == R.trig).astype(int)
    R = R.merge(P, on=["i", "side"], how="inner")
    return R, P


# ---------------------------------------------------------------- models
def fit_predict(R, fams, months, window, seeds):
    pred = np.full(len(R), np.nan)
    sig_m = month_of(R.sig_time)
    ext = pd.DatetimeIndex(R.exit_time).tz_localize(None)
    sig = pd.DatetimeIndex(R.sig_time).tz_localize(None)
    y = R.r.clip(-1.5, 4.0).to_numpy()
    X = R[FEATS].to_numpy(np.float32)
    fam = R.family.to_numpy()
    for M in months:
        m0 = M.start_time; w0 = (M - window).start_time
        for f in fams:
            te = (fam == f) & (sig_m == M)
            if not te.any():
                continue
            tr = (fam == f) & (sig >= w0) & (sig < m0) & (ext < m0)
            if tr.sum() < 1000:
                continue
            p = np.zeros(te.sum())
            for sd in seeds:
                p += LGBMRegressor(**PARAMS, random_state=sd).fit(X[tr], y[tr]).predict(X[te])
            pred[te] = p / len(seeds)
    return pred


def minute_scores(R, col, fams):
    m = R.family.isin(fams).to_numpy() & np.isfinite(R[col].to_numpy())
    D = R.loc[m, ["i", "side", "family", col]].rename(columns={col: "score"})
    D = D.sort_values("score", ascending=False).drop_duplicates(["i", "side"])     # best family per (minute, side)
    D = D.drop_duplicates("i").sort_values("i").reset_index(drop=True)           # best side per minute
    return D


def thresholds(S, days, picks):
    sm = month_of(S.sig_time)
    dm = pd.Series(1, index=pd.DatetimeIndex(days).to_period("M")).groupby(level=0).size()
    first = sm.min()
    tau = {}
    for M in sorted(set(sm)):
        if M < first + 3:
            continue
        prev = ((sm >= M - 3) & (sm < M))
        nd = dm.reindex(pd.period_range(M - 3, M - 1, freq="M")).fillna(0).sum()
        k = int(round(picks * nd))
        sc = np.sort(S.score.to_numpy()[prev])[::-1]
        if k < 1 or len(sc) < k:
            continue
        tau[M] = sc[k - 1]
    return tau


def kill_days(P, days):
    real = P.drop_duplicates("i")
    g = real.groupby("day").cost_r.apply(np.asarray)
    g = g.reindex(pd.DatetimeIndex(sorted(days)))
    out = {}
    arrs = list(g.to_numpy())
    for k, d in enumerate(g.index):
        prev = [x for x in arrs[max(0, k - 20):k] if isinstance(x, np.ndarray)]
        out[d] = bool(len(prev) >= 5 and np.median(np.concatenate(prev)) > KILL)
    return pd.Series(out)


def run_book(S, tau, killed=None, rng=None):
    sm = month_of(S.sig_time)
    tv = np.array([tau.get(m, np.inf) for m in sm])
    m = S.score.to_numpy() >= tv
    if killed is not None:
        m &= ~killed.reindex(S.day).fillna(False).to_numpy().astype(bool)
    X = S[m].sort_values(["entry_time", "score"], ascending=[True, False])
    return take(X)


def take(X):
    ent, ext = X.entry_time.to_numpy(), X.exit_time.to_numpy()
    dd, sd = X.day.to_numpy(), X.side.to_numpy()
    openx, cnt, keep = [], {}, np.zeros(len(X), bool)
    for k in range(len(X)):
        openx = [e for e in openx if e > ent[k]]
        if len(openx) >= MAXOPEN or cnt.get((dd[k], sd[k]), 0) >= SIDECAP:
            continue
        keep[k] = True; openx.append(ext[k]); cnt[(dd[k], sd[k])] = cnt.get((dd[k], sd[k]), 0) + 1
    T = X[keep].copy()
    T["w"], T["pnl"], T["pnl_s"] = W_RISK, W_RISK * T.r, W_RISK * T.r_s
    return T


def summ(T, days, per):
    d0, d1 = per
    dd = pd.DatetimeIndex(days); dd = dd[(dd >= d0) & (dd < d1)]
    t = T[(T.day >= d0) & (T.day < d1)]
    daily = t.groupby("day").pnl.sum().reindex(dd, fill_value=0.0)
    s = stats(daily, len(t))
    s["R_per_risk"] = t.r.mean() if len(t) else np.nan
    s["R_per_risk_x2cost"] = t.r_s.mean() if len(t) else np.nan
    s["trades/day"] = len(t) / max(len(dd), 1)
    return s, daily


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/trials/T10_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/trials/T10_PREREG.sha256")).read().split()[0], "prereg changed"
    t0 = time.time()
    lines = [f"=== Trial 10 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen){'  SMOKE' if SMOKE else ''}"]
    bars = load_bars("XAUUSD", allow_lockbox=True)
    end = pd.Timestamp("2019-10-05", tz="UTC") if SMOKE else CUT
    bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < end)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    R, P = build(bars, cal, b)
    days = sorted(set(pd.DatetimeIndex(b["day"][b["okm"]])))
    print(f"rows {len(R):,} pairs {len(P):,} ({time.time()-t0:.0f}s)", flush=True)
    lines.append("rows per family (2019+): " + R[R.day >= INFO[0]].family.value_counts().to_string().replace("\n", ", "))

    last = pd.Period("2019-09" if SMOKE else "2026-06", "M")
    months_all = pd.period_range("2018-01" if not SMOKE else "2019-01", last, freq="M")
    months_sens = pd.period_range("2023-07" if not SMOKE else "2019-04", last, freq="M")
    seeds = (0,) if SMOKE else (0, 1, 2)
    R["p12"] = fit_predict(R, FAMS + ["CONTROL"], months_all, 12, seeds)
    print(f"W12 done ({time.time()-t0:.0f}s)", flush=True)
    R["p6"] = fit_predict(R, FAMS, months_sens, 6, (0,))
    R["p18"] = fit_predict(R, FAMS, months_sens, 18, (0,))
    print(f"W6/W18 done ({time.time()-t0:.0f}s)", flush=True)
    R.drop(columns=intra5.CTX).to_parquet(f"{OUT}/{TAG}_rows.parquet")

    pair_cols = ["i", "side", "r", "r_s", "entry_time", "exit_time", "sig_time", "day"]
    PP = P[pair_cols]
    killed = kill_days(P[P.i.isin(R.i[R.family != "CONTROL"])], days)

    def scores(col, fams):
        return minute_scores(R, col, fams).merge(PP, on=["i", "side"], how="inner")

    # MAIN book and CONTROL book
    S = scores("p12", FAMS); tau = thresholds(S, days, PICKS)
    T = run_book(S, tau, killed)
    SC = scores("p12", ["CONTROL"]); tauc = thresholds(SC, days, PICKS)
    TC = run_book(SC, tauc, killed)
    T.to_parquet(f"{OUT}/{TAG}_book_main.parquet"); TC.to_parquet(f"{OUT}/{TAG}_book_control.parquet")
    sm, dmain = summ(T, days, MAIN); sc, _ = summ(TC, days, MAIN)
    si, _ = summ(T, days, INFO)
    Tn = run_book(S, tau, None); sin, _ = summ(Tn, days, INFO); smn, _ = summ(Tn, days, MAIN)
    tab = pd.DataFrame({"MAIN book": sm, "CONTROL book": sc, "MAIN no switch": smn,
                        "INFO 2019-23": si, "INFO 2019-23 no switch": sin}).T
    lines += ["\n--- books ---", tab.round(3).to_string()]
    lines.append(f"kill switch: days off in MAIN {killed[(killed.index >= MAIN[0]) & (killed.index < MAIN[1])].mean():.1%}, "
                 f"in INFO {killed[(killed.index >= INFO[0]) & (killed.index < INFO[1])].mean():.1%}")
    yr = T.groupby(T.day.dt.year).agg(trades=("r", "size"), R=("r", "mean"), total=("pnl", "sum")).round(3)
    lines += ["by year (MAIN book rules):", yr.T.to_string()]
    print(f"books done ({time.time()-t0:.0f}s)", flush=True)

    # placebo: random real minutes, random side, same monthly signal counts, same caps (MAIN period)
    sig_m = month_of(S.sig_time)
    tv = np.array([tau.get(m, np.inf) for m in sig_m])
    sigmask = (S.score.to_numpy() >= tv) & ~killed.reindex(S.day).fillna(False).to_numpy().astype(bool)
    inm = ((S.day >= MAIN[0]) & (S.day < MAIN[1])).to_numpy()
    need = pd.Series(sigmask & inm).groupby(sig_m).sum()
    realmin = P[P.i.isin(R.i[R.family != "CONTROL"])]
    rm_m = month_of(realmin.sig_time)
    rng = np.random.default_rng(20261207)
    plac = []
    for _ in range(N_PLACEBO):
        picks = []
        for M, k in need.items():
            if k == 0:
                continue
            cand = realmin[rm_m == M]
            u = cand.i.unique()
            ii = rng.choice(u, size=min(k, len(u)), replace=False)
            sd = rng.choice([1, -1], size=len(ii))
            picks.append(pd.DataFrame({"i": ii, "side": sd}))
        if not picks:
            plac.append(np.nan); continue
        X = pd.concat(picks).merge(PP, on=["i", "side"], how="inner")
        X["score"] = rng.random(len(X))
        Tp = take(X.sort_values(["entry_time", "score"], ascending=[True, False]))
        plac.append(Tp.r.mean())
    plac = np.array(plac)
    lines.append(f"\nplacebo MAIN R/risk: median {np.median(plac):+.4f} p95 {np.quantile(plac, .95):+.4f}")
    print(f"placebo done ({time.time()-t0:.0f}s)", flush=True)

    # CORE / COMBINED
    L = pd.read_parquet(f"{OUT}/t4_book_main.parquet"); Cb = pd.read_parquet(f"{OUT}/t6_compress_book.parquet")
    dm = pd.DatetimeIndex(days); dm = dm[(dm >= MAIN[0]) & (dm < MAIN[1])]
    lev = day_series(L, dm); core = lev + 0.5 * day_series(Cb, dm)
    eng = dmain.reindex(dm, fill_value=0.0)
    comb = core + eng
    corr_lev = np.corrcoef(lev, eng)[0, 1] if eng.std() > 0 else np.nan
    corr_core = np.corrcoef(core, eng)[0, 1] if eng.std() > 0 else np.nan
    cb = pd.DataFrame({"CORE": stats(core), "COMBINED": stats(comb), "ENGINE": stats(eng)}).T
    lines += [f"\ncorr daily with LEVELS {corr_lev:+.3f}, with CORE {corr_core:+.3f}", "MAIN period books:",
              cb.round(3).to_string()]

    # info: families, calibration
    TT = T[(T.day >= MAIN[0]) & (T.day < MAIN[1])]
    fs = TT.groupby("family").agg(n=("r", "size"), R=("r", "mean")).assign(share=lambda x: x.n / x.n.sum()).round(3)
    lines += ["\nMAIN book by family (info):", fs.to_string()]
    cal_rows = R[(R.day >= MAIN[0]) & (R.day < MAIN[1]) & np.isfinite(R.p12)]
    cal_tab = {}
    for f, g in cal_rows.groupby("family"):
        q = pd.qcut(g.p12, 10, labels=False, duplicates="drop")
        cal_tab[f] = g.groupby(q).r.mean()
    lines += ["calibration, real r by decile of prediction (MAIN, info):", pd.DataFrame(cal_tab).T.round(3).to_string()]

    # info: learned second stage
    real = R[R.family != "CONTROL"]
    W = real.pivot_table(index=["i", "side"], columns="family", values="p12", aggfunc="first")
    W.columns = [f"p_{c}" for c in W.columns]
    W = W.reset_index().merge(P[["i", "side", "r", "exit_time", "sig_time"] + intra5.CTX + CONS], on=["i", "side"])
    pc = [c for c in W.columns if c.startswith("p_")]
    W["pmax"], W["nfam"], W["side_f"] = W[pc].max(axis=1), W[pc].notna().sum(axis=1), W.side
    W = W[W.pmax.notna()].reset_index(drop=True)
    MF = pc + ["pmax", "nfam", "side_f"] + intra5.CTX + CONS
    W["family"] = "META"; W["p_meta"] = np.nan
    Xm, ym = W[MF].to_numpy(np.float32), W.r.clip(-1.5, 4).to_numpy()
    wm, we, ws = month_of(W.sig_time), pd.DatetimeIndex(W.exit_time).tz_localize(None), pd.DatetimeIndex(W.sig_time).tz_localize(None)
    for M in pd.period_range("2019-01" if not SMOKE else "2019-06", last, freq="M"):
        te = (wm == M)
        tr = (ws >= (M - 12).start_time) & (ws < M.start_time) & (we < M.start_time)
        if te.any() and tr.sum() >= 1000:
            W.loc[te, "p_meta"] = LGBMRegressor(**PARAMS, random_state=0).fit(Xm[tr], ym[tr]).predict(Xm[te])
    SM = W[np.isfinite(W.p_meta)][["i", "side", "p_meta"]].rename(columns={"p_meta": "score"})
    SM = SM.sort_values("score", ascending=False).drop_duplicates("i").merge(PP, on=["i", "side"])
    SM["family"] = "META"
    TM = run_book(SM, thresholds(SM, days, PICKS), killed)
    s1, _ = summ(TM, days, MAIN); s2, _ = summ(TM, days, INFO)
    lines += ["\nlearned second stage (info):", pd.DataFrame({"MAIN": s1, "INFO": s2}).T.round(3).to_string()]

    # info: sensitivity
    sens = {}
    for col, wlab in (("p6", 6), ("p12", 12), ("p18", 18)):
        Sx = scores(col, FAMS)
        for k in (3, 5, 8):
            Tx = run_book(Sx, thresholds(Sx, days, k), killed)
            s, _ = summ(Tx, days, MAIN)
            sens[(wlab, k)] = {c: s[c] for c in ("trades", "R_per_risk", "t_day", "total_R", "pos_months%")}
    lines += ["\nsensitivity (MAIN, info): window months x picks/day", pd.DataFrame(sens).T.round(3).to_string()]

    # gates
    bar = stats(comb)
    crit = {
        "G1 R/risk > 0 and day t >= 2": sm["R_per_risk"] > 0 and sm["t_day"] >= 2,
        "G2 R/risk >= CONTROL + 0.03": sm["R_per_risk"] >= sc["R_per_risk"] + 0.03,
        "G3 R/risk > placebo p95": sm["R_per_risk"] > np.quantile(plac, .95),
        "G4 cost x2 R/risk > 0": sm["R_per_risk_x2cost"] > 0,
        "G5 daily corr with LEVELS <= 0.30": corr_lev <= 0.30,
        "G6 COMBINED pos months >= CORE and ret/dd higher": cb.loc["COMBINED", "pos_months%"] >= cb.loc["CORE", "pos_months%"]
        and cb.loc["COMBINED", "ret/dd"] > cb.loc["CORE", "ret/dd"],
    }
    lines.append("\ncriteria (MAIN 2024-01 .. 2026-06):")
    lines += [f"  [{'P' if v else 'F'}] {k}" for k, v in crit.items()]
    lines.append(f"our bar on COMBINED (info): pos months {bar['pos_months%']:.0f}% (>=70), R w/o top10% days {bar['R_wo_top10%days']:+.1f} (>0)")
    verdict = "PASS" if all(crit.values()) else "FAIL"
    lines.append(f"\n=== VERDICT trial 10: {verdict}{'  (SMOKE, not a verdict)' if SMOKE else ''}   (total {time.time()-t0:.0f}s)")
    if not SMOKE:
        reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
        pd.DataFrame([{"trial": 10, "date": str(pd.Timestamp.now()), "generator": "9 families + CONTROL, both sides",
                       "geometry": "SL 1 H1ATR, half at 1.5R, rest to 16:55 NY", "features": "CTX + cost + consensus",
                       "model": "lgb per family monthly 12m, top 5/day", "coverage": round(sm["trades/day"], 2),
                       "delta": sm["R_per_risk"], "verdict": verdict}]).to_csv(reg, mode="a", header=not os.path.exists(reg),
                                                                                index=False)
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/{TAG}_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
