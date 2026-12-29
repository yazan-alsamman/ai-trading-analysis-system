"""
Pillar 4 (`P4_TrendDip`) — Multi-Day Clean Trend + Vol-Gated Intraday Dip (`E2_TrendDip_VG`).

MT5 6-year real-tick verified: `PF = 1.174`, `+$7,537`, 751 trades.
Pre-registered Hypothesis H2: Test adding ONE macro veto (`side * gold_intrinsic_r1d < -0.50`).
Keep the veto ONLY if it improves BOTH 2019-22 AND 2023-26 under BASE & STRESS!
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from apex.config import ApexCostConfig, BASE_COSTS
from apex.data import ApexMarketData
from apex.pillars import enforce_hard_stop_floor, filter_causal_engine_trades
from apex.simulator import EXIT_MODE_FIXED, simulate_signal_df
from src.live_system import _gen_e2_trend_dip_vg


def run_p4_trend_dip(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    use_macro_veto: bool = False,
    costs: ApexCostConfig = BASE_COSTS,
) -> pd.DataFrame:
    sig, sl, tp = _gen_e2_trend_dip_vg(
        feats["close"],
        feats["srv_mod"],
        feats["daily_atr14"],
        feats["ret_5d"],
        feats["d1_ema20_dist"],
        feats["trend_cons_10d"],
        feats["pos_in_60m"],
        feats["ret_30m"],
        feats["m15_closed"],
    )
    bi = np.flatnonzero(sig != 0).astype(np.int64)
    if len(bi) == 0:
        return pd.DataFrame()

    sd = sig[bi].astype(np.int8)
    if use_macro_veto:
        g1 = feats["gold_intrinsic_r1d"][bi]
        # Only drop when global intrinsic demand is strongly AGAINST the dip trade
        keep = (~np.isfinite(g1)) | ((sd.astype(np.float64) * g1) >= -0.50)
        bi = bi[keep]
        sd = sd[keep]
        if len(bi) == 0:
            return pd.DataFrame()

    sl_adj = enforce_hard_stop_floor(
        0.50 * feats["daily_atr14"][bi], feats["daily_atr14"][bi], feats["h1_atr24"][bi], feats["spread_pts"][bi],
        costs=BASE_COSTS, min_datr_mult=0.50, min_h1_mult=1.0,
    )
    tp_adj = sl_adj * 1.5

    sig_df = pd.DataFrame({
        "bar": bi,
        "side": sd,
        "sl_dist": sl_adj,
        "tp_dist": tp_adj,
        "exit_mode": np.full(len(bi), EXIT_MODE_FIXED, dtype=np.int8),
        "force_exit_s": np.zeros(len(bi), dtype=np.int64),
        "trail_trig_r": np.zeros(len(bi), dtype=np.float64),
        "trail_off_r": np.zeros(len(bi), dtype=np.float64),
        "pillar": "P4_TrendDip",
        "ny_day_id": feats["ny_day_id"][bi],
    })
    sim = simulate_signal_df(data, sig_df, costs=costs)
    return filter_causal_engine_trades(sim, max_concurrent=1, max_per_day=2, cooldown_min=30)
