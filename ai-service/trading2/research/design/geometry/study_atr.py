"""Study 1: which volatility basis makes outcomes comparable across years and hours?

For every generic candidate (M5 close, trading hours, DEV) and each causal scaler X:
  ratio = forward 60-min bid range / X
  - sd_log     : std of log(ratio)                 (lower = X predicts the coming movement better)
  - year_spread: max/min of the yearly median ratio (1.00 = perfectly comparable across 2016-2023)
  - hour_spread: max/min of the hourly median ratio (1.00 = comparable across sessions)
Then the labeling-relevant check: with SL = TP = 0.5 x (X scaled to the typical 60-min range),
H = 60 bars, zero costs, how stable are the time-out share and mean |R| per year and hour?
Output: out/atr_basis.csv, out/atr_basis_yearly.csv, out/atr_timeout_stability.csv
"""
import numpy as np
import pandas as pd

from common import OUT, candidates, dev_frame
from engine.config import Costs
from label import Market, label_grid

SCALERS = ["atr_m5_14", "atr_m5_48", "atr_m15_14", "atr_m15_48", "atr_h1_14", "atr_h1_24", "atr_d20",
           "seas_h1_20", "blend_m15_seas"]


def main():
    c = candidates()
    c = c[c.entry_ok].dropna(subset=SCALERS + ["fwd_rng60"]).reset_index(drop=True)
    rows, yearly = [], []
    for s in SCALERS:
        ratio = c["fwd_rng60"] / c[s]
        lr = np.log(ratio)
        ym = ratio.groupby(c["year"]).median()
        hm = ratio.groupby(c["hour"]).median()
        # also within the best window 15-18 vs the rest
        rows.append({"scaler": s, "median_ratio": ratio.median(), "sd_log": lr.std(),
                     "year_spread": ym.max() / ym.min(), "year_cv": ym.std() / ym.mean(),
                     "hour_spread": hm.max() / hm.min(), "hour_cv": hm.std() / hm.mean(),
                     "corr_log": np.corrcoef(np.log(c[s]), np.log(c["fwd_rng60"]))[0, 1]})
        yearly.append(pd.concat([ym.rename(s)], axis=1))
    res = pd.DataFrame(rows).sort_values("sd_log")
    res.to_csv(OUT / "atr_basis.csv", index=False)
    yr = pd.concat(yearly, axis=1)
    hr = pd.concat([(c["fwd_rng60"] / c[s]).groupby(c["hour"]).median().rename(s) for s in SCALERS], axis=1)
    (yr / yr.mean()).round(3).to_csv(OUT / "atr_basis_yearly.csv")
    (hr / hr.mean()).round(3).to_csv(OUT / "atr_basis_hourly.csv")
    print(res.round(3).to_string(index=False))
    print("\nyearly median ratio / mean:\n", (yr / yr.mean()).round(2).to_string())
    print("\nhourly median ratio / mean:\n", (hr / hr.mean()).round(2).to_string())

    # labeling stability: time-out share and P(TP first) by year / hour, zero cost
    df = dev_frame("zero")
    costs = Costs(spread_model="zero")
    mkt = Market.from_frame(df, costs)
    del df
    out = []
    for s in SCALERS:
        k = (c["fwd_rng60"] / c[s]).median()
        unit = 0.5 * k * c[s].to_numpy()                 # half the typical 60-min range
        pos = np.r_[c["pos"].to_numpy(), c["pos"].to_numpy()]
        side = np.r_[np.ones(len(c), int), -np.ones(len(c), int)]
        grp = np.r_[c["year"] * 100 + c["hour"], c["year"] * 100 + c["hour"]]
        g = label_grid(mkt, pos, side, np.r_[unit, unit], costs, [1.0], [1.0], [60], group=grp)
        g["year"], g["hour"] = g["group"] // 100, g["group"] % 100
        by_y = g.groupby("year")[["n", "n_to", "n_tp"]].sum()
        by_h = g.groupby("hour")[["n", "n_to", "n_tp"]].sum()
        toy, toh = by_y.n_to / by_y.n, by_h.n_to / by_h.n
        out.append({"scaler": s, "timeout_all": g.n_to.sum() / g.n.sum(),
                    "timeout_year_min": toy.min(), "timeout_year_max": toy.max(),
                    "timeout_hour_min": toh.min(), "timeout_hour_max": toh.max(),
                    "timeout_hour_sd": toh.std(), "timeout_year_sd": toy.std(),
                    "bars_mean": g.sum_bars.sum() / g.n.sum()})
        print(s, "done", flush=True)
    st = pd.DataFrame(out).sort_values("timeout_hour_sd")
    st.to_csv(OUT / "atr_timeout_stability.csv", index=False)
    print(st.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
