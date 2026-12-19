"""Fixed settings of the backtest engine. Values come from docs/SPEC.md and
research/DATA_NOTES.md; change them there first, then here."""
from dataclasses import dataclass

import pandas as pd

POINT = 0.01            # price step of GOLD
CONTRACT = 100.0        # ounces per lot
LOT_STEP = 0.01
SERVER_TZ = "Europe/Athens"   # broker clock: UTC+2 winter / UTC+3 summer (EU DST)

# Data periods (split approved by the user on 2026-12-06).
# DEV    = old regime (lower volatility, about 2x relative cost): reported, not required to pass.
# RECENT = current regime, the research window (walk-forward, monthly retrain).
# HOLDOUT stays locked until a system is frozen: opened once, never used to tune.
# The real clean test is forward demo data after the freeze.
PERIODS = {
    "DEV": (pd.Timestamp("2016-01-08"), pd.Timestamp("2023-12-31 23:59")),
    "RECENT": (pd.Timestamp("2024-01-01"), pd.Timestamp("2026-06-30 23:59")),
    "HOLDOUT": (pd.Timestamp("2026-07-01"), pd.Timestamp("2026-11-05 23:59")),
}
# Earlier split, kept only so the round-1 ML scripts reproduce their published numbers.
LEGACY_VAL = (pd.Timestamp("2024-01-01"), pd.Timestamp("2025-06-30 23:59"))

# No new entries at these server minutes-of-day: [start, end) wraps midnight.
FORBIDDEN_ENTRY = (23 * 60, 1 * 60)


@dataclass
class Costs:
    commission_lot_rt: float = 7.0   # USD per lot, entry + exit (3.5 per side)
    safety_pts: float = 2.0          # added to every bar's Raw spread
    slippage_pts: float = 0.0        # adverse, on market entries and stop exits
    max_spread_pts: float = 60.0     # no entry if bar spread (with safety) is above
    # recorded: each bar's own Raw spread (2016-2023 spreads were ~2x today's)
    # profile:  today's cost level on every year = median Raw spread per server hour of 2024-01..2025-06
    # zero:     no spread and no commission (gross edge, diagnostics only)
    spread_model: str = "recorded"

    @property
    def comm_px(self) -> float:      # commission in price units per ounce
        return 0.0 if self.spread_model == "zero" else self.commission_lot_rt / CONTRACT

    @property
    def slip_px(self) -> float:
        return self.slippage_pts * POINT


# News windows (minutes before, minutes after) from research/PHASE_A_FINDINGS.md
NEWS_WINDOWS = {
    "Nonfarm Payrolls": (15, 75),
    "CPI m/m": (15, 50), "CPI y/y": (15, 50), "Core CPI m/m": (15, 50), "CPI": (15, 50),
    "Core CPI n.s.a. m/m": (15, 50),
    "Fed Interest Rate Decision": (30, 150),
    "FOMC Press Conference": (5, 120),
}
NEWS_A = set(NEWS_WINDOWS)
NEWS_B = {
    "Retail Sales m/m", "Core Retail Sales m/m", "PPI m/m", "GDP q/q", "GDP Sales q/q",
    "ISM Manufacturing PMI", "ISM Manufacturing Prices Paid", "ISM Non-Manufacturing PMI",
    "ISM Non-Manufacturing Prices Paid", "ADP Nonfarm Employment Change", "Initial Jobless Claims",
    "Philadelphia Fed Manufacturing Index", "Core PCE Price Index m/m", "Core PCE Price Index y/y",
    "Durable Goods Orders m/m", "Fed Chair Powell Speech", "Fed Chair Powell Testimony",
    "Fed Chair Yellen Speech", "Fed Chair Yellen Testimony",
}
NEWS_B_WINDOW = (5, 20)
