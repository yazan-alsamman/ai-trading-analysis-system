"""Study 2: cost as a share of R, by year and hour, for $ stops and ATR-multiple stops.

cost_px = entry spread (Raw + 2 pts safety) + commission 0.07 (the round-trip friction of one trade)
R_px    = SL distance from fill + commission (engine definition)
share   = cost_px / R_px
recorded = each bar's own spread (2016-2023 levels);  profile = today's level (median Raw spread per
server hour, 2024-01..2025-06, the engine's 'profile' model) applied to DEV candidates.
Output: out/cost_share_*.csv
"""
import numpy as np
import pandas as pd

from common import OUT, candidates, dev_frame
from label import m5_close_positions  # noqa: F401

COMM = 0.07
SL_USD = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]
SL_ATR = [0.5, 0.75, 1, 1.5, 2]


def main():
    c = candidates()
    c = c[c.entry_ok].dropna(subset=["atr_m15_14"]).copy()
    prof = dev_frame("profile")["spread_px"].to_numpy()
    c["cost_rec"] = c["spread_px"] + COMM
    c["cost_now"] = prof[np.minimum(c["pos"].to_numpy() + 1, len(prof) - 1)] + COMM
    c["vu"] = np.sqrt(c["atr_m5_14"] * c["seas_h1_20"])

    # 1. levels by year
    y = c.groupby("year").agg(cost_rec_med=("cost_rec", "median"), cost_rec_p90=("cost_rec", lambda s: s.quantile(.9)),
                              cost_now_med=("cost_now", "median"), atr_m15_med=("atr_m15_14", "median"),
                              vu_med=("vu", "median"))
    for m in SL_ATR:
        y[f"share_{m}atr"] = (c["cost_rec"] / (m * c["atr_m15_14"] + COMM)).groupby(c["year"]).median()
    for d in SL_USD:
        y[f"share_${d}"] = (c["cost_rec"] / (d + COMM)).groupby(c["year"]).median()
    y.round(3).to_csv(OUT / "cost_share_year.csv")
    print("=== by year (recorded spread), median cost share of R\n", y.round(3).to_string())

    # 2. by hour: recorded DEV vs today's profile
    h = c.groupby("hour").agg(cost_rec=("cost_rec", "median"), cost_now=("cost_now", "median"),
                              atr_m15=("atr_m15_14", "median"))
    for d in (2, 3, 4, 5):
        h[f"rec_${d}"] = h["cost_rec"] / (d + COMM)
        h[f"now_${d}"] = h["cost_now"] / (d + COMM)
    for m in (0.5, 1.0):
        h[f"rec_{m}atr"] = (c["cost_rec"] / (m * c["atr_m15_14"] + COMM)).groupby(c["hour"]).median()
    h.round(3).to_csv(OUT / "cost_share_hour.csv")
    print("\n=== by hour (DEV, recorded vs today's profile)\n", h.round(3).to_string())

    # 3. floors: SL needed for cost share <= 5 / 7.5 / 10 %
    fl = []
    for name, col in (("2016-2023 recorded", "cost_rec"), ("today profile", "cost_now")):
        for q in (0.5, 0.9):
            cost = c[col].quantile(q)
            fl.append({"cost_level": name, "quantile": q, "cost_px": cost,
                       **{f"SL_for_{int(s*1000)/10}%": cost / s - COMM for s in (0.05, 0.075, 0.10)}})
    fl = pd.DataFrame(fl)
    fl.round(2).to_csv(OUT / "cost_floor.csv", index=False)
    print("\n=== SL ($) needed for cost share <= x\n", fl.round(2).to_string(index=False))

    # 4. how many generic candidates would a dynamic floor remove? floor = cost_rec / 0.08 - comm
    fr = []
    for m in SL_ATR:
        for mult_name, unit in (("atr_m15_14", c["atr_m15_14"]), ("vu", c["vu"])):
            d = m * unit
            for lim in (0.05, 0.08, 0.10):
                below = d < c["cost_rec"] / lim - COMM
                fr.append({"unit": mult_name, "m": m, "max_share": lim,
                           **below.groupby(c["year"]).mean().round(3).to_dict()})
    fr = pd.DataFrame(fr)
    fr.to_csv(OUT / "cost_floor_removed_by_year.csv", index=False)
    print("\n=== share of candidates whose SL is below the floor (recorded cost), by year\n",
          fr[fr.max_share == 0.08].to_string(index=False))


if __name__ == "__main__":
    main()
