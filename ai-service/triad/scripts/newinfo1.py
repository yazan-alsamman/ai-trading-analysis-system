"""NEWINFO-1 (research_v3/experiments/registered/NEWINFO-1.md): new information sources as features for TRIAD's brains.
usage: python -u scripts/newinfo1.py [smoke]
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor

sys.path.insert(0, "scripts")
import filter1 as F1  # noqa: E402
import r2trend as R2T  # noqa: E402
import triad_smooth as TSM  # noqa: E402
import uni_book as UB  # noqa: E402
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.levels import htf_atr  # noqa: E402
from tsr.pipeline import PARAMS, apply_v12, build_trades  # noqa: E402

P = config.DATA / "processed"
ROOT = config.ROOT
OUT = ROOT / "research_v3/experiments/NEWINFO-1_results.md"
SMOKE = len(sys.argv) > 1 and sys.argv[1] == "smoke"
SEEDS = (0,) if SMOKE else (0, 1, 2)
SRC = {"A": ["a_nr7", "a_vpacc", "a_pd", "a_pw"],
       "B": ["nw_g_last", "nw_g_sum24", "nw_react", "nw_mins"],
       "C": ["gvz", "gvz_chg5", "gvz_z60", "gvz_rv", "cot_net", "cot_chg4", "cot_chg4_al"]}
ALIGNED = {"a_nr7", "a_vpacc", "a_pd", "a_pw", "nw_g_last", "nw_g_sum24", "nw_react", "cot_chg4_al"}
SHIFTS = (61, 157, 293)
WIN = {"DEV 2019-23": ("2019-01-01", "2023-12-31"), "2024": ("2024-01-01", "2024-12-31"),
       "2025-04..12": ("2025-04-01", "2025-12-31"), "2026": ("2026-01-01", "2026-11-05")}
TEST = ("2024", "2025-04..12", "2026")


# ------------------------------------------------------------------ bar-level source arrays (value at bar j = known at close of j)
def bar_sources(D):
    f = P / "newinfo1_bar_sources.parquet"
    if f.exists():
        return pd.read_parquet(f)
    bars = D["bars"]; idx = bars.index; c = bars.close.to_numpy(); n = len(bars)
    out = {}
    S = pd.read_parquet(P / "slow_bias1_signals.parquet")
    assert len(S) == n
    for k, col in (("a_nr7", "S1 NR7"), ("a_vpacc", "S2 VP-ACC"), ("a_pd", "S3 PD"), ("a_pw", "S4 PW")):
        out[k] = S[col].to_numpy().astype(float)

    # B: USD high-impact news surprise
    cal = pd.read_parquet(ROOT / "data/raw/mt5/calendar_20261211_full.parquet")
    u = cal[(cal.currency == "USD") & (cal.importance == 3) & cal.actual.notna() & cal.forecast.notna()].copy()
    u = u[(u.ts >= idx[0]) & (u.ts <= idx[-1])].sort_values("ts").reset_index(drop=True)
    u["s"] = u.actual - u.forecast
    sd = u.groupby("event_id").s.transform(lambda x: x.rolling(24, min_periods=8).std().shift(1))
    u["z"] = (u.s / sd.replace(0, np.nan)).clip(-5, 5)
    A = htf_atr(bars, "1h", 24).to_numpy()
    i0 = np.clip(idx.searchsorted(u.ts) - 1, 0, n - 1)                    # bar closing at release time
    i15 = np.clip(idx.searchsorted(u.ts + pd.Timedelta(minutes=15)) - 1, 0, n - 1)
    u["ret15"] = (c[i15] - c[i0]) / A[i0]
    zr = (u.z * u.ret15).fillna(0.0)
    cs = zr.groupby(u.event_id).transform(lambda x: x.cumsum().shift(1))
    cnt = u.z.notna().astype(int).groupby(u.event_id).transform(lambda x: x.cumsum().shift(1))
    u["g"] = np.where((cnt >= 8) & (cs != 0), u.z * np.sign(cs), np.nan)
    rel = u.groupby("ts").agg(g=("g", lambda x: x.sum() if x.notna().any() else np.nan), react=("ret15", "first"))
    allrel = pd.DatetimeIndex(sorted(cal[(cal.currency == "USD") & (cal.importance == 3)].ts.unique()))
    T = idx  # state at close of bar j is known at idx[j] + 1 min; releases with ts <= idx[j] are out
    rt = rel.index; gv = rel.g.to_numpy(); rv = rel.react.to_numpy()
    k = rt.searchsorted(T, "right") - 1
    okk = (k >= 0) & ((T - rt[np.clip(k, 0, None)]) <= pd.Timedelta(hours=24))
    gk = rel.g.notna().to_numpy()
    rtg = rt[gk]; gg = gv[gk]
    kg = rtg.searchsorted(T, "right") - 1
    okg = (kg >= 0) & ((T - rtg[np.clip(kg, 0, None)]) <= pd.Timedelta(hours=24))
    out["nw_g_last"] = np.where(okg, gg[np.clip(kg, 0, None)], np.nan)
    csg = np.r_[0.0, np.cumsum(gg)]
    k24 = rtg.searchsorted(T - pd.Timedelta(hours=24), "right")
    out["nw_g_sum24"] = csg[kg + 1] - csg[k24]
    react_ok = okk & (rt[np.clip(k, 0, None)] <= T - pd.Timedelta(minutes=14))
    out["nw_react"] = np.where(react_ok, rv[np.clip(k, 0, None)], np.nan)
    ka = allrel.searchsorted(T, "right") - 1
    mins = (T - allrel[np.clip(ka, 0, None)]).total_seconds().to_numpy() / 60
    out["nw_mins"] = np.where(ka >= 0, np.minimum(mins, 1440), 1440)

    # C: GVZ (previous NY date) and COT (published)
    gz = pd.read_csv(ROOT / "research_v3/datasets/raw/fred/2026-12-04/GVZCLS.csv", parse_dates=["observation_date"])
    gz = gz.rename(columns={"observation_date": "date", "GVZCLS": "gvz"})
    gz["gvz"] = pd.to_numeric(gz.gvz, errors="coerce"); gz = gz.dropna().reset_index(drop=True)
    nyd = idx.tz_convert("America/New_York").normalize().tz_localize(None)
    dc = pd.Series(c, index=nyd).groupby(level=0).last()
    rvol = np.log(dc).diff().rolling(20).std() * np.sqrt(252) * 100
    gz["chg5"] = gz.gvz.diff(5)
    gz["z60"] = (gz.gvz - gz.gvz.rolling(60).mean().shift(1)) / gz.gvz.rolling(60).std().shift(1)
    gz["rv"] = gz.gvz / rvol.reindex(gz.date).to_numpy()
    kd = pd.DatetimeIndex(gz.date).searchsorted(nyd, "left") - 1                    # date < NY date
    for col, nm in (("gvz", "gvz"), ("chg5", "gvz_chg5"), ("z60", "gvz_z60"), ("rv", "gvz_rv")):
        v = gz[col].to_numpy(); out[nm] = np.where(kd >= 0, v[np.clip(kd, 0, None)], np.nan)
    cot = pd.read_parquet(ROOT / "research_v3/datasets/point_in_time/cot_gold_disagg.parquet").sort_values("publication_time")
    cot["chg4"] = cot.mm_net_oi.diff(4)
    kc = pd.DatetimeIndex(cot.publication_time).searchsorted(T, "right") - 1
    out["cot_net"] = np.where(kc >= 0, cot.mm_net_oi.to_numpy()[np.clip(kc, 0, None)], np.nan)
    out["cot_chg4"] = np.where(kc >= 0, cot.chg4.to_numpy()[np.clip(kc, 0, None)], np.nan)
    out["cot_chg4_al"] = out["cot_chg4"]
    F = pd.DataFrame(out).astype("float32")
    F.to_parquet(f)
    return F


def row_feats(F, entry_idx, side, cols, shift=0):
    j = np.asarray(entry_idx, np.int64) - 1
    if shift:
        j = (j - shift) % len(F)
    o = {}
    for c in cols:
        v = F[c].to_numpy()[j].astype(float)
        o[c] = v * np.asarray(side, float) if c in ALIGNED else v
    return pd.DataFrame(o)


# ------------------------------------------------------------------ brains
def trend_arm(R, F, cols, tag, shift):
    f = P / f"newinfo1_trend_{tag}.npy"
    if tag == "BASE":
        return np.load(P / "filter1_trend_BASE.npy"), {}
    if f.exists() and not SMOKE:
        return np.load(f), {}
    X = pd.concat([R[intra5.FEAT].reset_index(drop=True), row_feats(F, R.entry_idx, R.side, cols, shift)], axis=1)
    y = np.clip(R.r.to_numpy(), -1.2, 4.0)
    months = pd.period_range("2017-01", "2026-11", freq="M")[:3 if SMOKE else None]
    ps, gain = [], pd.Series(0.0, index=X.columns)
    for seed in SEEDS:
        p = np.full(len(R), np.nan); t0 = time.time()
        for M in months:
            tr = ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = (R.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            m = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], y[tr]); p[te] = m.predict(X[te])
            gain += pd.Series(m.booster_.feature_importance("gain"), index=X.columns)
        ps.append(p); print(f"TREND {tag} seed {seed} {time.time() - t0:.0f}s", flush=True)
    p = np.nanmean(np.vstack(ps), axis=0)
    if not SMOKE:
        np.save(f, p)
    return p, {"TREND": float(gain[cols].sum() / gain.sum())}


def swarm_arm(SD, F, cols, tag, shift):
    if tag == "BASE":
        return pd.read_parquet(P / "filter1_swarm_BASE.parquet"), {}
    f = P / f"newinfo1_swarm_{tag}.parquet"
    if f.exists() and not SMOKE:
        return pd.read_parquet(f), {}
    R0, FAM, SIX, FEATS = SD
    SCORED = pd.period_range("2025-01", "2026-11", freq="M")[:2 if SMOKE else None]
    parts, gain = [], 0.0; gtot = 0.0
    for fam in SIX[:2] if SMOKE else SIX:
        g = FAM[FAM.family == fam].drop_duplicates("i", keep="first")
        X = R0.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        XF = pd.concat([X[FEATS], row_feats(F, X.entry_idx, X.side, cols, shift)], axis=1)
        y = np.clip(X.r.to_numpy(), -1.2, 4.0)
        ps = []
        for seed in SEEDS:
            q = np.full(len(X), np.nan)
            for M in SCORED:
                ms = M.start_time.tz_localize("UTC")
                tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
                if te.sum() == 0 or tr.sum() < 2000:
                    continue
                m = LGBMRegressor(**PARAMS, random_state=seed).fit(XF[tr], y[tr]); q[te] = m.predict(XF[te])
                gi = pd.Series(m.booster_.feature_importance("gain"), index=XF.columns); gain += gi[cols].sum(); gtot += gi.sum()
            ps.append(q)
        parts.append(X[["i", "side", "entry_idx", "entry_time", "m", "d", "r"]].assign(score=np.nanmean(np.vstack(ps), axis=0)))
        print(f"SWARM {tag} {fam}", flush=True)
    A = pd.concat(parts, ignore_index=True).dropna(subset=["score"])
    A = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).sort_values(["i", "side"]).reset_index(drop=True)
    if not SMOKE:
        A.to_parquet(f)
    return A, {"SWARM": float(gain / gtot) if gtot else np.nan}


def levels_trades(D):
    ft, fx = P / "newinfo1_levels_t.parquet", P / "newinfo1_levels_X.parquet"
    if ft.exists():
        return pd.read_parquet(ft), pd.read_parquet(fx)
    t0 = time.time()
    t, X = build_trades(D["bars"], cal_mod.load(), COST, 25.0, k=1.5)
    t.to_parquet(ft); X.to_parquet(fx)
    print(f"LEVELS trades built {len(t)} in {time.time() - t0:.0f}s", flush=True)
    return t, X


def levels_arm(D, LT, F, cols, tag, shift):
    f = P / f"newinfo1_levels_{tag}.parquet"
    if f.exists() and not SMOKE:
        return pd.read_parquet(f), {}
    t, X = LT
    XF = X.reset_index(drop=True) if not cols else pd.concat([X.reset_index(drop=True), row_feats(F, t.entry_idx, t.side, cols, shift)], axis=1)
    year = t.entry_time.dt.year.clip(upper=2026).to_numpy(); y = (t.r > 0).astype(int).to_numpy()
    p = np.full(len(t), np.nan); gain = pd.Series(0.0, index=XF.columns)
    for Y in range(2019, 2027):
        tr, te = year < Y, year == Y
        m = LGBMClassifier(**PARAMS).fit(XF[tr], y[tr]); p[te] = m.predict_proba(XF[te])[:, 1]
        gain += pd.Series(m.booster_.feature_importance("gain"), index=XF.columns)
    ref = p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)]
    d = apply_v12(t, p, ref, D["bars"], COST)
    d = d[(d.entry_time >= "2019-01-01") & (d.entry_time < "2026-11-06")]
    V = pd.DataFrame({"brain": "LEVELS", "e": d.entry_idx.to_numpy(), "x": d.exit_idx.to_numpy(), "side": d.side.to_numpy(),
                      "r": d.r.to_numpy(), "u": d.w.to_numpy() * 1.0, "t": pd.to_datetime(d.entry_time.to_numpy(), utc=True)})
    V.attrs = {}
    if not SMOKE:
        V.to_parquet(f)
    cand = pd.DataFrame({"d": F1.tday(t.entry_time), "y": t.entry_time.dt.year, "p": p, "r": t.r})
    cand.to_parquet(P / f"newinfo1_levels_cand_{tag}.parquet")
    return V, {"LEVELS": float(gain[cols].sum() / gain.sum()) if cols else 0.0}


# ------------------------------------------------------------------ evaluation
def rank_ic(df, score, r, day, year):
    x = pd.DataFrame({"s": score, "r": r, "d": day, "y": year}).dropna()
    ic = x.groupby("d").apply(lambda g: g.s.rank().corr(g.r.rank()) if len(g) > 4 else np.nan, include_groups=False)
    yy = x.groupby("d").y.first()
    return ic.groupby(yy).mean()


def triad(levels_df, trend_B, swarm_pool, D, cal, SD, days):
    x = R2T.tp2_exits(trend_B, D, cal)
    td = pd.DataFrame({"brain": "TREND", "e": trend_B.entry_idx.to_numpy(), "x": x, "side": trend_B.side.to_numpy(),
                       "r": trend_B.r.to_numpy(), "u": 0.5, "t": pd.to_datetime(trend_B.entry_time.to_numpy(), utc=True)})
    R0 = SD[0]
    U = R0[["i", "side", "entry_idx", "entry_time", "m", "d", "r"]].drop_duplicates(["i", "side"]).sort_values(["i", "side"]).reset_index(drop=True)
    p = U[["i", "side"]].merge(swarm_pool[["i", "side", "score"]], on=["i", "side"], how="left").score.to_numpy()
    SB = F1.book(U, p, 7, pd.Period("2025-04", "M"), U.groupby("m").d.nunique())
    xmap = pd.Series(R0.exit_idx.to_numpy(), index=pd.MultiIndex.from_arrays([R0.i, R0.side]))
    xmap = xmap[~xmap.index.duplicated()]
    sw = pd.DataFrame({"brain": "SWARM", "e": SB.entry_idx.to_numpy(), "x": xmap.reindex(list(zip(SB.i, SB.side))).to_numpy(),
                       "side": SB.side.to_numpy(), "r": SB.r.to_numpy(), "u": 0.25, "t": pd.to_datetime(SB.entry_time.to_numpy(), utc=True)})
    T = pd.concat([levels_df, td, sw], ignore_index=True).dropna(subset=["e", "x", "r"])
    T = T[(T.t >= "2019-01-01") & (T.t < "2026-11-06")]
    T["e"] = T.e.astype(int); T["x"] = T.x.astype(int)
    T["pri"] = T.brain.map(TSM.PRI); T["d"] = (T.t.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.date
    T = T.sort_values(["e", "pri"]).reset_index(drop=True)
    keep, _ = TSM.run(T, 30)
    dly = TSM.daily(T, keep, days)
    per = {}
    for b in ("LEVELS", "TREND", "SWARM"):
        g = T[keep & (T.brain == b).to_numpy()]
        per[b] = (g.r * g.u).groupby(g.d).sum().reindex(days, fill_value=0.0)
    return dly, per, SB


def win_metrics(s):
    return {w: UB.metrics(s[(s.index >= pd.Timestamp(lo).date()) & (s.index <= pd.Timestamp(hi).date())]) for w, (lo, hi) in WIN.items()}


def run_arm(name, cols, shift, ctx):
    D, cal, R, SD, LT, F, days = ctx
    tag = name.replace(" ", "")
    p, g1 = trend_arm(R, F, cols, tag, shift)
    sp, g2 = swarm_arm(SD, F, cols, tag, shift)
    lv, g3 = levels_arm(D, LT, F, cols, tag, shift)
    U, B = R2T.picks(R, p)
    B = B[B.entry_time >= "2019-01-01"]
    dly, per, SB = triad(lv, B, sp, D, cal, SD, days)
    ic = {"TREND": rank_ic(None, p, R.r2.to_numpy(), R.d.to_numpy(), R.entry_time.dt.year.to_numpy())}
    ic["SWARM"] = rank_ic(None, sp.score.to_numpy(), sp.r.to_numpy(), sp.d.to_numpy(), sp.entry_time.dt.year.to_numpy())
    lc = pd.read_parquet(P / f"newinfo1_levels_cand_{tag}.parquet")
    ic["LEVELS"] = rank_ic(None, lc.p.to_numpy(), lc.r.to_numpy(), lc.d.to_numpy(), lc.y.to_numpy())
    print(f"arm {name} done", flush=True)
    return {"triad": win_metrics(dly), "per": {b: win_metrics(s) for b, s in per.items()}, "ic": ic, "gain": {**g1, **g2, **g3}}


def main():
    pd.set_option("display.width", 400); pd.set_option("display.max_columns", 40)
    D = load(); cal = cal_mod.load_all()
    F = bar_sources(D)
    print("bar sources ok; non-NaN share:", F.notna().mean().round(3).to_dict(), flush=True)
    R = F1.trend_data(); SD = F1.swarm_data(); LT = levels_trades(D)
    tri = pd.read_parquet(ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    days = pd.Index([pd.Timestamp(x).date() for x in tri.index])
    ctx = (D, cal, R, SD, LT, F, days)
    if SMOKE:
        p, g = trend_arm(R, F, SRC["B"], "smokeB", 0); print("smoke TREND B scored", np.isfinite(p).sum(), g)
        sp, g = swarm_arm(SD, F, SRC["A"], "smokeA", 0); print("smoke SWARM A rows", len(sp), g)
        X = row_feats(F, R.entry_idx, R.side, SRC["B"] + SRC["C"]); print(X.describe().T.round(3).to_string())
        return
    res = {"BASE": run_arm("BASE", [], 0, ctx)}
    for s, cols in SRC.items():
        res[s] = run_arm(s, cols, 0, ctx)

    # LEVELS BASE parity with the stored book
    old = TSM.levels_all(); new = pd.read_parquet(P / "newinfo1_levels_BASE.parquet")
    par = []
    for y in range(2019, 2026):
        o = old[old.t.dt.year == y]; nw = new[new.t.dt.year == y]
        par.append({"year": y, "stored trades": len(o), "rebuilt trades": len(nw), "stored R": (o.r * o.u).sum(), "rebuilt R": (nw.r * nw.u).sum()})
    PAR = pd.DataFrame(par)

    def tsh(a, w):
        return res[a]["triad"][w]["Sharpe"]
    b = res["BASE"]
    verdict, passed = [], []
    for s in SRC:
        c1 = sum(tsh(s, w) > tsh("BASE", w) for w in TEST) >= 2 and np.mean([tsh(s, w) for w in TEST]) > np.mean([tsh("BASE", w) for w in TEST])
        c2 = sum(res[s]["triad"][w]["totR"] for w in TEST) >= 0.9 * sum(b["triad"][w]["totR"] for w in TEST)
        c3 = tsh(s, "DEV 2019-23") >= tsh("BASE", "DEV 2019-23") - 0.10
        c4, pl = None, []
        if c1 and c2 and c3:
            for sh in SHIFTS:
                nm = f"{s}-PL{sh}"
                res[nm] = run_arm(nm, SRC[s], int(sh * len(F) / len(np.unique(D["day"]))), ctx)
                pl.append(np.mean([tsh(nm, w) for w in TEST]))
            c4 = np.mean([tsh(s, w) for w in TEST]) > max(pl)
        ok = bool(c1 and c2 and c3 and c4)
        if ok:
            passed.append(s)
        verdict.append(f"- {s}: test Sharpe " + ", ".join(f"{w} {tsh(s, w):.2f} vs {tsh('BASE', w):.2f}" for w in TEST)
                       + f"; DEV {tsh(s, 'DEV 2019-23'):.2f} vs {tsh('BASE', 'DEV 2019-23'):.2f}; "
                       + f"test R {sum(res[s]['triad'][w]['totR'] for w in TEST):.0f} vs {sum(b['triad'][w]['totR'] for w in TEST):.0f}; "
                       + f"c1 {c1} c2 {c2} c3 {c3} c4 {c4}" + (f" (placebo mean test Sharpe {', '.join(f'{x:.2f}' for x in pl)})" if pl else "")
                       + f" -> **{'PASS' if ok else 'FAIL'}**")
    if len(passed) > 1:
        res["COMBO"] = run_arm("COMBO", sum((SRC[s] for s in passed), []), 0, ctx)

    rows, prow, icr, gr = [], [], [], []
    for a, v in res.items():
        for w, m in v["triad"].items():
            rows.append({"arm": a, "window": w, **m})
        for br, ws in v["per"].items():
            for w, m in ws.items():
                prow.append({"arm": a, "brain": br, "window": w, "totR": m["totR"], "Sharpe": m["Sharpe"]})
        for br, s in v["ic"].items():
            for y, x in s.items():
                if y >= 2019:
                    icr.append({"arm": a, "brain": br, "year": y, "rank IC": x})
        gr.append({"arm": a, **v["gain"]})
    TT, PB, IC, GA = pd.DataFrame(rows), pd.DataFrame(prow), pd.DataFrame(icr), pd.DataFrame(gr)
    ICp = IC.pivot_table(index=["brain", "year"], columns="arm", values="rank IC")
    PBp = PB.pivot_table(index=["brain", "window"], columns="arm", values="Sharpe")
    md = ["# NEWINFO-1 results\n", "Spec: research_v3/experiments/registered/NEWINFO-1.md\n",
          "## TRIAD (cap 30, v1.2 R units)\n", TT.round(2).to_markdown(index=False),
          "\n## Per-brain Sharpe inside the TRIAD book\n", PBp.round(2).to_markdown(),
          "\n## Within-day rank IC by brain and year\n", ICp.round(4).to_markdown(),
          "\n## Gain share of the new features\n", GA.round(3).to_markdown(index=False),
          "\n## LEVELS BASE parity (rebuilt vs stored)\n", PAR.round(1).to_markdown(index=False),
          "\n## Registered decision\n", "\n".join(verdict),
          f"\n\n**Passing sources: {', '.join(passed) if passed else 'none'}**"]
    OUT.write_text("\n".join(md), encoding="utf-8")
    print(TT[["arm", "window", "pos days %", "totR", "Sharpe", "maxDD", "longest DD days"]].round(2).to_string(index=False))
    print(PBp.round(2).to_string()); print(ICp.round(4).to_string()); print(GA.round(3).to_string(index=False))
    print(PAR.round(1).to_string(index=False)); print("\n".join(verdict)); print("passed:", passed)


if __name__ == "__main__":
    main()
