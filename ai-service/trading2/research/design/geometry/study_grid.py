"""Study 3: R:R grid on the generic (random-like) baseline: every M5 close in trading hours on DEV,
both sides, market entry at the next M1 open. SL = m x ATR(M15,14), TP = q x SL (from the fill),
max holding h minutes. Aggregated by (year, hour, floor flag).
floor flag = 1 if SL >= cost/0.08 - comm (cost share <= 8%), cost of the run's own model
(profile floor for the zero-cost run).
Usage: python study_grid.py <recorded|profile|zero> [unit]   unit: atr_m15_14 (default) | vu
Output: out/grid_<model>_<unit>.parquet
"""
import sys
import time

import numpy as np
import pandas as pd

from common import OUT, candidates, dev_frame
from engine.config import Costs
from label import Market, label_grid

M = [0.5, 0.75, 1.0, 1.5, 2.0]
Q = [0.5, 0.75, 1.0, 1.5, 2.0]
H = [60, 120, 240]


def main(model, unit="atr_m15_14"):
    t0 = time.time()
    costs = Costs(spread_model=model)
    df = dev_frame(model)
    mkt = Market.from_frame(df, costs)
    prof = dev_frame("profile")["spread_px"].to_numpy() if model == "zero" else df["spread_px"].to_numpy()
    del df
    c = candidates()
    c = c[c.entry_ok].reset_index(drop=True)
    if unit == "vu":
        c["vu"] = np.sqrt(c["atr_m5_14"] * c["seas_h1_20"])
    c = c.dropna(subset=[unit]).reset_index(drop=True)
    cost = prof[c["pos"].to_numpy() + 1] + 0.07
    pos = np.r_[c["pos"], c["pos"]]
    side = np.r_[np.ones(len(c), int), -np.ones(len(c), int)]
    a = np.r_[c[unit], c[unit]]
    base = np.r_[c["year"] * 10000 + c["hour"] * 10, c["year"] * 10000 + c["hour"] * 10]
    cost2 = np.r_[cost, cost]
    out = []
    for m in M:
        flag = (m * a >= cost2 / 0.08 - 0.07).astype(int)
        g = label_grid(mkt, pos, side, a, costs, [m], Q, H, group=base + flag, chunk=10000)
        out.append(g)
        print(model, unit, "m", m, f"{time.time() - t0:.0f}s", flush=True)
    g = pd.concat(out, ignore_index=True)
    g["year"], g["hour"], g["floor_ok"] = g.group // 10000, (g.group // 10) % 1000, g.group % 10
    g.to_parquet(OUT / f"grid_{model}_{unit}.parquet")


if __name__ == "__main__":
    main(*sys.argv[1:])
