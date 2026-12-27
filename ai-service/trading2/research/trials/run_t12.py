"""Trial 12: the compound engine (BUILD_PLAN v1.2) on the HOLDOUT 2026-07-01 .. 2026-11-05. Rules: T12_PREREG.md (frozen).
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t12.py --check   # END = old CUT, must reproduce
    D:/trading_senior/.venv/Scripts/python.exe research/trials/run_t12.py           # HOLDOUT (user OK 2026-12-08)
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
ENG = os.path.join(HERE, "..", "engine")
sys.path.insert(0, HERE); sys.path.insert(0, ENG)
import run_t11 as T11  # noqa: E402
from run_t4 import COST, CUT, OUT, ROOT, STRESS, book  # noqa: E402
import stage1 as S1  # noqa: E402
from stage2 import P2F, minute_scores, session_picks, p2_book, metrics, td  # noqa: E402
from stage34 import meta_table, meta_scores  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import PARAMS, build_trades  # noqa: E402

CHECK = "--check" in sys.argv
END = CUT if CHECK else pd.Timestamp("2026-11-05 22:00", tz="UTC")
HOLD = ("2026-07-01", "2026-11-06")
RECENT = ("2024-01-01", "2026-07-01")
TAG = "t12check" if CHECK else "t12"
T11.END = END                                           # periods() / weights() read this module global
CONS = S1.CONS


def p1_book(bars, cal):
    t, X = build_trades(bars, cal, COST, 25.0)
    tS, _ = build_trades(bars, cal, STRESS, 25.0)
    assert len(tS) == len(t) and (tS.entry_idx.to_numpy() == t.entry_idx.to_numpy()).all()
    p = T11.score(t, X, "Y", "C")
    w = T11.weights(t, p)
    d, dS = book(t, p, w, bars), book(tS, p, w, bars)
    # (entry_idx, side) is not unique (two levels can break in the same minute): match by occurrence number
    d["k"] = d.groupby(["entry_idx", "side"]).cumcount(); dS["k"] = dS.groupby(["entry_idx", "side"]).cumcount()
    d = d.merge(dS[["entry_idx", "side", "k", "pnl"]].rename(columns={"pnl": "pnl_s"}), on=["entry_idx", "side", "k"],
                how="left")
    d["pnl_s"] = d.pnl_s.fillna(d.pnl)
    d["exit_time"] = bars.index[d.exit_idx.to_numpy()]
    d["day"] = td(d.entry_time); d["src"] = "P1"; d["session"] = "P1"; d["r_s"] = d.pnl_s / d.w; d["family"] = "P1"
    return d[["src", "entry_time", "exit_time", "side", "r", "r_s", "w", "pnl", "pnl_s", "day", "session", "family", "entry_idx"]]


def fit_meta(W, pc, months):
    MF = pc + ["pmax", "nfam", "side"] + CONS + intra5.CTX
    X, y = W[MF].to_numpy(np.float32), W.r_h4.clip(-1.5, 4).to_numpy()
    wm = W.sig_time.dt.tz_localize(None).dt.to_period("M")
    ws, we = pd.DatetimeIndex(W.sig_time).tz_localize(None), pd.DatetimeIndex(W.exit_h4).tz_localize(None)
    pred = np.full(len(W), np.nan)
    for M in months:
        te = (wm == M).to_numpy()
        tr = np.asarray((ws >= (M - 12).start_time) & (ws < M.start_time) & (we < M.start_time))
        if te.any() and tr.sum() >= 1000:
            pred[te] = LGBMRegressor(**PARAMS, random_state=0).fit(X[tr], y[tr]).predict(X[te])
    return pred


def engine(picks, P1, days):
    paper, live, on = p2_book(picks, "S0", "A0", None, None, days)
    cols = ["src", "entry_time", "exit_time", "side", "r", "r_s", "w", "pnl", "pnl_s", "day", "session", "family"]
    mk = lambda p2: pd.concat([P1[cols], p2.assign(src="P2")[cols]], ignore_index=True).sort_values("entry_time")  # noqa: E731
    return mk(live), mk(paper), live, on


def summary(E, days, per):
    m = metrics(E, days, per, {})
    keep = ["trades", "trades/day", "P2/day", "win%", "mean_R", "total_R", "total_R_cost2(P2)", "Sharpe", "max_dd",
            "pos_days%", "pos_weeks%", "pos_months%", "P2_mean_R", "P2_total", "P2_asia%", "P2_london%", "P2_ny%"]
    return {k: m[k] for k in keep}


def main():
    hs = []
    for f, sha in (("T12_PREREG.md", "T12_PREREG.sha256"), ("../BUILD_PLAN.md", "../BUILD_PLAN.sha256")):
        h = hashlib.sha256(open(os.path.join(HERE, f), "rb").read()).hexdigest()
        assert h == open(os.path.join(HERE, sha)).read().split()[0], f"{f} changed"
        hs.append(h)
    h = hs[0]
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    t0 = time.time()
    L = [f"=== Trial 12 {'CHECK (END = old CUT)' if CHECK else 'HOLDOUT'} run {pd.Timestamp.now()}  prereg {h[:16]}"]
    full = load_bars("XAUUSD", allow_lockbox=True)
    full = full[full.index < END]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < END + pd.Timedelta(days=2)]
    L.append(f"bars {full.index[0]} .. {full.index[-1]}")

    # ---- P1
    P1 = p1_book(full, cal)
    print(f"P1 done {len(P1)} ({time.time()-t0:.0f}s)", flush=True)
    if CHECK:
        old = pd.read_parquet(os.path.join(OUT, "t11_book_Y_C.parquet"))
        L.append(f"CHECK P1: trades {len(P1)} vs t11 {len(old)}; total pnl {P1.pnl.sum():.3f} vs {old.pnl.sum():.3f}")

    # ---- P2 (stage-1 pipeline, real families only; CONTROL does not affect them)
    bars = full[full.index >= pd.Timestamp("2016-06-01", tz="UTC")]
    b = intra5.base(bars)
    R, P = S1.build(bars, cal, b)
    R2 = R[R.family.isin(P2F)].reset_index(drop=True)
    last = END.tz_convert(None).to_period("M")
    R2["p"] = S1.fit_p2(R2, pd.period_range("2018-01", last, freq="M"), (0, 1, 2))
    print(f"P2 models done ({time.time()-t0:.0f}s)", flush=True)
    if CHECK:
        o = pd.read_parquet(os.path.join(ENG, "out", "s1_p2_rows.parquet"))
        x = R2[["i", "side", "family", "p", "r_e1"]].merge(o[["i", "side", "family", "p", "r_e1"]], on=["i", "side", "family"])
        L.append(f"CHECK P2: rows matched {len(x)} of {len(R2)}; max |p diff| {np.nanmax(np.abs(x.p_x - x.p_y)):.2e}; "
                 f"max |r_e1 diff| {np.nanmax(np.abs(x.r_e1_x - x.r_e1_y)):.2e}")
    R2.drop(columns=intra5.CTX).to_parquet(os.path.join(OUT, f"{TAG}_p2_rows.parquet"))
    days = pd.DatetimeIndex(sorted(set(td(R2.sig_time))))
    days = days[(days.day_of_week != 5) & (days >= "2018-01-01")]
    S = minute_scores(R2)
    picks = session_picks(S, days)
    E, Ep, live, on = engine(picks, P1, days)
    E.to_parquet(os.path.join(OUT, f"{TAG}_engine_trades.parquet"))
    per = RECENT if CHECK else HOLD
    res = {"ENGINE": summary(E, days, per), "P1 alone (LEVELS)": summary(P1, days, per),
           "ENGINE (no kill)": summary(Ep, days, per), "P2 alone": summary(E[E.src == "P2"], days, per)}
    onp = on[(on.index >= per[0]) & (on.index < per[1])]
    L.append(f"\nperiod {per}: P2 kill off {(~onp).mean():.1%} of days; kill state at the start: {'ON' if onp.iloc[0] else 'OFF'}")

    if not CHECK:
        # ---- info variants
        ctx = R2[["i", "side"] + intra5.CTX].drop_duplicates(["i", "side"])
        W, pc = meta_table(R2, ctx)
        W["p_meta"] = fit_meta(W, pc, pd.period_range("2019-01", last, freq="M"))
        mp = session_picks(meta_scores(W), days).merge(W[["i", "side", "r_h4", "r_h4_s", "exit_h4"]], on=["i", "side"])
        bp = picks.merge(R2.drop_duplicates(["i", "side"])[["i", "side", "r_h4", "r_h4_s", "exit_h4"]], on=["i", "side"])
        to_e5 = lambda X: X.assign(r=X.r_h4, r_s=X.r_h4_s, exit_time=pd.DatetimeIndex(X.exit_h4))  # noqa: E731
        for name, X in (("INFO-A meta E1", mp), ("INFO-B base E5", to_e5(bp)), ("INFO-C meta E5", to_e5(mp))):
            Ei, _, _, _ = engine(X, P1, days)
            res[name] = summary(Ei, days, per)
        print(f"info variants done ({time.time()-t0:.0f}s)", flush=True)
        c = full.close
        g0, g1 = c[c.index < pd.Timestamp("2026-06-30 22:00", tz="UTC")].iloc[-1], c.iloc[-1]   # day 07-01 opens 22:00 UTC
        L.append(f"gold over the HOLDOUT: {g0:.2f} -> {g1:.2f} ({(g1 / g0 - 1) * 100:+.1f}%)")
        mo = E[(E.day >= HOLD[0]) & (E.day < HOLD[1])]
        L += ["engine by month (pnl R):", mo.groupby([mo.day.dt.to_period("M"), "src"]).pnl.sum().unstack().round(2).to_string()]

    T = pd.DataFrame(res).T
    L += [f"\n--- {'RECENT (check)' if CHECK else 'HOLDOUT 2026-07-01 .. 2026-11-05'} ---", T.round(3).to_string()]
    if CHECK:
        L.append("CHECK engine: stage-2 v1.2 RECENT reference Sharpe 1.953, total 244.798, mean R 0.143")
    else:
        e, p1 = res["ENGINE"], res["P1 alone (LEVELS)"]
        bound = 2 * abs(p1["max_dd"]) if abs(p1["max_dd"]) >= 5 else 10.0
        G = {"H1 engine mean R per trade > 0": e["mean_R"] > 0,
             "H2 engine total R > P1 alone total R": e["total_R"] > p1["total_R"],
             f"H3 engine max DD |{e['max_dd']:.2f}| < {bound:.2f}": abs(e["max_dd"]) < bound}
        L.append("\ngates:"); L += [f"  [{'P' if v else 'F'}] {k}" for k, v in G.items()]
        verdict = "PASS" if all(G.values()) else "FAIL"
        if verdict == "PASS":
            dec = "forward demo engine = P1 + P2"
        elif G["H1 engine mean R per trade > 0"]:
            dec = "forward demo engine = P1 (LEVELS) alone; P2 as paper book"
        else:
            dec = "P1 alone to demo" if p1["mean_R"] > 0 else "no engine to demo before a new discussion"
        L.append(f"\n=== VERDICT trial 12: {verdict}  => {dec}   ({time.time()-t0:.0f}s)")
        reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
        pd.DataFrame([{"trial": 12, "date": str(pd.Timestamp.now()), "generator": "P1 LEVELS + P2 7 families",
                       "geometry": "P1 SL1.5 noTP; P2 SL1 E1", "features": "v1.2 / CTX+cons", "model": "BUILD_PLAN v1.2",
                       "coverage": round(e["trades/day"], 2), "delta": e["mean_R"], "verdict": verdict}]
                     ).to_csv(reg, mode="a", header=not os.path.exists(reg), index=False)
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUT, f"{TAG}_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
