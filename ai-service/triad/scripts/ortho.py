"""ORTHO (docs/ORTHO.md): a model trained on the residual after removing what trend explains, with no trend inputs.
usage: python scripts/ortho.py [--stage rows|model|report|all]. Writes reports/ortho.md."""
import argparse
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from sltp_lab_common import nth_beyond, swings  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import build_levels, day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--stage", default="all"); a_ = ap.parse_args()
P = config.DATA / "processed"; ROWS = P / "ortho_rows.parquet"; PRED = P / "ortho_pred.parquet"
TRENDF = ["trend_h1", "trend_h4", "slope_h4", "mom_15", "mom_60", "mom_240", "day_move", "prev_day_ret"]
ORTHOF = ["hour", "mins", "dow", "vol_regime", "m1_vs_h1_atr", "h1_vs_d1_atr", "day_range_rel", "candle_body", "tickvol_rel",
          "spread_rel", "pos_in_prev_day", "ahead_1", "behind_1", "ahead_2", "behind_2", "rng_15", "rng_60", "min_to_news",
          "sw_behind", "sw_ahead"]
TREND_PARAMS = dict(PARAMS, num_leaves=7, min_child_samples=2000, n_estimators=200)
PER_DAY = 3


def stage_rows():
    D = load(); bars = D["bars"]; idx = D["idx"]
    lv = build_levels(bars, 25.0); a = add_range_arrays(context_arrays(bars, lv), bars); A = a["atr_h1"]
    mins = lv["mins"].to_numpy()
    ok = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A) & (idx.minute.to_numpy() % 15 == 14)
    I = np.flatnonzero(ok); I = I[I < len(idx) - 200]
    print("decision points", len(I), flush=True)
    c = a["close"]; Tns = (idx[I] + pd.Timedelta(minutes=1)).as_unit("ns").asi8; age = pd.Timedelta(days=5).value
    s15 = swings(bars, "15min")
    lo = np.array([nth_beyond(*s15["low"], Tns[k], c[I[k]], -1, 1, age) for k in range(len(I))])
    hi = np.array([nth_beyond(*s15["high"], Tns[k], c[I[k]], 1, 1, age) for k in range(len(I))])
    print("swings done", flush=True)
    cal = cal_mod.load_all()
    nn = next_news_utc(cal, idx[I] + pd.Timedelta(minutes=1))
    mtn = np.clip(((nn - (idx[I] + pd.Timedelta(minutes=1))).total_seconds() / 60).to_numpy(), 0, 1440)
    mtn = np.where(np.isfinite(mtn), mtn, 1440.0)
    fe = day_end_utc(D["day"][I]); nx = nn - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
    out = []
    for side in (1, -1):
        s = np.full(len(I), side)
        F = context_features(a, I, s).reset_index(drop=True)
        F["i"] = I; F["min_to_news"] = mtn
        behind = lo if side > 0 else hi; ahead = hi if side > 0 else lo
        F["sw_behind"] = np.where(np.isfinite(behind), np.abs(c[I] - behind) / A[I], 9.0)
        F["sw_ahead"] = np.where(np.isfinite(ahead), np.abs(ahead - c[I]) / A[I], 9.0)
        sim = simulate(bars, pd.DataFrame({"ts": idx[I], "side": s, "entry_type": "market", "sl_dist": A[I], "tp_r": 1.0,
                                           "time_stop_bars": 120, "force_exit_ts": fe}), COST)
        F["r"] = sim.r.to_numpy(); F["entry_time"] = sim.entry_time.to_numpy(); F["exit_time"] = sim.exit_time.to_numpy()
        out.append(F); print("side", side, flush=True)
    R = pd.concat(out, ignore_index=True)
    R = R[np.isfinite(R.r)].reset_index(drop=True)
    R.to_parquet(ROWS); print("rows", len(R), flush=True)


