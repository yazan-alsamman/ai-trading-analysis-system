"""Run a strategy through the engine.

Examples
  python research/run_backtest.py daily_open_drift
  python research/run_backtest.py daily_open_drift --params "{\"sl_atr\": 0.3}" --manage "{\"max_bars\": 60}"
  python research/run_backtest.py daily_open_drift --manage "{\"max_bars\": 60}" --sweep entry_minute=60,180,600,960
HOLDOUT (2026-07 .. 2026-11) is hidden unless --holdout is given. Do not use it to tune.
"""
import argparse
import json
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine.config import Costs  # noqa: E402
from engine.data import Arrays, load_market  # noqa: E402
from engine.metrics import report, split_periods, summary  # noqa: E402
from engine.sim import Manage, simulate  # noqa: E402
from engine.strategies import REGISTRY  # noqa: E402

pd.set_option("display.width", 220)


def parse_value(v: str):
    try:
        return json.loads(v)
    except json.JSONDecodeError:
        return v


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("strategy", choices=sorted(REGISTRY))
    ap.add_argument("--params", default="{}", help="strategy params as JSON")
    ap.add_argument("--manage", default="{}", help="trade management as JSON (engine.sim.Manage)")
    ap.add_argument("--costs", default="{}", help="cost overrides as JSON (engine.config.Costs)")
    ap.add_argument("--risk", type=float, default=1.0, help="risk %% per trade for the account sim")
    ap.add_argument("--sweep", default=None, help="param=v1,v2,... (strategy param or manage.<field>)")
    ap.add_argument("--holdout", action="store_true", help="also show HOLDOUT (final check only)")
    ap.add_argument("--save", default=None, help="save trades CSV to research/output/<name>.csv")
    a = ap.parse_args()

    t0 = time.time()
    costs = Costs(**json.loads(a.costs))
    bars = load_market(costs)
    arr = Arrays.from_frame(bars)
    params, manage = json.loads(a.params), json.loads(a.manage)
    fn = REGISTRY[a.strategy]
    print(f"bars {len(bars):,} loaded in {time.time() - t0:.1f}s; costs {costs}")

    if a.sweep:
        key, vals = a.sweep.split("=", 1)
        rows = []
        for v in [parse_value(x) for x in vals.split(",")]:
            p, m = dict(params), dict(manage)
            if key.startswith("manage."):
                m[key.split(".", 1)[1]] = v
            else:
                p[key] = v
            tr = simulate(arr, fn(bars, **p), Manage(**m), costs)
            for name, part in split_periods(tr, a.holdout).items():
                s = summary(part)
                rows.append({key: v, "period": name, **{k: s.get(k) for k in
                             ["n", "win%", "net>0%", "exp_r", "pf", "total_r", "max_dd_r"]}})
        out = pd.DataFrame(rows).set_index([key, "period"]).astype(float).round(3)
        print(out.to_string())
        return

    tr = simulate(arr, fn(bars, **params), Manage(**manage), costs)
    print(report(tr, f"{a.strategy} params={params} manage={manage}", a.risk, a.holdout))
    if a.save:
        os.makedirs("research/output", exist_ok=True)
        tr.to_csv(f"research/output/{a.save}.csv", index=False)
    print(f"done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
