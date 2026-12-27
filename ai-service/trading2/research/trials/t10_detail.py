"""Descriptive breakdown of trial 10 (no retraining, no new rules): rebuilds the books from out/t10_rows.parquet with the
frozen run_t10 functions, re-simulates the book trades to get exit reasons, and prints per-family / per-period tables."""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_t10 as T10  # noqa: E402
from run_t4 import COST, CUT, OUT  # noqa: E402
from run_t6 import day_series, stats  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

pd.set_option("display.width", 250)
MAIN, INFO = T10.MAIN, T10.INFO
R = pd.read_parquet(f"{OUT}/t10_rows.parquet")
PP = R.drop_duplicates(["i", "side"])[["i", "side", "r", "r_s", "entry_time", "exit_time", "sig_time", "day"]]
bars = load_bars("XAUUSD", allow_lockbox=True)
bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < CUT)]
b = intra5.base(bars)
days = sorted(set(pd.DatetimeIndex(b["day"][b["okm"]])))
realP = R[R.family != "CONTROL"].drop_duplicates(["i", "side"])
killed = T10.kill_days(realP, days)


def scores(col, fams):
    return T10.minute_scores(R, col, fams).merge(PP, on=["i", "side"], how="inner")


S = scores("p12", T10.FAMS); tau = T10.thresholds(S, days, 5)
T = T10.run_book(S, tau, killed)
Tn = T10.run_book(S, tau, None)
SC = scores("p12", ["CONTROL"]); TC = T10.run_book(SC, T10.thresholds(SC, days, 5), killed)
wt = R[["i", "side", "family", "with_trigger"]]
T = T.merge(wt, on=["i", "side", "family"], how="left"); Tn = Tn.merge(wt, on=["i", "side", "family"], how="left")

# exit reasons via re-simulation of the book trades
cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]


def reasons(X):
    i = X.i.to_numpy(); idx = bars.index
    sig_close = idx[i] + pd.Timedelta(minutes=1)
    nxt = next_news_utc(cal, pd.DatetimeIndex(sig_close)) - pd.Timedelta(minutes=5)
    fe = day_end_utc(b["day"][i])
    news_first = np.asarray(nxt.notna() & (nxt < fe))
    force = fe.where(~news_first, nxt)
    o = pd.DataFrame({"ts": idx[i], "side": X.side.to_numpy(), "sl_dist": b["A"][i], "partial_r": 1.5, "partial_frac": 0.5,
                      "force_exit_ts": force})
    t = simulate(bars, o, COST)
    assert np.allclose(t.r.to_numpy(), X.r.to_numpy(), atol=1e-9)
    part = t.mfe_r.to_numpy() >= 1.5
    rs = t.reason.to_numpy()
    lab = np.where(rs == "sl", np.where(part, "half TP, rest SL", "full SL"),
                   np.where(news_first, np.where(part, "half TP, rest news exit", "news exit"),
                            np.where(part, "half TP, rest 16:55", "16:55 close")))
    return lab, (t.exit_time - t.entry_time).dt.total_seconds().to_numpy() / 60, t.risk.to_numpy()


T["exit"], T["mins_held"], T["risk_usd"] = reasons(T)
lines = []


def per(X, p):
    return X[(X.day >= p[0]) & (X.day < p[1])]


def block(X, name):
    if not len(X):
        return {}
    w, l = X.r[X.r > 0], X.r[X.r <= 0]
    return {"book": name, "trades": len(X), "win%": (X.r > 0).mean() * 100, "R/trade": X.r.mean(),
            "avg win": w.mean(), "avg loss": l.mean(), "total R (0.5R)": X.pnl.sum(), "x2cost R/trade": X.r_s.mean()}


TM, TI, TnI = per(T, MAIN), per(T, INFO), per(Tn, INFO)
dd = pd.DatetimeIndex(days); dmain = dd[(dd >= MAIN[0]) & (dd < MAIN[1])]
daily = TM.groupby("day").pnl.sum().reindex(dmain, fill_value=0.0)
st = stats(daily, len(TM))
lines += ["=== 1. overall MAIN", pd.DataFrame([block(TM, "MAIN"), block(per(TC, MAIN), "CONTROL"), block(TnI, "INFO no switch"),
                                              block(TI, "INFO with switch")]).round(3).to_string(),
          "day stats MAIN:", pd.Series(st).round(3).to_string()]
mo = daily.groupby(daily.index.to_period("M")).sum()
lines += ["monthly R MAIN:", mo.round(2).to_string(), f"best month {mo.max():.1f}, worst {mo.min():.1f}"]
act = daily[daily != 0].sort_values(ascending=False)
lines.append(f"top 10 days R {act.head(10).sum():.1f} of total {daily.sum():.1f}; worst 10 days {act.tail(10).sum():.1f}")
eq = daily.cumsum(); peak = eq.cummax(); dds = eq - peak
lines.append(f"max DD {dds.min():.1f} at {dds.idxmin().date()}; days to recover from it: "
             f"{(eq[dds.idxmin():] >= peak[dds.idxmin()]).idxmax().date() if (eq[dds.idxmin():] >= peak[dds.idxmin()]).any() else 'not yet'}")

