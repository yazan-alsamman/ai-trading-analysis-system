"""Round 4 of the candidate lab: strategies of other kinds, measured raw and against POOL16 (independence).
Run: python -m gold_ai.experiments.cand_new -> datasets/cand_lab/n_<name>.parquet, reports/cand_new.csv"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from . import cand_families2 as F
from .cand_lab import OUT, evaluate, load
from .cand_pool import POOL_EXIT, load_pool
from .zones_build import KEY

EXITS = ["S1_T1_H60", "S1_T2_HEOD", "S2_T2_HEOD", "S2_T0_HEOD", "S2_TRAIL_HEOD", "S3_T0_HEOD"]


def main(round_: str = "r4") -> None:
    b = load()
    nd = b["tday"].nunique()
    pool = load_pool()
    days = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    pd_daily = pool.groupby(pd.to_datetime(pool["tday"]))["r"].sum().reindex(days, fill_value=0.0)
    t_ns = b.index.as_unit("ns").asi8
    pool_t = {s: np.sort(t_ns[pool.loc[pool["side"] == s, "m"].to_numpy()]) for s in (1, -1)}
    r4 = {
        "seasonal_hour": lambda: F.seasonal_hour(b),
        "ny_intraday_mom": lambda: F.ny_intraday_mom(b),
        "dxy_lead": lambda: F.dxy_lead(b, KEY),
        "bb_fade_m15": lambda: F.bb_fade_m15(b),
        "weekend_gap_fade": lambda: F.weekend_gap_fade(b),
        "h1_trend_pullback": lambda: F.h1_trend_pullback(b),
        "rsi_dip_trend": lambda: F.rsi_dip_trend(b),
    }
    r5 = {  # variants of the one r4 survivor (dip in trend) + a no-trend control
        "rsi_m5_20_h4": lambda: F.rsi_dip(b, "5min", 20, "4h"),
        "rsi_m5_30_h4": lambda: F.rsi_dip(b, "5min", 30, "4h"),
        "rsi_m15_25_h4": lambda: F.rsi_dip(b, "15min", 25, "4h"),
        "rsi_m5_25_h1": lambda: F.rsi_dip(b, "5min", 25, "1h"),
        "rsi_m5_25_d1": lambda: F.rsi_dip(b, "5min", 25, "1D"),
        "rsi_m5_25_notrend": lambda: F.rsi_dip(b, "5min", 25, None),
    }
    strategies = {"r4": r4, "r5": r5}[round_]
    rows = []
    for name, f in strategies.items():
        ev = evaluate(b, f())
        ev.to_parquet(OUT / f"n_{name}.parquet")
        for ex in EXITS:
            q = ev[ev["exit"] == ex]
            if not len(q):
                continue
            y = pd.to_datetime(q["tday"]).dt.year
            row = {"strategy": name, "exit": ex, "per_day": len(q) / nd, "R": q["r"].mean(), "gross": q["gross"].mean(),
                   "16-19": q[y <= 2019]["r"].mean(), "20-23": q[(y >= 2020) & (y <= 2023)]["r"].mean(),
                   "24-26": q[y >= 2024]["r"].mean(), "yrs_pos": int((q.groupby(y)["r"].mean() > 0).sum()),
                   "buy": q[q["side"] > 0]["r"].mean(), "sell": q[q["side"] < 0]["r"].mean()}
            if ex == POOL_EXIT:
                dd = q.groupby(pd.to_datetime(q["tday"]))["r"].sum().reindex(days, fill_value=0.0)
                row["corr_pool_daily"] = dd.corr(pd_daily)
                tt = t_ns[q["m"].to_numpy()]
                near = np.zeros(len(q), bool)
                for s in (1, -1):
                    msk = q["side"].to_numpy() == s
                    pt = pool_t[s]
                    k = np.searchsorted(pt, tt[msk])
                    lo = np.abs(tt[msk] - pt[np.clip(k - 1, 0, len(pt) - 1)])
                    hi = np.abs(pt[np.clip(k, 0, len(pt) - 1)] - tt[msk])
                    near[msk] = np.minimum(lo, hi) <= 15 * 60e9
                row["share_near_pool_15m"] = near.mean()
            rows.append(row)
        print(name, "done", flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / f"cand_new_{round_}.csv", index=False)
    pd.set_option("display.width", 250)
    print(R.round(3).to_string(index=False))


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else "r4")
