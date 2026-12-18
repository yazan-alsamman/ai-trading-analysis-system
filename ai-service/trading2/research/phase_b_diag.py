"""Phase B diagnostics: is the problem the idea or the cost?
Runs selected configs under three cost models (recorded / today's profile / zero).
Usage: python research/phase_b_diag.py"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine.config import Costs  # noqa: E402
from engine.data import Arrays, load_market  # noqa: E402
from engine.metrics import split_periods, summary  # noqa: E402
from engine.sim import Manage, simulate  # noqa: E402
from engine.strategies import REGISTRY  # noqa: E402

pd.set_option("display.width", 250)

CONFIGS = {
    "RB asia->day opp tp2": ("range_breakout", dict(range_start=60, range_end=480, trade_end=1080, sl_mode="opposite", tp_r=2.0)),
    "RB asia->day opp tp3": ("range_breakout", dict(range_start=60, range_end=480, trade_end=1080, sl_mode="opposite", tp_r=3.0)),
    "RB preNY->NY opp tp2": ("range_breakout", dict(range_start=780, range_end=930, trade_end=1080, sl_mode="opposite", tp_r=2.0)),
    "SW asia NY tp1.5 rc2": ("sweep_reversal", dict(levels=("asia",), win_start=900, win_end=1080, tp_r=1.5, reclaim_bars=2)),
    "SW pd+asia day tp1.5": ("sweep_reversal", dict(levels=("pd", "asia"), win_start=480, win_end=1080, tp_r=1.5, reclaim_bars=4)),
}
MANAGE = Manage(flat_minute=22 * 60)


def main() -> None:
    rows, yearly = [], {}
    for model in ("recorded", "profile", "zero"):
        costs = Costs(spread_model=model)
        bars = load_market(costs)
        arr = Arrays.from_frame(bars)
        for label, (name, p) in CONFIGS.items():
            tr = simulate(arr, REGISTRY[name](bars, **p), MANAGE, costs)
            for per, part in split_periods(tr).items():
                s = summary(part)
                rows.append({"config": label, "cost": model, "period": per, "n": s["n"], "win%": s["win%"],
                             "exp_r": s["exp_r"], "pf": s["pf"], "avg_risk_$": part["r_px"].mean()})
            if model == "profile":
                seen = pd.concat(split_periods(tr).values())
                yearly[label] = seen.groupby(seen["entry_time"].dt.year)["r"].mean()
    t = pd.DataFrame(rows).set_index(["config", "period", "cost"]).sort_index()
    print(t.round(3).to_string())
    print("\n=== exp_r per year with today's cost profile")
    print(pd.DataFrame(yearly).round(3).to_string())


if __name__ == "__main__":
    main()