lines += ["\n=== 2. by year (book rules incl. switch) and no-switch",
          T.groupby(T.day.dt.year).agg(n=("r", "size"), R=("r", "mean"), win=("r", lambda x: (x > 0).mean()), total=("pnl", "sum")).round(3).T.to_string(),
          Tn.groupby(Tn.day.dt.year).agg(n=("r", "size"), R=("r", "mean"), total=("pnl", "sum")).round(3).T.to_string()]

lines += ["\n=== 3. exits MAIN", TM.groupby("exit").agg(n=("r", "size"), R=("r", "mean")).assign(
    share=lambda x: x.n / x.n.sum()).round(3).to_string(),
          f"median minutes held {np.median(TM.mins_held):.0f}; median stop $ {np.median(TM.risk_usd):.2f}"]
lines += ["\n=== 4. long/short and with/against own trigger, MAIN",
          TM.groupby("side").agg(n=("r", "size"), R=("r", "mean"), total=("pnl", "sum")).round(3).to_string(),
          TM.groupby("with_trigger").agg(n=("r", "size"), R=("r", "mean"), total=("pnl", "sum")).round(3).to_string()]
hr = TM.entry_time.dt.tz_convert("America/New_York").dt.hour
lines += ["by NY hour of entry, MAIN:", TM.groupby(hr).agg(n=("r", "size"), R=("r", "mean")).round(3).T.to_string()]

# per family
rows = []
for f in T10.FAMS + ["CONTROL"]:
    g = R[R.family == f]
    gm = per(g, MAIN); gi = per(g, INFO)
    nd_m = len(dmain); nd_i = len(dd[(dd >= INFO[0]) & (dd < INFO[1])])
    d = {"family": f, "cand/day MAIN": gm.i.nunique() / nd_m, "raw R nat MAIN": gm[gm.with_trigger == 1].r.mean(),
         "raw R opp MAIN": gm[gm.with_trigger == 0].r.mean(), "raw R nat INFO": gi[gi.with_trigger == 1].r.mean()}
    pm = gm[np.isfinite(gm.p12)]
    if len(pm):
        q = pm.p12.rank(pct=True)
        d.update({"rank corr MAIN": spearmanr(pm.p12, pm.r).correlation, "top10% R": pm.r[q >= 0.9].mean(),
                  "top2% R": pm.r[q >= 0.98].mean(), "bottom10% R": pm.r[q <= 0.1].mean()})
    pi = gi[np.isfinite(gi.p12)]
    if len(pi):
        qi = pi.p12.rank(pct=True)
        d.update({"rank corr INFO": spearmanr(pi.p12, pi.r).correlation, "top10% R INFO": pi.r[qi >= 0.9].mean()})
    bt = TM[TM.family == f]
    d.update({"book n": len(bt), "book share%": len(bt) / max(len(TM), 1) * 100, "book R": bt.r.mean() if len(bt) else np.nan,
              "book win%": (bt.r > 0).mean() * 100 if len(bt) else np.nan, "book total R": bt.pnl.sum(),
              "book with-trig%": bt.with_trigger.mean() * 100 if len(bt) else np.nan,
              "book long%": (bt.side > 0).mean() * 100 if len(bt) else np.nan})
    for y in (2024, 2025, 2026):
        by = bt[bt.day.dt.year == y]
        d[f"book R {y}"] = by.r.mean() if len(by) else np.nan
    bi = TnI[TnI.family == f]
    d["INFO noswitch R"] = bi.r.mean() if len(bi) else np.nan
    rows.append(d)
FT = pd.DataFrame(rows).set_index("family")
lines += ["\n=== 5. families", FT.round(3).T.to_string()]

# combined
L = pd.read_parquet(f"{OUT}/t4_book_main.parquet"); Cb = pd.read_parquet(f"{OUT}/t6_compress_book.parquet")
lev, com = day_series(L, dmain), day_series(Cb, dmain)
M = pd.DataFrame({"LEVELS": lev, "0.5 COMPRESS": 0.5 * com, "ENGINE": daily})
M["CORE"] = M.LEVELS + M["0.5 COMPRESS"]; M["COMBINED"] = M.CORE + M.ENGINE
mm = M.groupby(M.index.to_period("M")).sum()
lines += ["\n=== 6. monthly MAIN", mm.round(1).to_string(),
          "positive months %:", (mm > 0).mean().mul(100).round(1).to_string(),
          f"months engine positive when CORE negative: {((mm.ENGINE > 0) & (mm.CORE < 0)).sum()} of {(mm.CORE < 0).sum()}",
          "monthly corr:", mm[["LEVELS", "ENGINE", "CORE"]].corr().round(3).to_string()]
for k in ("CORE", "COMBINED"):
    s = stats(M[k]); lines.append(f"{k}: " + ", ".join(f"{a} {s[a]:.2f}" for a in ("total_R", "max_dd_R", "ret/dd", "pos_months%", "R_wo_top10%days", "daily_SR_ann")))
txt = "\n".join(lines)
print(txt)
open(f"{OUT}/t10_detail.txt", "w", encoding="utf-8").write(txt)