def stage_model():
    R = pd.read_parquet(ROWS)
    et, xt = pd.DatetimeIndex(R.entry_time), pd.DatetimeIndex(R.exit_time)
    R["year"] = et.year
    out = {k: np.full(len(R), np.nan) for k in ("p_ortho", "p_plain", "p_trend")}
    for Y in range(2019, 2027):
        ys = pd.Timestamp(f"{Y}-01-01", tz="UTC")
        tr = np.asarray((et >= ys - pd.DateOffset(months=36)) & (xt < ys)); te = (R.year == Y).to_numpy()
        y = R.r.to_numpy()[tr].clip(-1.2, 1.2)
        tm = LGBMRegressor(**TREND_PARAMS, random_state=0).fit(R.loc[tr, TRENDF], y)
        resid = y - tm.predict(R.loc[tr, TRENDF])
        out["p_trend"][te] = tm.predict(R.loc[te, TRENDF])
        po, pp = [], []
        for seed in (0, 1, 2):
            po.append(LGBMRegressor(**PARAMS, random_state=seed).fit(R.loc[tr, ORTHOF], resid).predict(R.loc[te, ORTHOF]))
            pp.append(LGBMRegressor(**PARAMS, random_state=seed).fit(R.loc[tr, ORTHOF], y).predict(R.loc[te, ORTHOF]))
        out["p_ortho"][te] = np.mean(po, axis=0); out["p_plain"][te] = np.mean(pp, axis=0)
        print("year", Y, int(tr.sum()), flush=True)
    pd.DataFrame(out).to_parquet(PRED)


def triad_daily():
    lv = pd.read_parquet(P / "sltp_trail_levels_A15N_trades.parquet"); tr = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
    sw = pd.read_parquet(P / "sltp_trail_swarm_F15N_trades.parquet")
    f = lambda t, r: pd.Series(r, index=pd.DatetimeIndex(t).tz_convert("America/New_York").date).groupby(level=0).sum()  # noqa: E731
    D = pd.concat({"LEVELS": f(lv.entry_time, lv.r * lv.w), "TREND": f(tr.entry_time, tr.r_tp2),
                   "SWARM": f(sw.entry_time, sw.r)}, axis=1).fillna(0.0)
    D["TRIAD"] = D.LEVELS + 0.5 * D.TREND + 0.25 * D.SWARM
    return D


def book(R, score):
    """Per minute the higher-scoring side; threshold = 3 picks/trading day on the previous 3 months' OOS scores."""
    X = R.assign(sc=score)[np.isfinite(score)]
    X = X.sort_values("sc", ascending=False).drop_duplicates("i").sort_values("i")
    m = pd.DatetimeIndex(X.entry_time).tz_convert(None).to_period("M"); X["m"] = m
    X["d"] = pd.DatetimeIndex(X.entry_time).tz_convert("America/New_York").date
    sel = np.zeros(len(X), bool)
    for M in sorted(set(m)):
        prev = X.m.isin([M - 3, M - 2, M - 1]).to_numpy()
        if prev.sum() < 1000:
            continue
        nd = X.loc[prev, "d"].nunique(); q = 1 - min(PER_DAY * nd / prev.sum(), 1.0)
        th = np.quantile(X.sc.to_numpy()[prev], q); cur = (X.m == M).to_numpy()
        sel |= cur & (X.sc.to_numpy() >= th)
    return X[sel]


def dstats(B, r=None):
    r = B.r.to_numpy() if r is None else r
    d = pd.Series(r, index=B.d.to_numpy()).groupby(level=0).sum(); eq = d.cumsum()
    return d, dict(n=len(B), per_day=len(B) / max(B.d.nunique(), 1), R=float(np.mean(r)), tot=float(np.sum(r)),
                   sharpe=float(d.mean() / d.std() * np.sqrt(252)), maxDD=float((eq - eq.cummax()).min()),
                   t=float(d.mean() / d.std() * np.sqrt(len(d))))


