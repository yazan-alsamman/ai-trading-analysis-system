"""Economic test: do out-of-sample predictions make money after costs?

Usage: python research/ml/econ_test.py
For each target/model, trade only when |p - 0.5| >= threshold:
  y_1 / y_4 / y_16 : market entry at the next M1 bar, exit after 15 / 60 / 240 minutes,
                     protective stop at 0.3 x daily ATR, no target
  y_bar            : stop and target both at 0.15 x daily ATR (the label's barrier), max 240 minutes
Thresholds are fixed numbers (not fitted on the test data). Uses the engine with
Raw recorded costs. Reads research/output/ml_oos.parquet.
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "research"))
os.chdir(ROOT)
from engine.config import LEGACY_VAL, PERIODS, Costs  # noqa: E402
from engine.data import Arrays, load_market  # noqa: E402
from engine.metrics import summary  # noqa: E402
from engine.sim import Manage, simulate  # noqa: E402

pd.set_option("display.width", 220)
HOLD = {"y_1": 15, "y_4": 60, "y_16": 240, "y_bar": 240}
THRESH = [0.0, 0.01, 0.02, 0.04]
MODELS = ["lr", "lgb", "xgb", "lgb_shuffled"]


def signals(o: pd.DataFrame, bars: pd.DataFrame, target: str, model: str, th: float) -> pd.DataFrame:
    p = o[f"p_{model}"].to_numpy()
    take = np.abs(p - 0.5) >= th
    take &= (p != 0.5)
    o = o[take]
    side = np.where(o[f"p_{model}"] > 0.5, 1, -1)
    pos = o["pos"].to_numpy()
    close = bars["close"].to_numpy()[pos]
    atr = bars["atr_d"].to_numpy()[pos]
    if target == "y_bar":
        sl, tp = close - side * 0.15 * atr, close + side * 0.15 * atr
    else:
        sl, tp = close - side * 0.3 * atr, np.full(len(pos), np.nan)
    return pd.DataFrame({"bar": pos, "side": side, "kind": "market", "price": np.nan, "sl": sl, "tp": tp,
                         "expiry": 1, "atr": atr, "tag": f"{target}_{model}", "grade": 1.0})


def main() -> None:
    oos = pd.read_parquet("research/output/ml_oos.parquet")
    costs = Costs()
    bars = load_market(costs, end=LEGACY_VAL[1])
    arr = Arrays.from_frame(bars)
    rows = []
    for target in HOLD:
        part = oos[oos["target"] == target]
        man = Manage(max_bars=HOLD[target])
        for model in MODELS:
            for th in THRESH:
                tr = simulate(arr, signals(part, bars, target, model, th), man, costs)
                if tr.empty:
                    continue
                for per, mask in (("DEV18-23", tr["entry_time"] < LEGACY_VAL[0]),
                                  ("VAL", tr["entry_time"] >= LEGACY_VAL[0])):
                    s = summary(tr[mask])
                    rows.append({"target": target, "model": model, "thresh": th, "period": per,
                                 **{k: s.get(k) for k in ("n", "win%", "exp_r", "pf", "total_r")}})
        print(f"{target} done", flush=True)
    res = pd.DataFrame(rows)
    res.to_csv("research/output/ml_econ.csv", index=False)
    t = res.pivot_table(index=["target", "model", "thresh"], columns="period", values=["n", "win%", "exp_r", "pf"])
    print(t.round(3).to_string())


if __name__ == "__main__":
    main()
