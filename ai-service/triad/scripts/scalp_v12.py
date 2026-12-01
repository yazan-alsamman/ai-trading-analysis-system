"""Scalping on v1.2's signals (gold, dev data, v1.2 trades 2019–2025 from the frozen walk-forward model).
Rules fixed before running (2026-11-24). A = H1 ATR at the v1.2 signal bar. Costs: Raw (research) and Standard (≈0.33 spread).

A. v1.2 ENTRY, SCALP MANAGEMENT (same entries as v1.2, different exits; the v1.2 news / 16:55 exit still applies):
   A1 SL 0.5A, TP 0.5A, max 60 min     A2 SL 0.5A, TP 1.0A, max 120 min
   A3 SL 1.5A (v1.2's), TP 0.5A, max 120 min     A4 SL $8, TP $8 (80 points), max 60 min
   Reference: v1.2 as it is (SL 1.5A, no TP, to 16:55 NY / before news).
B. PULLBACK SCALPS WHILE A v1.2 TRADE IS OPEN (in its direction, until its exit; ≤ 3 per v1.2 trade; after each scalp a
   NEW best price since the v1.2 entry is needed before the next):
   B1 limit buy (sell) at (best price since entry − 0.5A), computed from closed bars; SL 0.5A beyond, TP 1R, max 60 min.
   B2 after a 0.5A pullback from the best price, enter on the first M1 close beyond the last 5 bars' high (low);
      SL beyond the pullback extreme + 0.1A (min 0.25A), TP 1R, max 60 min.
   CONTROL: the same B1/B2 on level breaks the engine scored in its bottom half (not v1.2-quality breaks).
Reports: net R per trade, win %, profit in units of A (comparable across variants), per period and year.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS, CostModel
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import day_end_utc, htf_atr, session_info

cal = cal_mod.load()
RAW = INSTRUMENTS["XAUUSD"]["cost"]
STANDARD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
bars = load_bars("XAUUSD")
idx = bars.index
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
A_all = htf_atr(bars, "1h", 24).to_numpy()
day = session_info(idx)["day"].to_numpy()
v12 = pd.read_parquet(config.DATA / "engine" / "e2_v12.parquet")        # frozen v1.2 book 2019–2025 (engine_e2_explore)
rows = pd.read_parquet(config.DATA / "engine" / "e2_rows.parquet")


def sched_exit(sig_i):
    ts = idx[sig_i]
    fe = day_end_utc(day[sig_i])
    nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    return fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)


def run(orders, cost):
    t = simulate(bars, orders, cost)
    t = t[t.filled].copy()
    t["pnl_A"] = t.pnl / t.A
    return t


def summarize(t, label, cost_lab):
    out = []
    for per, g in t.groupby("period"):
        out.append({"variant": label, "costs": cost_lab, "period": per, "trades": len(g), "win": (g.r > 0).mean(),
                    "avg_r": g.r.mean(), "avg_profit_in_A": g.pnl_A.mean(), "total_in_A": g.pnl_A.sum(),
                    "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g))})
    return out


# ---------------- A: v1.2 entries, scalp exits
sig = v12.entry_idx.to_numpy() - 1
base = pd.DataFrame({"ts": idx[sig], "side": v12.side.to_numpy(), "entry_type": "market", "force_exit_ts": sched_exit(sig),
                     "period": v12.period.to_numpy(), "A": A_all[sig]})
variants = {"v1.2 as is (SL 1.5A, no TP)": dict(sl_dist=1.5 * base.A, tp_r=np.nan, time_stop_bars=0),
            "A1 SL 0.5A TP 0.5A 60m": dict(sl_dist=0.5 * base.A, tp_r=1.0, time_stop_bars=60),
            "A2 SL 0.5A TP 1.0A 120m": dict(sl_dist=0.5 * base.A, tp_r=2.0, time_stop_bars=120),
            "A3 SL 1.5A TP 0.5A 120m": dict(sl_dist=1.5 * base.A, tp_r=1 / 3, time_stop_bars=120),
            "A4 SL $8 TP $8 60m": dict(sl_dist=8.0, tp_r=1.0, time_stop_bars=60)}
res = []
yearly = []
for name, kw in variants.items():
    od = base.assign(**kw)
    for cl, cost in (("Raw", RAW), ("Standard", STANDARD)):
        t = run(od, cost)
        res += summarize(t, name, cl)
        if cl == "Raw":
            yearly.append(t.groupby(t.entry_time.dt.year).pnl_A.mean().rename(name))


# ---------------- B: pullback scalps inside open trades
def pullback_orders(trades: pd.DataFrame, mode: str) -> pd.DataFrame:
    out = []
    for tr in trades.itertuples():
        e, x, s = int(tr.entry_idx), int(tr.exit_idx), int(tr.side)
        a = A_all[e - 1]
        if not np.isfinite(a):
            continue
        fe = sched_exit(np.array([e - 1]))[0]
        best = o[e]
        armed, n, pb_ext, in_pb = True, 0, None, False
        for k in range(e, x + 1):
            # values known at the close of bar k-1: best, armed state
            if mode == "B1" and armed and k > e:
                lim = best - s * 0.5 * a
                if (s > 0 and l[k] <= lim) or (s < 0 and h[k] >= lim):
                    out.append((idx[k - 1], s, "limit", lim, 1, lim - s * 0.5 * a, tr.period, a, fe))
                    n += 1
                    armed = False
            if mode == "B2" and armed and k > e + 5:
                if not in_pb and ((s > 0 and l[k] <= best - 0.5 * a) or (s < 0 and h[k] >= best + 0.5 * a)):
                    in_pb, pb_ext = True, (l[k] if s > 0 else h[k])
                elif in_pb:
                    pb_ext = min(pb_ext, l[k]) if s > 0 else max(pb_ext, h[k])
                    lo5, hi5 = l[k - 5:k].min(), h[k - 5:k].max()
                    if (s > 0 and c[k] > hi5) or (s < 0 and c[k] < lo5):
                        sl = pb_ext - s * 0.1 * a
                        if s * (c[k] - sl) < 0.25 * a:
                            sl = c[k] - s * 0.25 * a
                        out.append((idx[k], s, "market", np.nan, 1, sl, tr.period, a, fe))
                        n += 1
                        armed, in_pb = False, False
            nb = max(best, h[k]) if s > 0 else min(best, l[k])
            if not armed and s * (nb - best) > 0:
                armed = True
            best = nb
            if n >= 3:
                break
    od = pd.DataFrame(out, columns=["ts", "side", "entry_type", "entry_price", "expiry_bars", "sl", "period", "A",
                                    "force_exit_ts"])
    od["tp_r"] = 1.0
    od["time_stop_bars"] = 60
    return od


ctrl = rows[(rows.row_family == 0) & (rows.period != "train-only")]
ctrl = ctrl[ctrl.p < ctrl.p.median()].drop_duplicates(["entry_idx", "side"])
ctrl = ctrl.sample(n=min(len(ctrl), len(v12) * 2), random_state=1).sort_values("entry_idx")
for mode in ("B1", "B2"):
    for lab, tr in ((f"{mode} pullback scalps inside v1.2 trades", v12), (f"{mode} CONTROL: inside bottom-half breaks", ctrl)):
        od = pullback_orders(tr, mode)
        for cl, cost in (("Raw", RAW), ("Standard", STANDARD)):
            t = run(od, cost)
            res += summarize(t, lab, cl)
            if cl == "Raw":
                yearly.append(t.groupby(t.entry_time.dt.year).pnl_A.mean().rename(lab))
        res.append({"variant": lab, "costs": "-", "period": "scalps per source trade",
                    "trades": len(od) / len(tr)})
R = pd.DataFrame(res)
Y = pd.concat(yearly, axis=1).T
md = ["# Scalping on v1.2 signals (gold, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      "avg_profit_in_A = net profit per trade in units of the H1 ATR at the signal (v1.2 risks 1.5A per trade), so "
      "variants with different stops are comparable.\n",
      R.round(3).to_markdown(index=False), "\n## Average profit per trade in A, by year (Raw costs)\n", Y.round(3).to_markdown()]
(config.REPORTS / "scalp_v12.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
