"""Bitcoin swing, step 2: regime filter, trailing exits, shorts only in downtrends.

Base candidate: Donchian 55 long, stop 2×daily ATR, exit after 15 days, up to 3 positions.
Variants (small, principled grid):
  N        : 20, 55
  regime   : none | close > SMA200 | SMA50 > SMA200   (longs need up-regime; shorts need down-regime)
  shorts   : off | on (only in the down-regime)
  exit     : fixed 15 days | ATR trailing stop (3× or 4.5× daily ATR from the start), max 60 days
Chosen on OOS 2019–22 by return ÷ max drawdown (portfolio, up to 3 positions); VALID 2023–26 and the
2022 bear year are shown alongside. BTC lockbox untouched.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels
from tsr.portfolio import run_portfolio
from tsr.swing import daily_atr_on_bars, day_closes, donchian_regime

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
bars = load_bars("BTCUSD")
cost = INSTRUMENTS["BTCUSD"]["cost"]
d = day_closes(bars, build_levels(bars, round_step="pct:0.01"))
atr_d = daily_atr_on_bars(bars, d)

EXITS = {"fixed 15d": (15, np.nan), "trail 3×ATR (≤60d)": (60, 3.0), "trail 4.5×ATR (≤60d)": (60, 4.5)}
rows, yearly = [], {}
for n, regime, shorts, (ex_name, (hold, trail)) in itertools.product(
        [20, 55], ["none", "sma200", "cross"], [False, True], EXITS.items()):
    o = donchian_regime(d, n, hold, 2.0, regime, shorts)
    if np.isfinite(trail):
        o["trail_atr"], o["trail_start_r"] = trail, 0.0
    t = simulate(bars, o, cost, atr=atr_d)
    t = apply_swap(t[t.filled], -30.0, -10.0)
    t = t[t.entry_time >= pd.Timestamp("2019-01-01", tz="UTC")].copy()
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    t["p_raw"] = 0.0
    p = run_portfolio(t, bars, cost, 3, "any")
    key = (n, regime, "long+short" if shorts else "long", ex_name)
    yearly[key] = p.groupby(p.entry_time.dt.year).r.sum()
    for per, g in p.groupby("period"):
        eq = g.r.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        rows.append({"N": n, "regime": regime, "sides": key[2], "exit": ex_name, "period": per, "trades": len(g),
                     "avg_r": g.r.mean(), "R_per_year": g.r.sum() / yrs, "max_dd": dd,
                     "ret_over_dd": g.r.sum() / abs(dd) if dd < 0 else np.inf,
                     "avg_nights": g.get("nights", pd.Series(dtype=float)).mean() if "nights" in g else np.nan,
                     "short_R": g.r[g.side < 0].sum()})
res = pd.DataFrame(rows).pivot_table(index=["N", "regime", "sides", "exit"], columns="period", sort=False,
                                     values=["trades", "avg_r", "R_per_year", "max_dd", "ret_over_dd", "short_R"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res = res.sort_values("ret_over_dd OOS 2019-22", ascending=False)
yr = pd.DataFrame(yearly).T
yr.index = pd.MultiIndex.from_tuples(yr.index, names=["N", "regime", "sides", "exit"])
top = res.head(8).index
md = ["# Bitcoin swing, step 2: regime filter, trailing exits, shorts in downtrends\n",
      "Portfolio: up to 3 positions; stop 2×daily ATR at entry; spread ×1.5 + swap. Sorted by OOS 2019–22 return ÷ max DD.\n",
      res.round(2).to_markdown(),
      "\n## Total R per year for the top 8 (2022 = bear year)\n", yr.loc[top].round(1).to_markdown()]
(config.REPORTS / "btc_swing_improve.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
