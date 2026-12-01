"""Phase 1 engine check: random entries must lose about their cost and no more.

With no edge, E[R] = -(friction / risk) where friction = entry spread + slippage + commission.
If random trades show a clearly positive mean, the simulator leaks future information.
Also shows how fixed costs scale with stop size (the scalping problem).
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.metrics import summary

rng = np.random.default_rng(7)
bars = load_bars("XAUUSD", start="2018-01-01")
ny = bars.index.tz_convert("America/New_York")
mins_since_reopen = (ny.hour - 18) % 24 * 60 + ny.minute
eligible = np.flatnonzero((mins_since_reopen >= 30) & (mins_since_reopen < 22 * 60))  # avoid reopen and pre-close
picks = np.sort(rng.choice(eligible[:-500], size=30000, replace=False))

rows, lines = [], []
for sl_usd in [1.0, 2.0, 3.0, 5.0, 10.0]:
    for tp_r in [1.0, 2.0]:
        o = pd.DataFrame({"ts": bars.index[picks], "side": rng.choice([-1, 1], len(picks)),
                          "sl_dist": sl_usd, "tp_r": tp_r, "time_stop_bars": 480})
        t = simulate(bars, o, COST)
        s = summary(t)
        f = t[t.filled]
        spr_entry = COST.effective_spread(bars["spread"].to_numpy()[f.entry_idx.to_numpy()])
        friction = spr_entry + COST.slip_market + 2 * COST.commission_per_unit_side
        # stop exits pay extra stop slippage; market/time exits pay market slippage
        friction = friction + np.where(f.reason.isin(["sl"]), COST.slip_stop, 0) \
            + np.where(f.reason.isin(["time"]), COST.slip_market, 0)
        rows.append({"sl_$": sl_usd, "tp_r": tp_r, "trades": int(s.trades), "avg_r": s.avg_r,
                     "t_stat": s.t_stat, "expected_r_no_edge": -(friction / f.risk).mean(),
                     "cost_r": (friction / f.risk).mean(), "win_rate": s.win_rate,
                     "time_exits": (f.reason == "time").mean()})

res = pd.DataFrame(rows)
res["gap_vs_expected"] = res.avg_r - res.expected_r_no_edge
md = ["# Phase 1 sanity check: random entries (2018-01 → 2026-01-09, 30k trades each)\n",
      "Random side, fixed $ stop, TP at 1R or 2R, 8-hour time stop, FxPro Raw+ costs "
      f"(commission ${COST.commission_per_lot_side}/lot/side, spread buffer +${COST.spread_add}, "
      f"stop slippage ${COST.slip_stop}).\n",
      "`gap_vs_expected` should be close to 0, with no consistent positive sign.\n",
      res.round(3).to_markdown(index=False)]
(config.REPORTS / "phase1_random_sanity.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
