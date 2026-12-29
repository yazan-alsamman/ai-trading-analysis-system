"""Central configuration & pre-registered governance rules for GOLD APEX v2."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(r"d:\t")
GOLD_PARQUET = ROOT_DIR / "data" / "gold_m1.parquet"
CROSS_DIR = ROOT_DIR / "data" / "cross"
APEX_REPORTS = ROOT_DIR / "reports" / "apex"

REQUIRED_CROSS_SYMBOLS: tuple[str, ...] = ("XAGUSD", "EURUSD", "USDJPY", "USDCAD", "USDCHF")

# Clean Dual-Regime Evaluation Windows (2016-2018 = ML warmup; 2019-2026-01 = full 6-pillar overlap)
OLD_START = "2019-01-01"
OLD_END = "2022-12-31"        # Quiet / Normal + COVID era
NEW_START = "2023-01-01"
NEW_END = "2026-01-09"        # High-Vol / Active / Full Cross-Asset overlap
EXT_END = "2026-11-05"        # Extended Gold-only check


@dataclass(frozen=True)
class ApexCostConfig:
    """Realistic FxPro Raw / ECN execution cost model (ALWAYS includes slippage!)."""
    point_value: float = 0.01
    contract_size: float = 100.0
    commission_per_lot_rt: float = 7.0    # $7.00 RT / lot = $0.07/oz
    slippage_per_side_usd: float = 0.05   # $0.05/oz per side = $0.10/oz RT
    spread_multiplier: float = 1.0
    min_spread_pts: float = 10.0

    @property
    def comm_oz(self) -> float:
        return self.commission_per_lot_rt / self.contract_size


@dataclass(frozen=True)
class ApexRiskConfig:
    """Account-level risk & portfolio governance constants."""
    initial_capital: float = 100_000.0
    risk_per_trade_pct: float = 0.005     # Flat 0.50% per trade
    max_daily_loss_pct: float = 0.030     # Hard -3.0% account-wide daily stop
    max_net_dir_risk_pct: float = 0.025   # Max 2.5% net open directional risk (<= 5 trades same side)
    max_cluster_legs: int = 2             # Max 2 legs in same-direction 30-min cluster
    cluster_window_min: int = 30
    max_trades_per_day_total: int = 6     # Hard portfolio daily trade cap
    max_cost_share_of_sl: float = 0.05    # Hard Stop Floor: cost <= 5% of 1R
    min_sl_datr: float = 0.35             # Hard Stop Floor: >= 0.35 * Daily ATR14
    min_sl_h1_atr: float = 1.00           # Hard Stop Floor: >= 1.00 * H1 ATR24
    flatten_server_min: int = 22 * 60 + 30    # 22:30 Athens server time normal EOD flatten
    friday_flatten_min: int = 21 * 60 + 45    # 21:45 Athens server time Friday early flatten
    holiday_flatten_min: int = 19 * 60 + 30   # 19:30 Athens server time US early-close holiday flatten
    pre_news_exit_min: int = 5                # Close 5 min before USD High-Impact release


BASE_COSTS = ApexCostConfig()
STRESS_COSTS = ApexCostConfig(
    commission_per_lot_rt=7.0,
    slippage_per_side_usd=0.10,           # $0.20/oz RT slippage
    spread_multiplier=1.5,
    min_spread_pts=15.0,
)
ZERO_COSTS = ApexCostConfig(
    commission_per_lot_rt=0.0,
    slippage_per_side_usd=0.0,
    spread_multiplier=0.0,
    min_spread_pts=0.0,
)
DEFAULT_RISK = ApexRiskConfig()

# US Market Early-Close Holidays (Month, Day) — Gold futures/CFDs thin out or close early!
# Covers Christmas Eve (Dec 24), New Year's Eve (Dec 31), Independence Day (Jul 3-4), Juneteenth (Jun 19)
US_EARLY_CLOSE_MD: set[tuple[int, int]] = {(12, 24), (12, 31), (7, 3), (7, 4), (6, 19)}
