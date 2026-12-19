"""Phase 3e: breakeven / trailing stop variants on v1.1 (top 5%, up to 3 positions, news exit).

Same entries for every variant; only the in-trade stop management changes. The portfolio rule is
re-run per variant because earlier exits free position slots.
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.levels import htf_atr
from tsr.portfolio import period_stats, run_portfolio

bars = load_bars("XAUUSD")
atr_h1 = htf_atr(bars, "1h", 24)
t_all = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
fit = t_all.period == "OOS 2019-22"
sel = t_all[t_all.p_raw >= t_all.loc[fit, "p_raw"].quantile(0.95)].reset_index(drop=True)
ORDER_COLS = ["ts", "side", "entry_type", "sl_dist", "tp_r", "time_stop_bars", "force_exit_ts"]

V = {"none (v1.1)": {}}
for trig in (0.5, 1.0, 1.5, 2.0):
    for off in (0.0, 0.1):
        V[f"BE at +{trig}R → entry{'+0.1R' if off else ''}"] = {"be_trigger_r": trig, "be_offset_r": off}
for mult, start in ((1.5, 1.0), (2.0, 1.0), (3.0, 1.0), (2.0, 2.0), (3.0, 2.0)):
    V[f"trail {mult}×ATR(H1) from +{start}R"] = {"trail_atr": mult, "trail_start_r": start}
V["BE +1R → entry+0.1R, then trail 3×ATR from +2R"] = {"be_trigger_r": 1.0, "be_offset_r": 0.1,
                                                        "trail_atr": 3.0, "trail_start_r": 2.0}

rows = []
for name, mg in V.items():
    o = sel[ORDER_COLS].copy()
    for k, v in mg.items():
        o[k] = v
    t = simulate(bars, o, COST, atr=atr_h1)
    t["p_raw"], t["period"] = sel.p_raw.to_numpy(), sel.period.to_numpy()
    d = run_portfolio(t[t.filled], bars, COST, max_pos=3, direction="any")
    for per, g in d.groupby("period"):
        s = period_stats(g)
        rows.append({"variant": name, "period": per, **s,
                     "stopped_at_be_or_trail": (g.reason == "managed_stop").mean(),
                     "avg_win_r": g.r[g.r > 0].mean(), "avg_loss_r": g.r[g.r <= 0].mean()})

res = pd.DataFrame(rows)
wide = res.pivot_table(index="variant", columns="period",
                       values=["avg_r", "win_rate", "total_r", "max_dd_r", "ret_over_dd",
                               "stopped_at_be_or_trail", "avg_win_r", "avg_loss_r"], sort=False)
wide.columns = [f"{a} {b}" for a, b in wide.columns]
wide = wide.loc[list(V)]
md = ["# Phase 3e: breakeven and trailing stops on v1.1\n",
      "Same entries (model top 5%), up to 3 positions, exit before USD high news or 16:55 NY.\n",
      wide.round(3).to_markdown()]
(config.REPORTS / "phase3e_breakeven.md").write_text("\n".join(md), encoding="utf-8")
print(wide[["avg_r OOS 2019-22", "avg_r VALID 2023-26", "win_rate OOS 2019-22", "win_rate VALID 2023-26",
            "max_dd_r OOS 2019-22", "max_dd_r VALID 2023-26", "ret_over_dd OOS 2019-22", "ret_over_dd VALID 2023-26",
            "stopped_at_be_or_trail VALID 2023-26", "avg_win_r VALID 2023-26"]].round(3).to_markdown())
