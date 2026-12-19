"""Pullback entries for the v1.2 signals.

Same signals as v1.2 (level breaks, walk-forward model top 5%, top 2% at 2×). Instead of a market entry
after the breakout bar, a limit order is placed back toward the broken level:
  entry = level + f × (break close − level)   (f = 0 → exact retest of the level, f = 0.5 → half-way)
It is valid for `wait` minutes. Stop = k × H1 ATR from the fill; no TP; same news / 16:55 NY exits.
Unfilled signals are missed trades. Chosen on OOS 2019–22, VALID 2023–26 alongside.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import htf_atr
from tsr.pipeline import build_trades, walk_forward
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
atr_h1 = htf_atr(bars, "1h", 24).to_numpy()
close = bars.close.to_numpy()

tg, Xg = build_trades(bars, cal, cost, gi["round_step"], k=1.5)
pg, _ = walk_forward(tg, Xg)
ref = np.sort(pg[(tg.period == "OOS 2019-22").to_numpy()])
tt = tg.assign(p_raw=pg).dropna(subset=["p_raw"])
pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
tt["w"] = np.select([pct <= 2, pct <= 5], [2.0, 1.0], 0.0)
sig = tt[tt.w > 0].reset_index(drop=True)          # the v1.2 signals (market-entry results in sig.r)


def book(t: pd.DataFrame) -> pd.DataFrame:
    d = run_portfolio(t, bars, cost, 3, "any")
    return d.merge(t[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]), on=["entry_idx", "side"])


def stats(d: pd.DataFrame) -> dict:
    out = {}
    for per, g in d[d.period != "train-only"].groupby("period"):
        pnl = (g.w * g.r).to_numpy()
        eq = np.cumsum(pnl)
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = {"trades": len(g), "R_per_risk": pnl.sum() / g.w.sum(), "total_R": pnl.sum(),
                    "max_dd": mdd, "ret_over_dd": pnl.sum() / abs(mdd), "win_rate": (g.r > 0).mean()}
    return out


rows = []
for per, s in stats(book(sig)).items():
    rows.append({"entry": "v1.2 market (reference)", "f": "-", "wait": "-", "k": 1.5, "period": per,
                 "fill_rate": 1.0, **s})

for f, wait, k in itertools.product([0.0, 0.5], [60, 240], [1.0, 1.5]):
    o = sig[["ts", "side", "force_exit_ts", "period", "p_raw", "w"]].copy()
    o["entry_type"] = "limit"
    o["entry_price"] = sig.level + f * (close[sig.sig_i] - sig.level)
    o["expiry_bars"] = wait
    o["sl_dist"] = k * atr_h1[sig.sig_i]
    t = simulate(bars, o, cost)
    # same-signal comparison: what did the filled vs missed signals do with a market entry?
    filled = t.filled.to_numpy()
    for per in ("OOS 2019-22", "VALID 2023-26"):
        m = (sig.period == per).to_numpy()
        st = stats(book(t[t.filled]))
        if per not in st:
            continue
        rows.append({"entry": "pullback", "f": f, "wait": wait, "k": k, "period": per,
                     "fill_rate": filled[m].mean(), **st[per],
                     "mkt_r_of_filled": sig.r[m & filled].mean(), "mkt_r_of_missed": sig.r[m & ~filled].mean()})

res = pd.DataFrame(rows).pivot_table(index=["entry", "f", "wait", "k"], columns="period", sort=False,
                                     values=["fill_rate", "trades", "R_per_risk", "total_R", "max_dd", "ret_over_dd",
                                             "mkt_r_of_filled", "mkt_r_of_missed"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# Pullback entries for v1.2 signals\n",
      "f = how far back toward the broken level (0 = exact retest). wait = minutes the limit order stays live. "
      "k = stop in H1 ATRs from the fill. mkt_r_of_filled / missed = the v1.2 market-entry result of the signals "
      "that did / did not get a pullback fill (shows adverse selection).\n",
      res.round(3).to_markdown()]
(config.REPORTS / "pullback_v12.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
