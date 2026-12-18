"""BUILD_PLAN v1.0, stage 1: per-source models and out-of-sample scores (P2 families, P3 USDLEAD).
P1 = trial 11 arm Y_C (same spec), reused. Implementation choices: STAGE1_IMPL.md (written before the run).
    D:/trading_senior/.venv/Scripts/python.exe research/engine/stage1.py [--smoke]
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
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
sys.path.insert(0, os.path.join(HERE, "..", "cands"))
from run_t4 import COST, CUT, ROOT, STRESS  # noqa: E402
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
TAG = "s1s" if SMOKE else "s1"
OUT = os.path.join(HERE, "out")
P2F = ["PULLBACK", "DAYEXT", "COMPRESS", "IMPULSE", "PREVBAR", "REJECT", "STRETCH"]
CONS_FAMS = P2F + ["LEVEL", "USDLEAD"]          # = trial 10's nine families
CONS = ["same30", "opp30", "fams_same30", "fams_opp30"]
F2 = intra5.CTX + ["side", "with_trigger", "cost_r"] + CONS
F3 = intra5.CTX + ["side", "with_trigger", "cost_r", "eu_z"]
OLD = (pd.Timestamp("2019-01-01"), pd.Timestamp("2024-01-01"))
RECENT = (pd.Timestamp("2024-01-01"), pd.Timestamp("2026-07-01"))
NY = "America/New_York"


def month_of(ts):
    return pd.DatetimeIndex(ts).tz_localize(None).to_period("M")


def session(ts):
    t = pd.DatetimeIndex(ts).tz_convert(NY)
    h = t.hour + t.minute / 60
    return np.where((h >= 18) | (h < 3), "ASIA", np.where(h < 8, "LONDON", np.where(h < 16 + 50 / 60, "NY", "LATE")))


def eu_z(bars):
    eu = load_bars("EURUSD", allow_lockbox=True)
    eu = eu[~eu.index.duplicated()].close.reindex(bars.index).ffill(limit=2)
    e5 = (np.log(eu) - np.log(eu).shift(5)).to_numpy()
    se = pd.Series(e5).rolling(2000, min_periods=500).std().shift(1).to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.abs(e5) / se


# ---------------------------------------------------------------- candidates, pairs, features
def build(bars, cal, b):
    idx = bars.index
    N = len(idx)
    F = pd.concat([intraf.families(bars, b), reject_events(bars, b), fam_stretch(bars, b), fam_usdlead(bars, b)],
                  ignore_index=True)[["i", "trig", "family"]]
    F = F[(F.i > 30) & (F.i < N - 2)].drop_duplicates(["i", "family"]).reset_index(drop=True)
    F = F[F.family.isin(CONS_FAMS)].reset_index(drop=True)
    # CONTROL: per month as many random allowed minutes as unique real P2 minutes
    rng = np.random.default_rng(20261207)
    pool = np.flatnonzero(b["okm"] & np.isfinite(b["A"]))
    pool = pool[(pool > 30) & (pool < N - 2)]
    p2i = np.unique(F.i[F.family.isin(P2F)])
    pm, um = month_of(idx[pool]), month_of(idx[p2i])
    need = pd.Series(1, index=um).groupby(level=0).size()
    ctrl = []
    for m, k in need.items():
        cand = pool[pm == m]
        ctrl.append(rng.choice(cand, size=min(k, len(cand)), replace=False))
    ci = np.sort(np.concatenate(ctrl))
    C = pd.DataFrame({"i": ci, "trig": rng.choice([1, -1], size=len(ci)), "family": "CONTROL"})
    # consensus counts from the nine real families (as trial 10)
    cs = {}
    for f in CONS_FAMS:
        for sd in (1, -1):
            x = np.zeros(N, np.int32)
            x[F.i.to_numpy()[(F.family == f).to_numpy() & (F.trig == sd).to_numpy()]] = 1
            cs[(f, sd)] = np.r_[0, np.cumsum(x)]
    used = F[F.family.isin(P2F + ["USDLEAD"])]
    U = np.unique(np.r_[used.i.to_numpy(), ci])
    P = pd.DataFrame({"i": np.repeat(U, 2), "side": np.tile([1, -1], len(U))})
    i, s = P.i.to_numpy(), P.side.to_numpy()
    sig_close = pd.DatetimeIndex(idx[i] + pd.Timedelta(minutes=1))
    nxt = next_news_utc(cal, sig_close) - pd.Timedelta(minutes=5)
    blocked = np.asarray(nxt.notna() & (nxt <= sig_close))
    fe = day_end_utc(b["day"][i])
    e1 = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    cap = sig_close + pd.Timedelta(hours=4)
    h4 = pd.DatetimeIndex(e1).where(np.asarray(pd.DatetimeIndex(e1) <= cap), cap)
    ok = np.ones(len(P), bool)
    for name, force in (("e1", e1), ("h4", h4)):
        o = pd.DataFrame({"ts": idx[i], "side": s, "sl_dist": b["A"][i], "force_exit_ts": force})
        t, tS = simulate(bars, o, COST), simulate(bars, o, STRESS)
        P[f"r_{name}"], P[f"r_{name}_s"] = t.r.to_numpy(), tS.r.to_numpy()
        P[f"exit_{name}"] = t.exit_time.reset_index(drop=True)
        P[f"mfe_{name}"] = t.mfe_r.to_numpy()
        ok &= (t.filled & tS.filled).to_numpy()
        if name == "e1":
            P["entry_time"] = t.entry_time.reset_index(drop=True)
    P["blocked"] = blocked
    a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    P = pd.concat([P, context_features(a, i, s)[intra5.CTX].reset_index(drop=True)], axis=1)
    spr = COST.effective_spread(bars["spread"])
    P["cost_r"] = (spr[i] + 2 * COST.commission_per_unit_side) / b["A"][i]
    P["eu_z"] = eu_z(bars)[i]
    lo = np.maximum(i - 29, 0)
    same = np.zeros(len(P)); opp = np.zeros(len(P)); fs = np.zeros(len(P)); fo = np.zeros(len(P))
    for f in CONS_FAMS:
        for sd in (1, -1):
            w = cs[(f, sd)][i + 1] - cs[(f, sd)][lo]
            m_same, m_opp = s == sd, s == -sd
            same[m_same] += w[m_same]; fs[m_same] += (w[m_same] > 0)
            opp[m_opp] += w[m_opp]; fo[m_opp] += (w[m_opp] > 0)
    P["same30"], P["opp30"], P["fams_same30"], P["fams_opp30"] = same, opp, fs, fo
    P["sig_time"] = idx[i]
    P["day"] = pd.DatetimeIndex(b["day"][i])
    P["session"] = session(idx[i])
    P = P[ok & ~P.blocked].drop(columns="blocked").reset_index(drop=True)
    FC = pd.concat([used, C], ignore_index=True)
    R = pd.concat([FC.assign(side=1), FC.assign(side=-1)], ignore_index=True)
    R["with_trigger"] = (R.side == R.trig).astype(int)
    R = R.merge(P, on=["i", "side"], how="inner")
    return R, P


# ---------------------------------------------------------------- models
def fit_p2(R, months, seeds):
    pred = np.full(len(R), np.nan)
    sig_m = month_of(R.sig_time)
    ext = pd.DatetimeIndex(R.exit_h4).tz_localize(None)
    sig = pd.DatetimeIndex(R.sig_time).tz_localize(None)
    y = R.r_h4.clip(-1.5, 4.0).to_numpy()
    X = R[F2].to_numpy(np.float32)
    fam = R.family.to_numpy()
    for M in months:
        m0, w0 = M.start_time, (M - 12).start_time
        for f in P2F + ["CONTROL"]:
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


def fit_p3(R, years):
    pred = np.full(len(R), np.nan)
    sig = pd.DatetimeIndex(R.sig_time).tz_localize(None)
    ext = pd.DatetimeIndex(R.exit_h4).tz_localize(None)
    y = (R.r_h4 > 0).to_numpy().astype(int)
    X = R[F3].to_numpy(np.float32)
    for Y in years:
        y0, y1 = pd.Timestamp(f"{Y}-01-01"), pd.Timestamp(f"{Y + 1}-01-01")
        te = (sig >= y0) & (sig < y1)
        tr = (sig < y0) & (ext < y0)
        if te.any() and tr.sum() >= 1000:
            pred[te] = LGBMClassifier(**PARAMS, random_state=0).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    return pred


# ---------------------------------------------------------------- report helpers
def auc(score, y):
    r = pd.Series(score).rank().to_numpy()
    n1 = y.sum(); n0 = len(y) - n1
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0) if n1 and n0 else np.nan


def p2_family_table(R, per):
    d0, d1 = per
    g = R[(R.day >= d0) & (R.day < d1) & np.isfinite(R.p)]
    rows = {}
    for f, x in g.groupby("family"):
        ic = x.groupby(month_of(x.sig_time)).apply(lambda z: z.p.rank().corr(z.r_h4.rank()) if len(z) > 30 else np.nan)
        top = x[x.p >= x.p.quantile(0.9)]
        rows[f] = {"rows": len(x), "R_h4": x.r_h4.mean(), "rankIC_month": ic.mean(), "IC_t": ic.mean() / ic.std() * np.sqrt(ic.count()),
                   "top10%_R_h4": top.r_h4.mean(), "top10%_R_e1": top.r_e1.mean(), "top10%_long%": (top.side > 0).mean() * 100}
    return pd.DataFrame(rows).T


def picks_5day(R, P, days, fams):
    m = R.family.isin(fams).to_numpy() & np.isfinite(R.p.to_numpy())
    D = R.loc[m, ["i", "side", "family", "p"]].rename(columns={"p": "score"})
    D = D.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).drop_duplicates("i")
    S = D.merge(P[["i", "side", "r_h4", "r_e1", "sig_time", "day", "session"]], on=["i", "side"])
    sm = month_of(S.sig_time)
    dm = pd.Series(1, index=pd.DatetimeIndex(days).to_period("M")).groupby(level=0).size()
    keep = np.zeros(len(S), bool)
    sc = S.score.to_numpy()
    for M in sorted(set(sm)):
        prev = (sm >= M - 3) & (sm < M)
        nd = dm.reindex(pd.period_range(M - 3, M - 1, freq="M")).fillna(0).sum()
        k = int(round(5 * nd))
        v = np.sort(sc[prev])[::-1]
        if k < 1 or len(v) < k or prev.sum() == 0:
            continue
        keep |= (sm == M) & (sc >= v[k - 1])
    return S[keep]


def session_table(S, per):
    d0, d1 = per
    x = S[(S.day >= d0) & (S.day < d1)]
    t = x.groupby("session").agg(n=("r_h4", "size"), R_h4=("r_h4", "mean"), R_e1=("r_e1", "mean"),
                                 long_pct=("side", lambda s: (s > 0).mean() * 100))
    t["share%"] = t.n / t.n.sum() * 100
    t.loc["ALL"] = [len(x), x.r_h4.mean(), x.r_e1.mean(), (x.side > 0).mean() * 100, 100.0]
    return t


def p3_table(R3):
    out = {}
    sig_m = month_of(R3.sig_time)
    sc = R3.p.to_numpy()
    for Y in sorted(set(R3.sig_time.dt.year)):
        m = (R3.sig_time.dt.year == Y).to_numpy() & np.isfinite(sc)
        if not m.any():
            continue
        y = (R3.r_h4.to_numpy()[m] > 0).astype(int)
        sel = np.zeros(len(R3), bool)
        for M in sorted(set(sig_m[m])):
            prev = (sig_m >= M - 12) & (sig_m < M) & np.isfinite(sc)
            if prev.sum() < 200:
                continue
            sel |= (sig_m == M) & (sc >= np.quantile(sc[prev], 0.9))
        t = R3[sel]
        out[Y] = {"rows": int(m.sum()), "AUC": auc(sc[m], y), "top_n": len(t), "top_win%": (t.r_h4 > 0).mean() * 100,
                  "top_R_h4": t.r_h4.mean(), "top_R_h4_x2": t.r_h4_s.mean(), "top_long_R": t.r_h4[t.side > 0].mean(),
                  "top_short_R": t.r_h4[t.side < 0].mean(), "all_R_h4": R3.r_h4[m].mean()}
    return pd.DataFrame(out).T


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/BUILD_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/BUILD_PLAN.sha256")).read().split()[0], "plan changed"
    t0 = time.time()
    lines = [f"=== Stage 1 run {pd.Timestamp.now()}  plan {h[:16]} (matches frozen){'  SMOKE' if SMOKE else ''}"]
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
    lines.append("rows per family (2019+): " + R[R.day >= OLD[0]].family.value_counts().to_string().replace("\n", ", "))

    last = pd.Period("2019-09" if SMOKE else "2026-06", "M")
    R2 = R[R.family.isin(P2F + ["CONTROL"])].reset_index(drop=True)
    R2["p"] = fit_p2(R2, pd.period_range("2018-01" if not SMOKE else "2019-01", last, freq="M"),
                     (0,) if SMOKE else (0, 1, 2))
    print(f"P2 models done ({time.time()-t0:.0f}s)", flush=True)
    R3 = R[R.family == "USDLEAD"].reset_index(drop=True)
    R3["p"] = fit_p3(R3, range(2018, 2027) if not SMOKE else range(2017, 2020))
    print(f"P3 models done ({time.time()-t0:.0f}s)", flush=True)

    keep = ["i", "side", "family", "trig", "with_trigger", "p", "r_h4", "r_h4_s", "r_e1", "r_e1_s", "mfe_h4", "mfe_e1",
            "entry_time", "exit_h4", "exit_e1", "sig_time", "day", "session", "cost_r"] + CONS
    R2[keep].to_parquet(f"{OUT}/{TAG}_p2_rows.parquet")
    R3[keep + ["eu_z"]].to_parquet(f"{OUT}/{TAG}_p3_rows.parquet")
    P.drop(columns=intra5.CTX).to_parquet(f"{OUT}/{TAG}_pairs.parquet")

    # ---- report
    pd.set_option("display.width", 220)
    for name, per in (("OLD 2019-23", OLD), ("RECENT 2024-26", RECENT)):
        lines += [f"\n--- P2 per family, {name} ---", p2_family_table(R2, per).round(3).to_string()]
    S = picks_5day(R2, P, days, P2F)
    SC = picks_5day(R2, P, days, ["CONTROL"])
    for name, per in (("OLD 2019-23", OLD), ("RECENT 2024-26", RECENT)):
        lines += [f"\n--- P2 Asia check: top 5/day, best family/side, no caps, {name} ---",
                  session_table(S, per).round(3).to_string(),
                  "CONTROL picks (same rule):", session_table(SC, per).round(3).to_string()]
    yr = S.groupby(S.day.dt.year).agg(n=("r_h4", "size"), R_h4=("r_h4", "mean"), R_e1=("r_e1", "mean"),
                                      asia_pct=("session", lambda s: (s == "ASIA").mean() * 100))
    lines += ["P2 picks by year:", yr.round(3).T.to_string()]
    lines += ["\n--- P3 USDLEAD classifier, per year (top 10% vs previous 12 months) ---", p3_table(R3).round(3).to_string()]
    try:
        bk = pd.read_parquet(os.path.join(ROOT, "research/trials/out/t11_book_Y_C.parquet"))
        bk["won"] = (bk.r > 0).astype(float)
        y1 = bk.groupby(pd.DatetimeIndex(bk.entry_time).year).agg(n=("r", "size"), R=("r", "mean"), win=("won", "mean"),
                                                                  pnl=("pnl", "sum"))
        lines += ["\n--- P1 = trial 11 Y_C book (reference) ---", y1.round(3).T.to_string()]
    except Exception as e:  # noqa: BLE001
        lines.append(f"P1 reference not read: {e}")
    lines.append(f"\n=== stage 1 done ({time.time()-t0:.0f}s)")
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/{TAG}_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
