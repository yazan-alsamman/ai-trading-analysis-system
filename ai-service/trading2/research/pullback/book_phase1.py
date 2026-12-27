"""BOOK_PLAN.md phase 1 (development only, bars to CUT): TPE book alone (A) and LEVELS + TPE (B) vs LEVELS alone.
    D:/trading_senior/.venv/Scripts/python.exe research/pullback/book_phase1.py
No new training: signals and scores come from step 2 (out/step2_rows.parquet). HOLDOUT is not read here.
"""
from __future__ import annotations

import hashlib
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "trials")); sys.path.insert(0, os.path.join(HERE, "..", "cands"))
import step1_raw as S1  # noqa: E402
from run_t4 import CUT, STRESS, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

OUTD = os.path.join(HERE, "out")
W, MAXOPEN, SIDECAP = 0.5, 3, 4
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}
HALVES = {"H1 2024-01..2025-03": ("2024-01-01", "2025-04-01"), "H2 2025-04..2026-06": ("2025-04-01", "2026-07-01")}


def pct_rank(R, fam):
    """Rank of each score among the family's scores of the previous 12 months (same window as the threshold)."""
    d = R[R.family == fam]
    m = pd.DatetimeIndex(d.sig_time).tz_convert(None).to_period("M")
    sc = d.score.to_numpy(); out = np.full(len(d), np.nan)
    for M in sorted(set(m)):
        prev = (m >= M - 12) & (m < M) & np.isfinite(sc)
        if prev.sum() < 50:
            continue
        ref = np.sort(sc[prev]); cur = (m == M) & np.isfinite(sc)
        out[cur] = np.searchsorted(ref, sc[cur], side="right") / len(ref)
    return pd.Series(out, index=d.index)


def stress_r(bars, cal, b, d):
    A = b["A"]; idx = bars.index; i = d.i.to_numpy()
    sig_close = idx[i] + pd.Timedelta(minutes=1)
    nxt = pd.Series(pd.DatetimeIndex(next_news_utc(cal, pd.DatetimeIndex(sig_close)) - pd.Timedelta(minutes=5)))
    fe = pd.Series(pd.DatetimeIndex(day_end_utc(b["day"][i])).tz_convert("UTC"))
    h4 = pd.Series(pd.DatetimeIndex(sig_close + pd.Timedelta(hours=4)))
    force = fe.where(fe < h4, h4); force = force.where(~(nxt.notna() & (nxt < force)), nxt)
    o = pd.DataFrame({"ts": idx[i], "side": d.side.to_numpy(), "sl_dist": d.dist.to_numpy(), "tp_r": S1.TP_R,
                      "force_exit_ts": force.to_numpy()})
    return simulate(bars, o, STRESS).r.to_numpy()


def book(X):
    """X sorted by entry_time; one per minute (higher pct), max 3 open, max 4 per side per day. Returns kept rows + drop counts."""
    X = X.sort_values(["sig_time", "pct"], ascending=[True, False])
    dup = X.duplicated("sig_time")
    drops = {"same minute": int(dup.sum())}
    X = X[~dup]
    ent, ext = pd.DatetimeIndex(X.entry_time).asi8, pd.DatetimeIndex(X.exit_time).asi8
    dd, sd = X.day.to_numpy(), X.side.to_numpy()
    openx, cnt, keep = [], {}, np.zeros(len(X), bool); n_open = n_side = 0
    for k in range(len(X)):
        openx = [e for e in openx if e > ent[k]]
        if len(openx) >= MAXOPEN:
            n_open += 1; continue
        if cnt.get((dd[k], sd[k]), 0) >= SIDECAP:
            n_side += 1; continue
        keep[k] = True; openx.append(ext[k]); cnt[(dd[k], sd[k])] = cnt.get((dd[k], sd[k]), 0) + 1
    drops.update({"3 open": n_open, "4 per side/day": n_side})
    T = X[keep].copy(); T["w"] = W; T["pnl"] = W * T.r
    return T, drops


def dstats(daily):
    eq = daily.cumsum()
    mo = daily.groupby(daily.index.to_period("M")).sum()
    top = daily[daily > 0].sort_values(ascending=False); k = int(np.ceil(0.10 * (daily != 0).sum()))
    return {"total R": daily.sum(), "R/yr": daily.sum() / (len(daily) / 252), "max DD": (eq - eq.cummax()).min(),
            "Sharpe": daily.mean() / daily.std() * np.sqrt(252), "pos days %": (daily[daily != 0] > 0).mean() * 100,
            "pos months %": (mo > 0).mean() * 100, "R w/o top10% days": daily.drop(top.index[:k]).sum()}


