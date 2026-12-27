"""Phase 3b: exits and in-trade management for the model-selected intraday breaks.

Entries are fixed: the Phase 3 walk-forward top-20% (threshold taken from 2019–22 OOS only).
Only the exit plan varies. The plan is chosen on OOS 2019–22 and read once on 2023 → 2026-01-09.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.levels import htf_atr
from tsr.metrics import summary

bars = load_bars("XAUUSD")
atr_h1 = htf_atr(bars, "1h", 24)
oos = pd.read_parquet(config.REPORTS / "phase3_oos_intraday.parquet")
fit = oos.period == "OOS 2019-22"
thr = oos.loc[fit, "p_raw"].quantile(0.8)
sel = oos[oos.p_raw >= thr].reset_index(drop=True)
base_cols = ["ts", "side", "entry_type", "force_exit_ts", "sig_i", "period", "group"]
atr_at_sig = atr_h1.to_numpy()[sel.sig_i.to_numpy()]

GRID = {
    "k": [1.0, 1.5, 2.0],
    "tp_r": [1.0, 1.5, 2.0, 3.0, np.nan],      # nan = no fixed target (exit by management / day end)
    "be": [np.nan, 1.0],                        # move stop to entry + 0.1R once +1R is seen
    "trail": [np.nan, 1.0, 2.0],                # ATR(H1) trailing stop, armed at +1R
    "partial": [np.nan, 1.0],                   # take 50% at +1R
    "time_stop": [0, 240],
}
rows = []
for k, tp, be, trail, part, ts in itertools.product(*GRID.values()):
    if np.isnan(tp) and np.isnan(trail) and ts == 0 and np.isnan(be):
        pass  # pure "hold to day end" is still a valid plan
    o = sel[base_cols].copy()
    o["sl_dist"] = k * atr_at_sig
    o["tp_r"] = tp
    o["be_trigger_r"], o["be_offset_r"] = be, 0.1
    o["trail_atr"], o["trail_start_r"] = trail, 1.0
    o["partial_r"], o["partial_frac"] = part, 0.5
    o["time_stop_bars"] = ts
    t = simulate(bars, o, COST, atr=atr_h1)
    for per, g in t.groupby("period"):
        s = summary(g)
        rows.append({"k": k, "tp_r": tp, "be": be, "trail": trail, "partial": part, "time_stop": ts,
                     "period": per, "trades": s.trades, "win_rate": s.win_rate, "avg_r": s.avg_r,
                     "t_stat": s.t_stat, "pf": s.profit_factor, "max_dd_r": s.max_dd_r,
                     "avg_risk_$_recent": np.nan})
res = pd.DataFrame(rows)
keys = list(GRID)
wide = res.pivot_table(index=keys, columns="period", values=["avg_r", "t_stat", "win_rate", "max_dd_r"],
                       dropna=False)
wide.columns = [f"{a} {b}" for a, b in wide.columns]
wide = wide.sort_values("avg_r OOS 2019-22", ascending=False)

# robustness: average OOS avg_r of each single choice, across all other settings
marg = []
for key in keys:
    m = res[res.period == "OOS 2019-22"].groupby(key, dropna=False)["avg_r"].mean()
    v = res[res.period == "VALID 2023-26"].groupby(key, dropna=False)["avg_r"].mean()
    for val in m.index:
        marg.append({"setting": key, "value": val, "OOS 2019-22": m[val], "VALID 2023-26": v[val]})
marg = pd.DataFrame(marg)

baseline = wide.loc[(1.5, 2.0, np.nan, np.nan, np.nan, 0)] if (1.5, 2.0, np.nan, np.nan, np.nan, 0) in wide.index else None
md = ["# Phase 3b: exit plans for the model's top-20% intraday breaks\n",
      f"Same {len(sel):,} entries for every plan. Plan chosen on OOS 2019–22, then read on VALID 2023–26.\n",
      "Settings: k = stop in H1 ATRs; tp_r = target (nan = none); be = breakeven(+0.1R) after +1R; "
      "trail = ATR(H1) trailing multiple armed at +1R; partial = 50% off at +1R; time_stop in minutes.\n",
      "## Average effect of each single setting (avg R across all other settings)\n",
      marg.round(3).to_markdown(index=False),
      "\n## Top 15 plans by OOS 2019–22\n", wide.head(15).round(3).to_markdown(),
      "\n## Phase 3 plan for reference (k1.5, TP 2R, no management)\n",
      baseline.round(3).to_frame().T.to_markdown() if baseline is not None else "n/a"]
(config.REPORTS / "phase3b_exits.md").write_text("\n".join(md), encoding="utf-8")
res.to_csv(config.REPORTS / "phase3b_exits_grid.csv", index=False)
print("\n".join(md))
