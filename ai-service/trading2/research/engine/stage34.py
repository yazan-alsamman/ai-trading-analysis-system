"""BUILD_PLAN v1.2, stages 3 (meta-model) and 4 (P2 exits E0..E5) on the stage-2 winner S0+A0.
Implementation choices: STAGE34_IMPL.md (written before the run).
    D:/trading_senior/.venv/Scripts/python.exe research/engine/stage34.py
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
from stage2 import (HALFYEARS, HALVES, OLD, P2F, RECENT, ROOT, TOUT, CUT, metrics, minute_scores,  # noqa: E402
                    others, p2_book, session_picks, td, cost_off, trend_dir)
from run_t4 import COST, STRESS  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

OUT = os.path.join(HERE, "out")
CONS = ["same30", "opp30", "fams_same30", "fams_opp30"]
F2 = intra5.CTX + ["side", "with_trigger", "cost_r"] + CONS
EXITS = ["E0", "E1", "E2", "E3", "E4", "E5"]


def month_of(ts):
    return pd.DatetimeIndex(ts).tz_localize(None).to_period("M")


def secs(ts):
    return ((pd.DatetimeIndex(ts) - pd.Timestamp("1970-01-01", tz="UTC")) / pd.Timedelta(seconds=1)).to_numpy()


# ---------------------------------------------------------------- stage 3
def meta_table(R2, ctx):
    real = R2[R2.family.isin(P2F)]
    W = real.pivot_table(index=["i", "side"], columns="family", values="p", aggfunc="first")
    W.columns = [f"p_{c}" for c in W.columns]
    pc = list(W.columns)
    W["pmax"], W["nfam"] = W[pc].max(axis=1), W[pc].notna().sum(axis=1)
    W["fam_best"] = W[pc].idxmax(axis=1).str[2:]
    W = W[W.pmax.notna()].reset_index()
    first = real.drop_duplicates(["i", "side"])[["i", "side", "r_h4", "r_h4_s", "r_e1", "r_e1_s", "exit_h4", "exit_e1",
                                                  "entry_time", "sig_time", "session", "cost_r"] + CONS]
    W = W.merge(first, on=["i", "side"]).merge(ctx, on=["i", "side"])
    return W, pc


def fit_meta(W, pc):
    MF = pc + ["pmax", "nfam", "side"] + CONS + intra5.CTX
    X, y = W[MF].to_numpy(np.float32), W.r_h4.clip(-1.5, 4).to_numpy()
    wm = month_of(W.sig_time)
    ws, we = pd.DatetimeIndex(W.sig_time).tz_localize(None), pd.DatetimeIndex(W.exit_h4).tz_localize(None)
    pred = np.full(len(W), np.nan)
    for M in pd.period_range("2019-01", "2026-06", freq="M"):
        te = np.asarray(wm == M)
        tr = np.asarray((ws >= (M - 12).start_time) & (ws < M.start_time) & (we < M.start_time))
        if te.any() and tr.sum() >= 1000:
            pred[te] = LGBMRegressor(**PARAMS, random_state=0).fit(X[tr], y[tr]).predict(X[te])
    return pred


def meta_scores(W):
    D = W[np.isfinite(W.p_meta)].rename(columns={"p_meta": "score", "fam_best": "family", "r_e1": "r", "r_e1_s": "r_s",
                                                 "exit_e1": "exit_time"})
    D = D.sort_values("score", ascending=False).drop_duplicates("i")
    D = D[["i", "side", "family", "score", "r", "r_s", "entry_time", "exit_time", "sig_time", "session", "cost_r"]].copy()
    D["day"] = td(D.sig_time)
    return D.sort_values("i").reset_index(drop=True)


# ---------------------------------------------------------------- stage 4
def fit_e2(R2):
    real = R2[R2.family.isin(P2F)].reset_index(drop=True)
    X = real[F2].to_numpy(np.float32)
    y = (real.mfe_e1 >= 3).to_numpy().astype(int)
    sm = month_of(real.sig_time)
    ss, se = pd.DatetimeIndex(real.sig_time).tz_localize(None), pd.DatetimeIndex(real.exit_e1).tz_localize(None)
    fam = real.family.to_numpy()
    pred = np.full(len(real), np.nan)
    for M in pd.period_range("2019-01", "2026-06", freq="M"):
        for f in P2F:
            te = (fam == f) & np.asarray(sm == M)
            tr = (fam == f) & np.asarray((ss >= (M - 12).start_time) & (ss < M.start_time) & (se < M.start_time))
            if te.any() and tr.sum() >= 1000 and y[tr].sum() >= 20:
                pred[te] = LGBMClassifier(**PARAMS, random_state=0).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    real["p_e2"] = pred
    # threshold: median of the family's OOS predictions in the previous 12 months
    thr = {}
    for f in P2F:
        g = real[(real.family == f) & np.isfinite(real.p_e2)]
        gm = month_of(g.sig_time)
        for M in sorted(set(gm)):
            prev = g.p_e2.to_numpy()[np.asarray((gm >= M - 12) & (gm < M))]
            if len(prev) >= 200:
                thr[(f, M)] = np.median(prev)
    real["e2_thr"] = [thr.get((f, m), np.nan) for f, m in zip(real.family, month_of(real.sig_time))]
    return real[["i", "side", "family", "p_e2", "e2_thr"]]


def e4_events(picks, P1):
    """per side q: times (seconds) at which a q-side 'opposite consensus' becomes known."""
    ev = {}
    t, sd, fam = secs(picks.sig_time), picks.side.to_numpy(), picks.family.to_numpy()
    for q in (1, -1):
        m = np.flatnonzero(sd == q)
        o = m[np.argsort(t[m])]
        tt, ff = t[o], fam[o]
        hit = []
        for a in range(len(o)):
            lo = np.searchsorted(tt, tt[a] - 1800, side="left")
            if (ff[lo:a] != ff[a]).any():
                hit.append(tt[a] + 60)                 # known at the signal bar close
        p1 = secs(P1.entry_time[P1.side == q])
        ev[q] = np.sort(np.r_[np.array(hit), p1])
    return ev


def simulate_exits(bars, b, cal, picks, P1, e2tab, i_off):
    idx = bars.index
    i = picks.i.to_numpy()
    assert (idx[i] == pd.DatetimeIndex(picks.sig_time)).all(), "bar index mismatch"
    s = picks.side.to_numpy()
    sig_close = pd.DatetimeIndex(idx[i] + pd.Timedelta(minutes=1))
    nxt = next_news_utc(cal, sig_close) - pd.Timedelta(minutes=5)
    fe = day_end_utc(b["day"][i])
    e1 = pd.DatetimeIndex(fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt))
    ev = e4_events(picks, P1)
    ent = secs(picks.entry_time)
    e4 = []
    for k in range(len(picks)):
        arr = ev[-s[k]]
        j = np.searchsorted(arr, ent[k], side="right")
        e4.append(arr[j] if j < len(arr) else np.inf)
    e4 = np.array(e4)
    e1s = secs(e1)
    f4 = pd.to_datetime(np.where(e4 < e1s, e4, e1s), unit="s", utc=True)
    base = {"ts": idx[i], "side": s, "sl_dist": b["A"][i]}
    specs = {"E1": dict(force_exit_ts=e1), "E0": dict(force_exit_ts=e1, partial_r=1.5, partial_frac=0.5),
             "E3": dict(force_exit_ts=e1, tp_r=1.0), "E4": dict(force_exit_ts=f4)}
    out = {}
    for name, sp in specs.items():
        o = pd.DataFrame({**base, **sp})
        t, tS = simulate(bars, o, COST), simulate(bars, o, STRESS)
        out[name] = pd.DataFrame({"r": t.r.to_numpy(), "r_s": tS.r.to_numpy(),
                                  "exit_time": t.exit_time.reset_index(drop=True).to_numpy(),
                                  "filled": (t.filled & tS.filled).to_numpy()})
    out["E5"] = pd.DataFrame({"r": picks.r_h4.to_numpy(), "r_s": picks.r_h4_s.to_numpy(),
                              "exit_time": picks.exit_h4.to_numpy(), "filled": True})
    x = picks[["i", "side", "family"]].merge(e2tab, on=["i", "side", "family"], how="left")
    use_tp = (x.p_e2 < x.e2_thr).to_numpy()            # weaker half -> TP 1R (= E3 outcome)
    e2 = out["E1"].copy()
    for c in ("r", "r_s", "exit_time"):
        e2.loc[use_tp, c] = out["E3"].loc[use_tp, c].to_numpy()
    e2["filled"] = out["E1"].filled & out["E3"].filled
    out["E2"] = e2
    out["_e2_tp_share"] = float(np.nanmean(use_tp))
    out["_e4_closed_share"] = float(np.mean(e4 < e1s))
    return out


# ---------------------------------------------------------------- evaluation
def evaluate(picks, P1, days, tdir, coff, oth):
    paper, live, on = p2_book(picks, "S0", "A0", tdir, coff, days)
    res, books = {}, {}
    for lab, p2 in (("", live), (" (no kill)", paper)):
        p2 = p2.assign(src="P2")[["src", "entry_time", "exit_time", "side", "r", "r_s", "w", "pnl", "pnl_s", "day",
                                  "session", "family"]]
        E = pd.concat([P1.assign(r_s=P1.r, family="P1"), p2], ignore_index=True)
        E = E[(E.day >= OLD[0]) & (E.day < RECENT[1])].sort_values("entry_time").reset_index(drop=True)
        row = {"RECENT": metrics(E, days, RECENT, oth), "OLD": metrics(E, days, OLD, oth)}
        for hn, hp in HALVES.items():
            row[hn] = metrics(E, days, hp, oth)
        row["halfyear_meanR"] = [E[(E.day >= a) & (E.day < b)].r.mean() for a, b in HALFYEARS]
        row["kill_off%_RECENT"] = (~on[(on.index >= RECENT[0]) & (on.index < RECENT[1])]).mean() * 100
        res[lab], books[lab] = row, E
    return res, books


def passes(row):
    hy = np.nan_to_num(np.array(row["halfyear_meanR"], float), nan=-1)
    return row["RECENT"]["mean_R"] > 0 and (hy > 0).sum() >= 4


def rule0(res, names, default, lines):
    shp = {k: res[k]["RECENT"]["Sharpe"] for k in names}
    hs = {k: [res[k][hn]["Sharpe"] for hn in HALVES] for k in names}
    filt = {k: passes(res[k]) for k in names}
    for k in names:
        lines.append(f"  {k}: filter {'P' if filt[k] else 'F'}  Sharpe {shp[k]:.3f}  halves {hs[k][0]:.3f} / {hs[k][1]:.3f}"
                     f"  win% {res[k]['RECENT']['win%']:.1f}  meanR {res[k]['RECENT']['mean_R']:+.3f}")
    if filt[default]:
        pool = [k for k in names if k != default and filt[k] and shp[k] >= shp[default] + 0.3
                and all(hs[k][j] > hs[default][j] for j in range(2))]
        lines.append(f"  default {default} passes the filter; alternatives that beat it: {pool or 'none'}")
    else:
        pool = [k for k in names if filt[k]]
        lines.append(f"  default {default} FAILS the filter; passers: {pool or 'none'}")
    if not pool:
        return default if filt[default] else None
    pool = sorted(pool, key=lambda k: -shp[k])
    if len(pool) > 1 and shp[pool[1]] >= 0.9 * shp[pool[0]]:
        return max(pool[:2], key=lambda k: res[k]["RECENT"]["win%"])
    return pool[0]


COLS = ["trades/day", "P2/day", "win%", "mean_R", "total_R", "total_R_cost2(P2)", "Sharpe", "max_dd", "ret/dd",
        "pos_days%", "pos_weeks%", "pos_months%", "giveback_med", "bigdays_gb>50%", "max_open_risk", "P2_mean_R",
        "P2_win%", "P2_total", "P2_asia%", "P2_london%", "P2_ny%", "corr_SWARM", "corr_TREND"]


def table(res, per):
    return pd.DataFrame({k: v[per] for k, v in res.items()}).T[COLS]


def main():
    h = hashlib.sha256(open(os.path.join(ROOT, "research/BUILD_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/BUILD_PLAN.sha256")).read().split()[0], "plan changed"
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    t0 = time.time()
    lines = [f"=== Stages 3+4 run {pd.Timestamp.now()}  plan {h[:16]} (matches frozen v1.2)"]
    full = load_bars("XAUUSD", allow_lockbox=True)
    full = full[full.index < CUT]
    bars = full[full.index >= pd.Timestamp("2016-06-01", tz="UTC")]          # = stage 1 slice (i indexes this)
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    # P1
    L = pd.read_parquet(TOUT + "t11_book_Y_C.parquet")
    L["exit_time"] = full.index[L.exit_idx.to_numpy()]
    L["day"] = td(L.entry_time); L["src"] = "P1"; L["pnl_s"] = L.pnl; L["session"] = "P1"
    P1 = L[["src", "entry_time", "exit_time", "side", "r", "w", "pnl", "pnl_s", "day", "session"]]
    # P2 rows + context
    R2 = pd.read_parquet(os.path.join(OUT, "s1_p2_rows.parquet"))
    R2 = R2[R2.family.isin(P2F)].reset_index(drop=True)
    U = R2[["i", "side"]].drop_duplicates().reset_index(drop=True)
    a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    ctx = pd.concat([U, context_features(a, U.i.to_numpy(), U.side.to_numpy())[intra5.CTX].reset_index(drop=True)], axis=1)
    R2 = R2.merge(ctx, on=["i", "side"])
    days = pd.DatetimeIndex(sorted(set(td(R2.sig_time))))
    days = days[(days.day_of_week != 5) & (days >= "2018-01-01")]
    tdir, (coff, _), oth = trend_dir(full, days), cost_off(minute_scores(R2), days), others()
    print(f"loaded ({time.time()-t0:.0f}s)", flush=True)

    # ---- stage 3
    base_picks = session_picks(minute_scores(R2), days)
    W, pc = meta_table(R2, ctx)
    W["p_meta"] = fit_meta(W, pc)
    W[["i", "side", "fam_best", "p_meta", "r_h4"]].to_parquet(os.path.join(OUT, "s3_meta.parquet"))
    meta_picks = session_picks(meta_scores(W), days)
    print(f"stage 3 model done ({time.time()-t0:.0f}s)", flush=True)
    r_base, _ = evaluate(base_picks, P1, days, tdir, coff, oth)
    r_meta, _ = evaluate(meta_picks, P1, days, tdir, coff, oth)
    res3 = {"S0+A0 (stage 2)": r_base[""], "META": r_meta[""], "S0+A0 (no kill)": r_base[" (no kill)"],
            "META (no kill)": r_meta[" (no kill)"]}
    lines += ["\n=== STAGE 3: meta-model vs stage-2 winner (E1 exit) ===", "RECENT:", table(res3, "RECENT").round(3).to_string(),
              "OLD (info):", table(res3, "OLD").round(3).to_string()]
    b_, m_ = r_base[""]["RECENT"], r_meta[""]["RECENT"]
    keep_meta = (m_["mean_R"] >= b_["mean_R"] + 0.02) and (m_["Sharpe"] > b_["Sharpe"])
    lines.append(f"rule: META mean R {m_['mean_R']:+.3f} vs {b_['mean_R']:+.3f}+0.02, Sharpe {m_['Sharpe']:.3f} vs "
                 f"{b_['Sharpe']:.3f}  => {'KEEP META' if keep_meta else 'no meta'}")
    picks = meta_picks if keep_meta else base_picks
    if keep_meta:
        picks = picks.merge(W[["i", "side", "r_h4", "r_h4_s", "exit_h4"]], on=["i", "side"])
    else:
        picks = picks.merge(R2.drop_duplicates(["i", "side"])[["i", "side", "r_h4", "r_h4_s", "exit_h4"]], on=["i", "side"])

    # ---- stage 4
    e2tab = fit_e2(R2)
    print(f"E2 model done ({time.time()-t0:.0f}s)", flush=True)
    sims = simulate_exits(bars, b, cal, picks, P1, e2tab, 0)
    chk = np.nanmax(np.abs(sims["E1"].r.to_numpy() - picks.r.to_numpy()))
    lines.append(f"\ncheck: E1 re-simulation vs stage-1 r_e1, max abs diff {chk:.2e}")
    lines.append(f"E2: share of picks given TP 1R {sims['_e2_tp_share']:.1%};  E4: share closed early by opposite consensus "
                 f"{sims['_e4_closed_share']:.1%}")
    res4, books = {}, {}
    for ex in EXITS:
        sx = sims[ex]
        X = picks.copy()
        X["r"], X["r_s"], X["exit_time"] = sx.r.to_numpy(), sx.r_s.to_numpy(), pd.DatetimeIndex(sx.exit_time)
        X = X[sx.filled.to_numpy().astype(bool)].reset_index(drop=True)
        r, bk = evaluate(X, P1, days, tdir, coff, oth)
        res4[ex], res4[ex + " (no kill)"] = r[""], r[" (no kill)"]
        books[ex] = bk[""]
        bk[""].to_parquet(os.path.join(OUT, f"s34_trades_{ex}.parquet"))
    lines.append("\n=== STAGE 4: P2 exits ===")
    for per in ("RECENT", "OLD"):
        T = table(res4, per)
        T.loc["MEDIAN of 6"] = T.loc[EXITS].median()
        lines += [f"{per}:", T.round(3).to_string()]
    H = pd.DataFrame({k: {hn: v[hn]["Sharpe"] for hn in HALVES} for k, v in res4.items()}).T
    HY = pd.DataFrame({k: v["halfyear_meanR"] for k, v in res4.items()}, index=[a[:7] for a, _ in HALFYEARS]).T
    lines += ["Sharpe by half:", H.round(3).to_string(), "mean R per trade by half-year:", HY.round(3).to_string()]
    lines.append("\nrule 0 (default E1):")
    win = rule0(res4, EXITS, "E1", lines)
    lines.append(f"  => stage-4 exit: {win}")
    lines.append(f"\n=== FINAL ENGINE (candidate for trial 12): P1 + P2 [{'META' if keep_meta else 'per-family best'} picks, "
                 f"S0+A0, per-session caps, live kill, exit {win}]   ({time.time()-t0:.0f}s)")
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(OUT, "s34_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
