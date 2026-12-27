"""FX fades: a resting limit order at the level, against the approach direction.

Levels as v1.2: previous day/week high-low, Asia range, H4 block high-low, 00/50 pip round numbers.
Exits: stop k×H1 ATR beyond entry, TP at tp_r×risk (or none), close 5 min before USD high news or 16:55 NY.
Small grid (k × tp_r), chosen on OOS 2019–22; VALID 2023–26 alongside. Each pair's own walk-forward model,
then the v1.2 selection rules (top 5%, top 2% at 2×, up to 3 positions). FX lockboxes are untouched.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.pipeline import apply_v12, build_trades, period_stats, walk_forward

PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF"]
GRID = list(itertools.product([1.0, 1.5], [1.0, 1.5, np.nan]))  # (k, tp_r)
DAYS = {"OOS 2019-22": 1040, "VALID 2023-26": 790}
cal = cal_mod.load()

unf, rows = [], []
for sym in PAIRS:
    bars = load_bars(sym)
    inst = INSTRUMENTS[sym]
    c = inst["cost"]
    for k, tp in GRID:
        ts, Xs = build_trades(bars, cal, c, inst["round_step"], k=k, archetype="fade", tp_r=tp)
        # limit entries pay the spread once (the exit side) and no entry slippage
        ts["cost_r"] = (c.effective_spread(bars.spread.to_numpy()[ts.entry_idx.to_numpy()]) + c.slip_stop) / ts.risk
        tag = {"pair": sym, "k": k, "tp_r": "none" if np.isnan(tp) else tp}
        for per, g in ts[ts.period != "train-only"].groupby("period"):
            unf.append({**tag, "period": per, "fades": len(g), "avg_r": g.r.mean(), "win_rate": (g.r > 0).mean(),
                        "cost_r": g.cost_r.mean(), "gross_edge_r": (g.r + g.cost_r).mean()})
        oos = (ts.period == "OOS 2019-22").to_numpy()
        p, _ = walk_forward(ts, Xs)
        d = apply_v12(ts, p, p[oos], bars, c)
        for per, r in period_stats(d[d.period != "train-only"], DAYS).iterrows():
            rows.append({**tag, "period": per, **r.to_dict()})
    print(sym, "done", flush=True)

u = pd.DataFrame(unf).pivot_table(index=["pair", "k", "tp_r"], columns="period", sort=False,
                                  values=["avg_r", "gross_edge_r", "cost_r", "win_rate"])
u.columns = [f"{a} {b}" for a, b in u.columns]
m = pd.DataFrame(rows).pivot_table(index=["pair", "k", "tp_r"], columns="period", sort=False,
                                   values=["R_per_risk", "total_R", "max_dd_R", "per_day", "t_flat"])
m.columns = [f"{a} {b}" for a, b in m.columns]
best = m.sort_values("R_per_risk OOS 2019-22", ascending=False).groupby(level="pair").head(1)
md = ["# FX fades\n",
      "## All fades, no model\n", u.round(3).to_markdown(),
      "\n## Own model + v1.2 selection rules\n", m.round(3).to_markdown(),
      "\n## Best config per pair, chosen on OOS 2019–22\n", best.round(3).to_markdown()]
(config.REPORTS / "fx_fades.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