def tstats(T):
    win, loss = T.r[T.r > 0], T.r[T.r <= 0]
    return {"trades": len(T), "win %": (T.r > 0).mean() * 100, "TP %": T.hit.mean() * 100,
            "PF": win.sum() / -loss.sum() if len(loss) else np.nan, "R/trade net": T.r.mean(), "R/trade gross": T.r0.mean(),
            "R/trade cost x2": T.r_s.mean()}


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "BOOK_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "BOOK_PLAN.sha256")).read().split()[0], "BOOK_PLAN.md changed"
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    R = pd.read_parquet(os.path.join(OUTD, "step2_rows.parquet"))
    R = R[R.family.isin(["LEVEL", "DAYEXT"])].copy()
    R["pct"] = pd.concat([pct_rank(R, "LEVEL"), pct_rank(R, "DAYEXT")])
    S = R[R.sel & (R.day >= pd.Timestamp("2019-01-01")) & (R.day < pd.Timestamp("2026-07-01"))].copy()
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < CUT)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    S["r_s"] = stress_r(bars, cal, b, S)
    S["entry_time"] = S.sig_time + pd.Timedelta(minutes=1)
    days = pd.Index(sorted(set(trading_day(pd.Series(bars.index)))))
    days = days[(days >= pd.Timestamp("2019-01-01")) & (days < pd.Timestamp("2026-07-01"))]
    T, drops = book(S)
    T.to_parquet(os.path.join(OUTD, "book_tpe_dev.parquet"))
    LV = pd.read_parquet(os.path.join(HERE, "..", "common", "out", "levels_canonical_book.parquet"))
    LV = LV[LV.entry_time < CUT]
    dA = T.groupby("day").pnl.sum().reindex(days, fill_value=0.0)
    dL = LV.groupby(trading_day(LV.entry_time)).pnl.sum().reindex(days, fill_value=0.0)
    dB = dA + dL
    L = [f"=== BOOK phase 1 {pd.Timestamp.now()}  plan {h[:16]} (matches frozen)",
         f"signals {len(S)}  kept {len(T)}  dropped {drops}"]
    rows = {}
    for pn, (a, b_) in {**PER, **HALVES}.items():
        a, b_ = pd.Timestamp(a), pd.Timestamp(b_)
        m = (days >= a) & (days < b_)
        Tp = T[(T.day >= a) & (T.day < b_)]
        rows[("A TPE", pn)] = {**tstats(Tp), **dstats(dA[m])}
        rows[("LEVELS", pn)] = {"trades": int(((LV.entry_time.dt.tz_convert(None) >= a) & (LV.entry_time.dt.tz_convert(None) < b_)).sum()), **dstats(dL[m])}
        rows[("B LEVELS+TPE", pn)] = dstats(dB[m])
        rows[("corr A~LEVELS", pn)] = {"total R": np.corrcoef(dA[m], dL[m])[0, 1]}
    L.append(pd.DataFrame(rows).T.round(3).to_string())
    yr = {}
    for y in range(2019, 2027):
        a, b_ = pd.Timestamp(f"{y}-01-01"), min(pd.Timestamp(f"{y+1}-01-01"), pd.Timestamp("2026-07-01"))
        m = (days >= a) & (days < b_); Tp = T[(T.day >= a) & (T.day < b_)]
        yr[y] = {"A trades": len(Tp), "A win%": (Tp.r > 0).mean() * 100, "A R/trade": Tp.r.mean(), "A total(0.5R)": dA[m].sum(),
                 "A maxDD": dstats(dA[m])["max DD"], "LEVELS total": dL[m].sum(), "B total": dB[m].sum(),
                 "B Sharpe": dstats(dB[m])["Sharpe"], "LEVELS Sharpe": dstats(dL[m])["Sharpe"]}
    L += ["\n-- by year", pd.DataFrame(yr).round(3).to_string()]
    T["b"] = pd.cut(T.dist, [0, 3, 5, 8, 12, 20, 100])
    L += ["\n-- A by stop $ (monitoring only)", T.groupby("b", observed=True).agg(n=("r", "size"), cost=("cost_r", "mean"),
                                                                               gross=("r0", "mean"), net=("r", "mean")).round(3).to_string()]
    # gates
    def sl(x, pn):
        a, b_ = (pd.Timestamp(v) for v in ({**PER, **HALVES}[pn])); return x[(x.index >= a) & (x.index < b_)]
    Tn = T[T.day >= pd.Timestamp("2024-01-01")]; To = T[T.day < pd.Timestamp("2024-01-01")]
    g1 = Tn.r.mean() > 0 and To.r0.mean() > 0
    sB, sL = dstats(sl(dB, "2024-26/6"))["Sharpe"], dstats(sl(dL, "2024-26/6"))["Sharpe"]
    g2 = sB >= sL
    g3 = all(sl(dB, k).sum() >= sl(dL, k).sum() for k in HALVES)
    ddB, ddL = dstats(sl(dB, "2024-26/6"))["max DD"], dstats(sl(dL, "2024-26/6"))["max DD"]
    g4 = abs(ddB) <= 1.5 * abs(ddL)
    L += ["\n-- gates (BOOK_PLAN 4)",
          f"G1 A net R/trade 24-26 {Tn.r.mean():+.4f} > 0 and gross 19-23 {To.r0.mean():+.4f} > 0 -> {g1}",
          f"G2 Sharpe 24-26 B {sB:.3f} >= LEVELS {sL:.3f} -> {g2}",
          "G3 halves B >= LEVELS: " + ", ".join(f"{k}: B {sl(dB, k).sum():+.1f} vs L {sl(dL, k).sum():+.1f}" for k in HALVES) + f" -> {g3}",
          f"G4 maxDD 24-26 B {ddB:.1f} within 1.5x LEVELS {ddL:.1f} (limit {1.5*ddL:.1f}) -> {g4}",
          f"PHASE 1: {'PASS -> HOLDOUT may be opened once (BOOK_PLAN 6)' if (g1 and g2 and g3 and g4) else 'FAIL -> HOLDOUT NOT opened, line closed'}"]
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUTD, "book_phase1.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
