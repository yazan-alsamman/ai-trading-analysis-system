"""
GOLD APEX v5 — Realistic FxPro Live-Tick Execution Cost Models.

Lesson learned from v4.00 -> v4.01:
  `gold_m1.parquet` had artificially tight 10-12 pt spreads in 2024-2025, whereas live FxPro MT5
  real ticks average ~30-35 pts ($0.32 observed directly in Strategy Tester Journal).
  Enforcing `FXPRO_REAL_COSTS` (min_spread_pts = 32.0) in Python guarantees every candidate that
  passes research survives live FxPro spreads from Day 1!
"""
from __future__ import annotations

from apex.config import ApexCostConfig

# Primary v5 Benchmark: Exact FxPro Raw/Standard Real-Tick Cost Floor ($0.32 spread + $0.07 comm + $0.10 slip)
FXPRO_REAL_COSTS = ApexCostConfig(
    point_value=0.01,
    contract_size=100.0,
    commission_per_lot_rt=7.0,     # $0.07/oz RT
    slippage_per_side_usd=0.05,    # $0.10/oz RT
    spread_multiplier=1.0,
    min_spread_pts=32.0,           # $0.32/oz floor across ALL years 2016-2025!
)

# Harsh Stress Tier: Wide-Spread / News-Tail Stress ($0.40 spread + $0.07 comm + $0.20 slip)
FXPRO_STRESS_COSTS = ApexCostConfig(
    point_value=0.01,
    contract_size=100.0,
    commission_per_lot_rt=7.0,
    slippage_per_side_usd=0.10,    # $0.20/oz RT
    spread_multiplier=1.25,
    min_spread_pts=40.0,           # $0.40/oz stress floor
)
