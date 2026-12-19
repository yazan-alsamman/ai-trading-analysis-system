"""Phase B: parameter grids for range_breakout and sweep_reversal.

Usage: python research/phase_b_grid.py [range_breakout|sweep_reversal|all]
Choose on DEV only; VAL is shown to confirm, HOLDOUT stays locked.
Writes research/output/grid_<strategy>.csv
"""
import itertools
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine.config import Costs  # noqa: E402
from engine.data import Arrays, load_market  # noqa: E402
from engine.metrics import split_periods, summary  # noqa: E402
from engine.sim import Manage, simulate  # noqa: E402
from engine.strategies import REGISTRY  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 200)

GRIDS = {
    "range_breakout": {
        "window": [(60, 480, 840), (60, 480, 1080), (480, 900, 1080), (780, 930, 1080)],
        "sl_mode": ["mid", "opposite"],
        "tp_r": [1.0, 1.5, 2.0, 3.0],
    },
    "sweep_reversal": {
        "levels": [("pd",), ("asia",), ("pd", "asia")],
        "win": [(480, 1080), (900, 1080)],
        "tp_r": [1.0, 1.5, 2.0],
        "reclaim_bars": [2, 4],
    },
}
MANAGE = Manage(flat_minute=22 * 60)
KEEP = ["n", "win%", "net>0%", "avg_win_r", "avg_loss_r", "exp_r", "pf", "max_dd_r", "trades/month"]


def expand(name: str, combo: dict) -> dict:
    p = dict(combo)
    if name == "range_breakout":
        p["range_start"], p["range_end"], p["trade_end"] = p.pop("window")
    if name == "sweep_reversal":
        p["win_start"], p["win_end"] = p.pop("win")
    return p


def run(name: str, bars, arr, costs) -> pd.DataFrame:
    grid = GRIDS[name]
    keys = list(grid)
    rows = []
    for vals in itertools.product(*grid.values()):
        combo = dict(zip(keys, vals))
        tr = simulate(arr, REGISTRY[name](bars, **expand(name, combo)), MANAGE, costs)
        row = {k: str(v) for k, v in combo.items()}
        for per, part in split_periods(tr).items():
            s = summary(part)
            row.update({f"{per}_{k}": s.get(k) for k in KEEP})
        rows.append(row)
        print(f"  {name} {combo} DEV exp {row.get('DEV_exp_r', float('nan')):.3f} VAL exp {row.get('VAL_exp_r', float('nan')):.3f}", flush=True)
    out = pd.DataFrame(rows).sort_values("DEV_exp_r", ascending=False)
    out.to_csv(f"research/output/grid_{name}.csv", index=False)
    return out


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(GRIDS) if which == "all" else [which]
    t0 = time.time()
    costs = Costs()
    bars = load_market(costs)
    arr = Arrays.from_frame(bars)
    for name in names:
        out = run(name, bars, arr, costs)
        cols = [c for c in out.columns if not c[:4] in ("DEV_", "VAL_")] + \
               [f"{p}_{k}" for p in ("DEV", "VAL") for k in ("n", "win%", "exp_r", "pf", "max_dd_r")]
        print(f"\n===== {name} (sorted by DEV exp_r)")
        print(out[cols].round(3).to_string(index=False))
    print(f"\ndone in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
