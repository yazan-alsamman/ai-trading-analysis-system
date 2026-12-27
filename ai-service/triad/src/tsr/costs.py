"""Trading cost model. MT5 bars are Bid prices, so the ask is bid + effective spread."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class CostModel:
    contract_size: float = 100.0          # units per 1.0 lot (gold: 100 oz)
    commission_per_lot_side: float = 3.5  # FxPro Raw+ (checked against the user's MT5 deal report)
    spread_mult: float = 1.0
    spread_add: float = 0.05              # MT5 bar spread is a per-minute minimum, so add a buffer
    min_spread: float = 0.08
    slip_market: float = 0.02             # market entries/exits
    slip_stop: float = 0.05               # stop-loss and stop-entry fills

    @property
    def commission_per_unit_side(self) -> float:
        return self.commission_per_lot_side / self.contract_size

    def effective_spread(self, spread: pd.Series | np.ndarray) -> np.ndarray:
        s = np.asarray(spread, dtype="float64") * self.spread_mult + self.spread_add
        return np.maximum(s, self.min_spread)


GOLD_FXPRO_RAW = CostModel()

# Silver (FxPro "SILVER", 5000 oz/lot). Commission per lot is not confirmed yet; $7/lot/side is a
# conservative placeholder (≈ $0.0014/oz/side, small next to the ~$0.03–0.04 spread).
# Buffers are set in ticks (0.001): +5 ticks spread, 1 tick market slip, 3 ticks stop slip.
SILVER_FXPRO = CostModel(contract_size=5000.0, commission_per_lot_side=7.0, spread_add=0.005,
                         min_spread=0.02, slip_market=0.001, slip_stop=0.003)

def fx_cost(pip: float) -> CostModel:
    """FX majors. The MT5 history spreads (EURUSD ≈ 1.4 pips) look like Standard-account spreads,
    which already include the broker's charge, so no separate commission is added.
    Buffers: +0.1 pip spread, 0.1 pip market slip, 0.3 pip stop slip."""
    return CostModel(contract_size=100_000.0, commission_per_lot_side=0.0, spread_add=0.1 * pip,
                     min_spread=0.5 * pip, slip_market=0.1 * pip, slip_stop=0.3 * pip)


INSTRUMENTS = {
    "XAUUSD": {"cost": GOLD_FXPRO_RAW, "round_step": 25.0},
    "XAGUSD": {"cost": SILVER_FXPRO, "round_step": 0.5},   # same ≈5.5× median H1 ATR ratio as gold's $25
    # FX round numbers: the 00 / 50 pip levels
    "EURUSD": {"cost": fx_cost(0.0001), "round_step": 0.0050},
    "GBPUSD": {"cost": fx_cost(0.0001), "round_step": 0.0050},
    "USDJPY": {"cost": fx_cost(0.01), "round_step": 0.50},
    "USDCAD": {"cost": fx_cost(0.0001), "round_step": 0.0050},
    "USDCHF": {"cost": fx_cost(0.0001), "round_step": 0.0050},
    # Nasdaq 100 CFD: spread-only (no commission). Price went ~4,700 → ~25,000, so fixed-point buffers would be
    # unfair across years: the spread is inflated 1.5× to cover buffer + slippage; round levels ≈1% of price.
    "NAS100": {"cost": CostModel(contract_size=1.0, commission_per_lot_side=0.0, spread_mult=1.5, spread_add=0.0,
                                 min_spread=0.0, slip_market=0.0, slip_stop=0.0), "round_step": "pct:0.01"},
    # Bitcoin: spread-only CFD (no commission assumed). Its price went from ~$400 to ~$100k, so fixed $
    # buffers make no sense: the spread is inflated by 1.5× to cover buffer + slippage, and round levels are ≈1% of price.
    "BTCUSD": {"cost": CostModel(contract_size=1.0, commission_per_lot_side=0.0, spread_mult=1.5, spread_add=0.0,
                                 min_spread=0.0, slip_market=0.0, slip_stop=0.0), "round_step": "pct:0.01"},
}
