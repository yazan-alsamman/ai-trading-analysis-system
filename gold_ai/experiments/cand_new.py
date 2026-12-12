"""Round 4 of the candidate lab: strategies of other kinds, measured raw and against POOL16 (independence).
Run: python -m gold_ai.experiments.cand_new -> datasets/cand_lab/n_<name>.parquet, reports/cand_new.csv"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from . import cand_families2 as F
from .cand_lab import OUT, evaluate, load
from . import cand_families3 as G
from . import cand_families4 as H
from .cand_pool import POOL_EXIT, load_dip, load_pool
from .zones_build import KEY

EXITS = ["S1_T1_H60", "S1_T2_HEOD", "S2_T2_HEOD", "S2_T0_HEOD", "S2_TRAIL_HEOD", "S3_T0_HEOD",
         "Sstruct_T2_HEOD", "Sstruct_T0_HEOD"]


def main(round_: str = "r4") -> None:
    b = load()
    nd = b["tday"].nunique()
    pool = load_pool()
    days = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    pd_daily = pool.groupby(pd.to_datetime(pool["tday"]))["r"].sum().reindex(days, fill_value=0.0)
    dip = load_dip()
    dip_daily = dip.groupby(pd.to_datetime(dip["tday"]))["r"].sum().reindex(days, fill_value=0.0)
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
    r6 = {  # more pullback-within-trend ideas (H4 EMA50 slope) + two no-trend controls
        "vwap_dip_trend": lambda: F.vwap_dip_trend(b),
        "vwap_dip_notrend": lambda: F.vwap_dip_trend(b, use_trend=False),
        "zscore_dip_trend": lambda: F.zscore_dip_trend(b),
        "zscore_dip_notrend": lambda: F.zscore_dip_trend(b, use_trend=False),
        "drop_from_high_trend": lambda: F.drop_from_high_trend(b),
        "failed_break_trend": lambda: F.failed_break_trend(b),
        "down_streak_trend": lambda: F.down_streak_trend(b),
        "rsi2_m15_trend": lambda: F.rsi2_m15_trend(b),
    }
    r7 = {  # SMC / ICT ideas + composite multi-confirmation technical strategies
        "fvg_retest": lambda: G.fvg_retest(b),
        "fvg_retest_trend": lambda: G.fvg_retest(b, trend=True),
        "order_block": lambda: G.order_block(b),
        "order_block_trend": lambda: G.order_block(b, trend=True),
        "bos_retest": lambda: G.bos_retest(b),
        "sweep_mss": lambda: G.sweep_mss(b),
        "killzone_sweep": lambda: G.killzone_sweep(b),
        "composite_macd": lambda: G.composite_macd(b),
        "supertrend_adx": lambda: G.supertrend_adx(b),
    }
    r8 = {  # other sources: other markets, London fixings, spread shocks, self-switching rule
        "silver_gap": lambda: H.silver_gap(b, KEY),
        "spx_haven": lambda: H.haven_flow(b, KEY, "USSPX500", -1),
        "jpy_haven": lambda: H.haven_flow(b, KEY, "USDJPY", -1),
        "fix_pm_fade": lambda: H.london_fix(b, "15:00", fade=True),
        "fix_pm_follow": lambda: H.london_fix(b, "15:00", fade=False),
        "fix_am_fade": lambda: H.london_fix(b, "10:30", fade=True),
        "fix_am_follow": lambda: H.london_fix(b, "10:30", fade=False),
        "spread_shock": lambda: H.spread_shock(b),
        "autocorr_switch": lambda: H.autocorr_switch(b),
    }
    strategies = {"r4": r4, "r5": r5, "r6": r6, "r7": r7, "r8": r8}[round_]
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
                   "24-26": q[y >= 2024]["r"].mean(), "23+": q[y >= 2023]["r"].mean(), "yrs_pos": int((q.groupby(y)["r"].mean() > 0).sum()),
                   "buy": q[q["side"] > 0]["r"].mean(), "sell": q[q["side"] < 0]["r"].mean()}
            if ex == POOL_EXIT:
                dd = q.groupby(pd.to_datetime(q["tday"]))["r"].sum().reindex(days, fill_value=0.0)
                row["corr_pool_daily"] = dd.corr(pd_daily)
                row["corr_dip_daily"] = dd.corr(dip_daily)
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
