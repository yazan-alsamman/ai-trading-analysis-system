"""POOL16 (owner, 2026-12-12: "keep the 16 families"): the first pooled candidate strategy.
16 entry families from the candidate lab (cand_families.py), one exit fixed for the pool: stop 2 ATR_H1, target 2R or end of day.
Raw: ~17 candidates a day over 22 NY hours, -0.027R per trade after costs (random -0.049). docs/CAND_LAB_RESULT.md.
Saved candidates: gold_ai/datasets/cand_lab/<family>.parquet (all exits; filter exit == POOL_EXIT).
"""
from __future__ import annotations

import pandas as pd

from .zones_build import DATASETS

LAB = DATASETS / "cand_lab"
POOL16 = ["orb_london", "orb_ny", "asia_break", "pd_sweep", "m15_impulse_follow", "m15_impulse_fade", "vwap_pullback",
          "lvl_pd", "lvl_d5", "lvl_pw", "lvl_asia", "lvl_r50", "lvl_pivot", "tsmom", "x_extreme_10d", "x_extreme_20d"]
POOL_EXIT = "S2_T2_HEOD"


def load_pool(exit_: str = POOL_EXIT) -> pd.DataFrame:
    parts = []
    for f in POOL16:
        e = pd.read_parquet(LAB / f"{f}.parquet")
        e = e[e["exit"] == exit_].copy()
        e["family"] = f
        parts.append(e)
    p = pd.concat(parts, ignore_index=True).sort_values("m")
    return p.drop_duplicates(["m", "side"]).reset_index(drop=True)


# DIP8 (2026-12-12): second pool, pullbacks WITHIN the H4 trend (round 4-6). Files n_<family>.parquet.
# Raw 39.8 a day over 22 hours, -0.029R (S2_T2_HEOD), buys = sells; daily correlation with POOL16 0.11.
DIP8 = ["rsi_dip_trend", "rsi_m5_30_h4", "failed_break_trend", "down_streak_trend", "rsi2_m15_trend",
        "zscore_dip_trend", "vwap_dip_trend", "drop_from_high_trend"]


def load_dip(exit_: str = POOL_EXIT) -> pd.DataFrame:
    parts = []
    for f in DIP8:
        e = pd.read_parquet(LAB / f"n_{f}.parquet")
        e = e[e["exit"] == exit_].copy()
        e["family"] = f
        parts.append(e)
    p = pd.concat(parts, ignore_index=True).sort_values("m")
    return p.drop_duplicates(["m", "side"]).reset_index(drop=True)


# X6 (2026-12-12): third pool, sources other than gold's candle shapes (round 8). Files n_<family>.parquet.
# Driver-market families (silver/S&P/USDJPY): data before 2023 has bad ticks (cleaned, still read with care).
X6 = ["silver_gap", "spx_haven", "jpy_haven", "fix_pm_follow", "fix_am_follow", "autocorr_switch"]


def load_named(names: list[str], exit_: str = POOL_EXIT) -> pd.DataFrame:
    parts = []
    for f in names:
        e = pd.read_parquet(LAB / f"n_{f}.parquet")
        e = e[e["exit"] == exit_].copy()
        e["family"] = f
        parts.append(e)
    p = pd.concat(parts, ignore_index=True).sort_values("m")
    return p.drop_duplicates(["m", "side"]).reset_index(drop=True)
