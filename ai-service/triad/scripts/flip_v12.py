"""User idea (2026-11-24): during a v1.2 trade, when price pulls back by a set amount, close at the current profit and
open a trade in the OPPOSITE direction. Rules fixed before running. A = H1 ATR at the v1.2 signal.

CLOSE rule (= ATR trailing stop of the simulator): once the trade has been ≥ 1A in profit, close when price pulls back
X × A from the best close (X = 0.5 or 1.0). Otherwise v1.2's normal exits (SL 1.5A, news / 16:55 NY).
FLIP: at the bar where that close happens, open the opposite trade at the next bar's open; stop just beyond the best
price of the original trade (+0.1A); target 1R, or no target (held to the original's scheduled exit).
Compared per ORIGINAL v1.2 signal: profit of (closed trade + flip trade) in units of A vs v1.2 as is. 2019–2025.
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
atr_s = htf_atr(bars, "1h", 24)
A_all = atr_s.to_numpy()
day = session_info(idx)["day"].to_numpy()
v12 = pd.read_parquet(config.DATA / "engine" / "e2_v12.parquet")
sig = v12.entry_idx.to_numpy() - 1
A = A_all[sig]
ts = idx[sig]
fe = day_end_utc(day[sig])
nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
base = pd.DataFrame({"ts": ts, "side": v12.side.to_numpy(), "entry_type": "market", "sl_dist": 1.5 * A,
                     "force_exit_ts": fe, "period": v12.period.to_numpy(), "A": A, "k": np.arange(len(v12))})

rows = []
for cl, cost in (("Raw", RAW), ("Standard", STANDARD)):
    ref = simulate(bars, base, cost)
    ref["pnl_A"] = ref.pnl / ref.A
    for per, g in ref.groupby("period"):
        rows.append({"variant": "v1.2 as is", "costs": cl, "period": per, "signals": len(g),
                     "closed_early": 0.0, "flip_win": np.nan, "flip_avg_A": np.nan,
                     "profit_per_signal_A": g.pnl_A.mean()})
    for X in (0.5, 1.0):
        lg1 = simulate(bars, base.assign(trail_atr=X, trail_start_r=1 / 1.5), cost, atr=atr_s)
        lg1["pnl_A"] = lg1.pnl / lg1.A
        early = lg1.reason == "managed_stop"
        rows.append({"variant": f"close on {X}A pullback (no flip)", "costs": cl, "period": "all", "signals": len(lg1)})
        for per, g in lg1.groupby("period"):
            rows.append({"variant": f"close on {X}A pullback (no flip)", "costs": cl, "period": per, "signals": len(g),
                         "closed_early": (g.reason == "managed_stop").mean(), "profit_per_signal_A": g.pnl_A.mean()})
        f = lg1[early]
        best = f.entry_px + f.side * f.mfe_r * f.risk
        for tp in (1.0, np.nan):
            fl = pd.DataFrame({"ts": idx[f.exit_idx.to_numpy()], "side": -f.side.to_numpy(), "entry_type": "market",
                               "sl": (best + f.side * 0.1 * f.A).to_numpy(), "tp_r": tp,
                               "force_exit_ts": f.force_exit_ts.to_numpy(), "A": f.A.to_numpy(), "k": f.k.to_numpy()})
            leg2 = simulate(bars, fl, cost)
            leg2 = leg2[leg2.filled]
            leg2["pnl_A"] = leg2.pnl / leg2.A
            tot = lg1[["k", "period", "pnl_A"]].merge(leg2[["k", "pnl_A", "r"]].rename(columns={"pnl_A": "f_A"}),
                                                     on="k", how="left")
            tot["sum_A"] = tot.pnl_A + tot.f_A.fillna(0)
            lab = f"close on {X}A pullback + FLIP (TP {'1R' if tp == 1.0 else 'none'})"
            for per, g in tot.groupby("period"):
                fg = g.dropna(subset=["f_A"])
                rows.append({"variant": lab, "costs": cl, "period": per, "signals": len(g),
                             "closed_early": len(fg) / len(g), "flip_win": (fg.r > 0).mean(),
                             "flip_avg_A": fg.f_A.mean(), "profit_per_signal_A": g.sum_A.mean()})
R = pd.DataFrame(rows)
R = R[R.period != "all"]
md = ["# Close on a pullback and flip — v1.2 signals (gold, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      R.round(3).to_markdown(index=False)]
(config.REPORTS / "flip_v12.md").write_text("\n".join(md), encoding="utf-8")
print(R.round(3).to_string())
