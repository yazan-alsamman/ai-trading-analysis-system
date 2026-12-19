"""Was the BTC intraday failure a stop-placement problem?

Same BTC level breaks as the v1.2 pipeline (no model), same exits (no TP, 5 min before USD high news or
16:55 NY). Only the stop rule changes:
  ATR   : k × H1 ATR, k ∈ {1, 1.5, 2.5, 4, 6}
  PCT   : p % of price, p ∈ {0.5, 1, 2}
  STRUCT: beyond the broken level by m × H1 ATR, m ∈ {0.25, 0.5, 1}
For each: gross edge (before costs), cost, swap-free net R, by period. Also: the v1.2-style model on top.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import build_levels, htf_atr
from tsr.setups import level_events, make_orders

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
bars = load_bars("BTCUSD")
c = INSTRUMENTS["BTCUSD"]["cost"]
lv = build_levels(bars, round_step="pct:0.01")
atr = htf_atr(bars, "1h", 24).to_numpy()
close = bars.close.to_numpy()
ev = level_events(bars, lv)
ev = ev[ev.kind.str.startswith("break")].reset_index(drop=True)
base = make_orders(bars, ev, "break", atr, np.nan, 0)  # sl_dist placeholder; replaced below
sig_ts = bars.index[base.sig_i.to_numpy()]
fe = pd.DatetimeIndex(base.force_exit_ts)
nxt = next_news_utc(cal, sig_ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
base["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
si = base.sig_i.to_numpy()

RULES = {f"ATR {k}×H1": k * atr[si] for k in (1.0, 1.5, 2.5, 4.0, 6.0)}
RULES.update({f"PCT {p}% of price": p / 100 * close[si] for p in (0.5, 1.0, 2.0)})
# structural: the stop sits m×ATR beyond the broken level; distance from the expected entry ≈ |close − level| + m×ATR
RULES.update({f"STRUCT level ∓ {m}×H1": np.abs(close[si] - base.level.to_numpy()) + m * atr[si] for m in (0.25, 0.5, 1.0)})

rows = []
for name, dist in RULES.items():
    o = base.copy()
    o["sl_dist"] = dist
    t = simulate(bars, o, c)
    t = t[t.filled & (t.entry_time >= pd.Timestamp("2019-01-01", tz="UTC"))].copy()
    t["cost_r"] = c.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()]) / t.risk
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    for per, g in t.groupby("period"):
        rows.append({"stop rule": name, "period": per, "trades": len(g),
                     "median stop % of price": 100 * np.median(g.risk / g.entry_px),
                     "cost_r": g.cost_r.mean(), "gross_r": (g.r + g.cost_r).mean(), "net_r": g.r.mean(),
                     "stopped_out": (g.reason == "sl").mean()})
res = pd.DataFrame(rows).pivot_table(index="stop rule", columns="period", sort=False,
                                     values=["median stop % of price", "cost_r", "gross_r", "net_r", "stopped_out"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# BTC intraday breaks: does a different stop rule fix it?\n",
      "All BTC level breaks, no model; exits as v1.2 (no TP, news / 16:55 NY). Spread ×1.5, no swap (intraday).\n",
      res.round(3).to_markdown()]
(config.REPORTS / "btc_stop_sweep.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