def stage_report():
    R = pd.read_parquet(ROWS); Pd = pd.read_parquet(PRED); R = pd.concat([R, Pd], axis=1)
    R["year"] = pd.DatetimeIndex(R.entry_time).year
    TD = triad_daily()
    L = ["# ORTHO — results", "", "Pre-registration: docs/ORTHO.md. Template: SL 1 ATR, TP 1R, 120-min time stop. Net R (FxPro Raw).", "",
         f"All rows: {len(R)}; mean r both sides {R.r.mean():+.3f}R (= cost of a random trade).", ""]
    books = {"ORTHO (residual label, no trend inputs)": book(R, R.p_ortho.to_numpy()),
             "PLAIN (raw label, same inputs)": book(R, R.p_plain.to_numpy()),
             "TREND-ONLY (trend inputs)": book(R, R.p_trend.to_numpy())}
    verdict = {}
    for wname, lo, hi in (("DESIGN 2019–24", 2019, 2024), ("TEST 2025–26", 2025, 2026)):
        L += [f"## {wname}", ""]
        rows = []
        for name, B in books.items():
            Bw = B[(B.year >= lo) & (B.year <= hi)]
            d, st = dstats(Bw)
            td = TD.reindex(sorted(set(TD.index) | set(d.index)), fill_value=0.0)
            dd = d.reindex(td.index, fill_value=0.0); w = (td.index >= pd.Timestamp(f"{lo}-01-01").date()) & (td.index <= pd.Timestamp(f"{hi}-12-31").date())
            for col in ("LEVELS", "TREND", "SWARM", "TRIAD"):
                st[f"corr {col}"] = float(np.corrcoef(dd[w], td[col][w])[0, 1]) if td[col][w].std() > 0 else np.nan
            st["by year"] = ", ".join(f"{y} {Bw.r[Bw.year == y].mean():+.3f}" for y in range(lo, hi + 1))
            rows.append(dict(book=name, **st))
            if name.startswith("ORTHO"):
                rng = np.random.default_rng(0)
                key = R.set_index(["i", "side"]).r
                rnd = []
                for _ in range(200):
                    sd = np.where(rng.random(len(Bw)) < 0.5, 1, -1)
                    rnd.append(float(np.nanmean(key.reindex(pd.MultiIndex.from_arrays([Bw.i.to_numpy(), sd])).to_numpy())))
                q95 = float(np.quantile(rnd, 0.95))
                # combined with TRIAD: ORTHO scaled to TRIAD daily vol × 0.5
                tw = td.TRIAD[w]; ow = dd[w]; k = 0.5 * tw.std() / ow.std() if ow.std() > 0 else 0.0
                comb = tw + k * ow
                sh = lambda x: float(x.mean() / x.std() * np.sqrt(252))  # noqa: E731
                eqc, eqt = comb.cumsum(), tw.cumsum()
                verdict[wname] = dict(R=st["R"], q95=q95, t=st["t"], corr=st["corr TRIAD"],
                                      years=all(Bw.r[Bw.year == y].mean() > 0 for y in range(lo, hi + 1)),
                                      sh_triad=sh(tw), sh_comb=sh(comb),
                                      retdd_triad=float(eqt.iloc[-1] / -(eqt - eqt.cummax()).min()),
                                      retdd_comb=float(eqc.iloc[-1] / -(eqc - eqc.cummax()).min()))
        L += [pd.DataFrame(rows).to_markdown(index=False, floatfmt=".3f"), "",
              f"ORTHO RANDOM-SIDE q95 {verdict[wname]['q95']:+.3f}R. TRIAD Sharpe {verdict[wname]['sh_triad']:.2f} → with ORTHO "
              f"{verdict[wname]['sh_comb']:.2f}; ret/DD {verdict[wname]['retdd_triad']:.2f} → {verdict[wname]['retdd_comb']:.2f}.", ""]
    # what ORTHO picks look like (design window) — readable description, models → rules
    B = books["ORTHO (residual label, no trend inputs)"]; Bd = B[(B.year >= 2019) & (B.year <= 2024)]
    allr = R[(R.year >= 2019) & (R.year <= 2024)]
    desc = pd.DataFrame({"picks median": Bd[ORTHOF + ["trend_h4", "mom_60"]].median(), "all rows median": allr[ORTHOF + ["trend_h4", "mom_60"]].median()})
    L += ["## What ORTHO picks (design window medians; trend_h4/mom_60 shown only to check it did not sneak trend back)", "",
          desc.to_markdown(floatfmt=".3f"), ""]
    vd, vt = verdict["DESIGN 2019–24"], verdict["TEST 2025–26"]
    core = vd["R"] > 0 and vd["R"] > vd["q95"] and vt["R"] > vt["q95"] and vt["years"] and abs(vt["corr"]) <= 0.10 and vt["sh_comb"] > vt["sh_triad"]
    v = "PASS" if core and vt["t"] >= 2 else ("PROBATION" if core else "FAIL")
    L += ["## Verdict", "", f"design {vd}", "", f"test {vt}", "", f"**ORTHO {v}**"]
    (config.REPORTS / "ortho.md").write_text("\n".join(L), encoding="utf-8")
    print("done", v, flush=True)


if a_.stage in ("rows", "all"):
    stage_rows()
if a_.stage in ("model", "all"):
    stage_model()
if a_.stage in ("report", "all"):
    stage_report()
