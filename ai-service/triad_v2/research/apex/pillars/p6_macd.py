"""
Pillar 6 (`P6_MACD_Comp`) — Multi-Confirmation M15 Momentum Pullback (`composite_macd`).

Clean-room rebuild of BookV11's `COMP` engine:
  - Completed M15 bar: EMA20 > EMA50, MACD(12,26,9) hist crosses <=0 to >0, RSI14 in (45, 65),
    close > NY day VWAP, H4 trend > 0 (exact mirror for sells: RSI in (35, 55)).
  - Stop = `max(1.5 * H1_ATR24, 0.40 * DATR, cost/0.05)`, TP = `2.0R` / EOD.
  - Pre-registered Hypothesis H5: Test Raw vs Vol-Gated (`DATR/close >= 100 bps`) vs
    Vol-Gated + Macro-Aligned (`side * gold_intrinsic_r1d >= 0.0`).
    Keep ONLY if cures 2019-22 negative bleed AND passes Dual-Regime + STRESS!
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from apex.config import ApexCostConfig, BASE_COSTS
from apex.data import ApexMarketData
from apex.pillars import enforce_hard_stop_floor, filter_causal_engine_trades
from apex.simulator import EXIT_MODE_FIXED, simulate_signal_df


def run_p6_macd_arms(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    costs: ApexCostConfig = BASE_COSTS,
) -> dict[str, pd.DataFrame]:
    m15_end = feats["m15_end_flag"]
    ny_mins = feats["ny_mins"]
    ok_win = m15_end & (ny_mins >= 30) & (ny_mins < 21 * 60)

    c = feats["close"]
    e20 = feats["m15_ema20"]
    e50 = feats["m15_ema50"]
    mh = feats["m15_macd_h"]
    mhp = feats["m15_macd_hp"]
    rsi = feats["m15_rsi14"]
    vw = feats["ny_day_vwap"]
    tr4 = feats["h4_trend"]

    with np.errstate(invalid="ignore"):
        buy = ok_win & (e20 > e50) & (mhp <= 0.0) & (mh > 0.0) & (rsi > 45.0) & (rsi < 65.0) & (c > vw) & (tr4 > 0)
        sell = ok_win & (e20 < e50) & (mhp >= 0.0) & (mh < 0.0) & (rsi > 35.0) & (rsi < 55.0) & (c < vw) & (tr4 < 0)

    bi_b = np.flatnonzero(buy).astype(np.int64)
    bi_s = np.flatnonzero(sell).astype(np.int64)
    bi = np.r_[bi_b, bi_s]
    sd = np.r_[np.ones(len(bi_b), dtype=np.int8), -np.ones(len(bi_s), dtype=np.int8)]
    order = np.argsort(bi)
    bi = bi[order]; sd = sd[order]

    if len(bi) == 0:
        return {"raw": pd.DataFrame(), "vol_gate": pd.DataFrame(), "vol_macro": pd.DataFrame()}

    datr = feats["daily_atr14"][bi]
    h1_atr = feats["h1_atr24"][bi]
    sp_pts = feats["spread_pts"][bi]
    sl_dist = enforce_hard_stop_floor(
        1.5 * h1_atr, datr, h1_atr, sp_pts, costs=BASE_COSTS, min_datr_mult=0.40, min_h1_mult=1.5,
    )
    valid = np.isfinite(sl_dist) & np.isfinite(datr) & np.isfinite(h1_atr) & (datr > 0.0) & (h1_atr > 0.0)
    bi = bi[valid]; sd = sd[valid]; sl_dist = sl_dist[valid]; datr = datr[valid]

    datr_bps = (datr / feats["close"][bi]) * 10000.0
    g1_aligned = sd.astype(np.float64) * feats["gold_intrinsic_r1d"][bi]

    sig_df = pd.DataFrame({
        "bar": bi,
        "side": sd,
        "sl_dist": sl_dist,
        "tp_dist": sl_dist * 2.0,
        "exit_mode": np.full(len(bi), EXIT_MODE_FIXED, dtype=np.int8),
        "force_exit_s": np.zeros(len(bi), dtype=np.int64),
        "trail_trig_r": np.zeros(len(bi), dtype=np.float64),
        "trail_off_r": np.zeros(len(bi), dtype=np.float64),
        "pillar": "P6_MACD",
        "ny_day_id": feats["ny_day_id"][bi],
        "datr_bps": datr_bps,
        "g1_aligned": g1_aligned,
    })

    sim = simulate_signal_df(data, sig_df, costs=costs)
    arm_raw = filter_causal_engine_trades(sim, max_concurrent=1, max_per_day=2, cooldown_min=30)
    arm_vg = filter_causal_engine_trades(
        sim[sim["datr_bps"] >= 100.0].reset_index(drop=True),
        max_concurrent=1, max_per_day=2, cooldown_min=30,
    )
    arm_vg_mac = filter_causal_engine_trades(
        sim[(sim["datr_bps"] >= 100.0) & (sim["g1_aligned"] >= 0.0)].reset_index(drop=True),
        max_concurrent=1, max_per_day=2, cooldown_min=30,
    )
    return {"raw": arm_raw, "vol_gate": arm_vg, "vol_macro": arm_vg_mac}
