"""
Pillar 2 (`P2_GlobalMacro`) — Global Ex-USD Intrinsic Gold Demand (`CA1_GlobalGold`).

Pure cross-asset macroeconomic signal (`gold_intrinsic = XAU + USD_Basket`):
  - Enters once per active day at London Open (`09:00..09:15` Athens server time).
  - Weighted score `0.5 * gold_intrinsic_r1d + 0.25 * gold_intrinsic_r5d` >= +/-0.50.
  - SL = `0.60 * DATR` (with Hard Stop Floor), TP = `1.6 R`, EOD / Holiday / Friday flatten.
  - MT5 6-year real-tick verified: `PF = 1.209`, `+$6,156`!
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from apex.config import ApexCostConfig, BASE_COSTS
from apex.data import ApexMarketData
from apex.pillars import enforce_hard_stop_floor, filter_causal_engine_trades
from apex.simulator import EXIT_MODE_FIXED, simulate_signal_df
from src.engines.cross_asset_engines import _gen_ca1_intrinsic_session_ride


def run_p2_global_macro(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    costs: ApexCostConfig = BASE_COSTS,
) -> pd.DataFrame:
    sig, sl, tp = _gen_ca1_intrinsic_session_ride(
        feats["srv_day_id"],
        feats["srv_mod"],
        feats["daily_atr14"],
        feats["gold_intrinsic_r1d"],
        feats["gold_intrinsic_r5d"],
        9 * 60,
        0.50,
        0.0,
        3,
        0.60,
        1.6,
    )
    bi = np.flatnonzero(sig != 0).astype(np.int64)
    if len(bi) == 0:
        return pd.DataFrame()

    sl_adj = enforce_hard_stop_floor(
        sl[bi], feats["daily_atr14"][bi], feats["h1_atr24"][bi], feats["spread_pts"][bi],
        costs=BASE_COSTS, min_datr_mult=0.60, min_h1_mult=1.0,
    )
    tp_adj = sl_adj * 1.6

    sig_df = pd.DataFrame({
        "bar": bi,
        "side": sig[bi].astype(np.int8),
        "sl_dist": sl_adj,
        "tp_dist": tp_adj,
        "exit_mode": np.full(len(bi), EXIT_MODE_FIXED, dtype=np.int8),
        "force_exit_s": np.zeros(len(bi), dtype=np.int64),
        "trail_trig_r": np.zeros(len(bi), dtype=np.float64),
        "trail_off_r": np.zeros(len(bi), dtype=np.float64),
        "pillar": "P2_GlobalMacro",
        "ny_day_id": feats["ny_day_id"][bi],
    })
    sim = simulate_signal_df(data, sig_df, costs=costs)
    return filter_causal_engine_trades(sim, max_concurrent=1, max_per_day=1, cooldown_min=30)
