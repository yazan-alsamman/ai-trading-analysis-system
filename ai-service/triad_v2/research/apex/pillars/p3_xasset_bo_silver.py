"""
Pillar 3 (`P3_XAsset_BO_Silver`) — Cross-Asset Breakout & Beta-Adjusted Silver Lead-Lag.

Contains three orthogonal sub-engines:
  - `P3a_InstBO_L`:    MT5-verified Institutional Vol-Surge Upside Breakout (`PF 1.256`), M1-Close Trail (1.0R/0.75R)
  - `P3c_MacroConfBO`: MT5-verified Silver+USD Confirmed M15 Donchian Breakout (`PF 1.165`), EOD exit
  - `P3b_SilverGap` (Hypothesis H3): Strictly causal 5-day rolling beta-adjusted 30m Gold-vs-Silver
    residual dislocation (`|silver_gap_z30| >= 2.0`), tested in 3 pre-registered clean arms:
      Arm A: Raw `|z| >= 2.0`
      Arm B: Macro-aligned (`side * gold_intrinsic_r1d >= -0.25`)
      Arm C: Dedicated shallow purged walk-forward LightGBM classifier (`16` features, top 40%)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from apex.config import ApexCostConfig, BASE_COSTS, DEFAULT_RISK
from apex.data import ApexMarketData
from apex.ml_core import walk_forward_classify
from apex.pillars import enforce_hard_stop_floor, filter_causal_engine_trades
from apex.simulator import EXIT_MODE_FIXED, EXIT_MODE_TRAIL, simulate_signal_df
from src.engines.cross_asset_engines import _gen_ca6_macro_confirmed_bo
from src.live_system import _gen_e1a_inst_bo_long


def run_p3a_inst_bo(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    costs: ApexCostConfig = BASE_COSTS,
) -> pd.DataFrame:
    sig, sl, tp = _gen_e1a_inst_bo_long(
        feats["close"],
        feats["srv_mod"],
        feats["daily_atr14"],
        feats["m15_don_h20"],
        feats["choppiness_60m"],
        feats["vol_ratio_15_240"],
        feats["ret_5d"],
        feats["m15_closed"],
    )
    bi = np.flatnonzero(sig != 0).astype(np.int64)
    if len(bi) == 0:
        return pd.DataFrame()

    sl_adj = enforce_hard_stop_floor(
        sl[bi], feats["daily_atr14"][bi], feats["h1_atr24"][bi], feats["spread_pts"][bi],
        costs=BASE_COSTS, min_datr_mult=0.45, min_h1_mult=1.0,
    )
    sig_df = pd.DataFrame({
        "bar": bi,
        "side": sig[bi].astype(np.int8),
        "sl_dist": sl_adj,
        "tp_dist": np.zeros(len(bi), dtype=np.float64),
        "exit_mode": np.full(len(bi), EXIT_MODE_TRAIL, dtype=np.int8),
        "force_exit_s": np.zeros(len(bi), dtype=np.int64),
        "trail_trig_r": np.full(len(bi), 1.0, dtype=np.float64),
        "trail_off_r": np.full(len(bi), 0.75, dtype=np.float64),
        "pillar": "P3a_InstBO",
        "ny_day_id": feats["ny_day_id"][bi],
    })
    sim = simulate_signal_df(data, sig_df, costs=costs)
    return filter_causal_engine_trades(sim, max_concurrent=1, max_per_day=2, cooldown_min=30)


def run_p3c_macro_conf_bo(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    costs: ApexCostConfig = BASE_COSTS,
) -> pd.DataFrame:
    sig, sl, tp = _gen_ca6_macro_confirmed_bo(
        feats["close"],
        feats["srv_mod"],
        feats["daily_atr14"],
        feats["m15_don_h20"],
        feats["m15_don_l20"],
        feats["gold_intrinsic_r1d"],
        feats["gold_intrinsic_r5d"],
        feats["xagusd_r60"],
        feats["usd_syn_r60"],
        feats["m15_closed"],
        8 * 60 + 45,
        19 * 60,
        0.45,
        0.0,
    )
    bi = np.flatnonzero(sig != 0).astype(np.int64)
    if len(bi) == 0:
        return pd.DataFrame()

    sl_adj = enforce_hard_stop_floor(
        sl[bi], feats["daily_atr14"][bi], feats["h1_atr24"][bi], feats["spread_pts"][bi],
        costs=BASE_COSTS, min_datr_mult=0.45, min_h1_mult=1.0,
    )
    sig_df = pd.DataFrame({
        "bar": bi,
        "side": sig[bi].astype(np.int8),
        "sl_dist": sl_adj,
        "tp_dist": np.zeros(len(bi), dtype=np.float64),
        "exit_mode": np.full(len(bi), EXIT_MODE_FIXED, dtype=np.int8),
        "force_exit_s": np.zeros(len(bi), dtype=np.int64),
        "trail_trig_r": np.zeros(len(bi), dtype=np.float64),
        "trail_off_r": np.zeros(len(bi), dtype=np.float64),
        "pillar": "P3c_MacroConfBO",
        "ny_day_id": feats["ny_day_id"][bi],
    })
    sim = simulate_signal_df(data, sig_df, costs=costs)
    return filter_causal_engine_trades(sim, max_concurrent=1, max_per_day=2, cooldown_min=30)


SILVER_GAP_FEATS: list[str] = [
    "side", "hour", "dow", "mins", "abs_z30", "silver_beta",
    "vol_regime", "h1_vs_d1_atr", "day_move", "trend_h1", "trend_h4",
    "mom_60", "spread_rel", "ca_gold_int_1d", "ca_gold_int_5d", "ca_usd_against_60",
]


def generate_p3b_silver_gap_candidates(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    z_thr: float = 2.0,
    dedup_min: int = 30,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate strictly causal beta-adjusted Gold-vs-Silver 30m dislocation candidates + features."""
    z = feats["silver_gap_z30"]
    ny_mins = feats["ny_mins"]
    ok = (ny_mins >= 30) & (ny_mins < 21 * 60) & np.isfinite(z) & (np.abs(z) >= z_thr)
    raw_idx = np.flatnonzero(ok).astype(np.int64)
    if len(raw_idx) == 0:
        return pd.DataFrame(), pd.DataFrame()

    raw_side = (-np.sign(z[raw_idx])).astype(np.int8)
    utc_s = data.utc_s

    # Per-side causal 30-minute deduplication (exact match to BookV11 silver_gap)
    keep_idx = []
    keep_side = []
    last_s = {1: -10**18, -1: -10**18}
    gap_s = dedup_min * 60
    for k in range(len(raw_idx)):
        bi = int(raw_idx[k])
        sd = int(raw_side[k])
        t = int(utc_s[bi])
        if t - last_s[sd] >= gap_s:
            keep_idx.append(bi)
            keep_side.append(sd)
            last_s[sd] = t

    bi = np.asarray(keep_idx, dtype=np.int64)
    sd = np.asarray(keep_side, dtype=np.int8)
    s_f = sd.astype(np.float64)

    datr = feats["daily_atr14"][bi]
    h1_atr = feats["h1_atr24"][bi]
    d1_atr = feats["ny_d1_atr14"][bi]
    sp_pts = feats["spread_pts"][bi]

    sl_dist = enforce_hard_stop_floor(
        0.45 * datr, datr, h1_atr, sp_pts, costs=BASE_COSTS, min_datr_mult=0.45, min_h1_mult=1.25,
    )
    valid = np.isfinite(sl_dist) & np.isfinite(h1_atr) & np.isfinite(d1_atr) & (h1_atr > 1e-9) & (d1_atr > 1e-9)
    bi = bi[valid]; sd = sd[valid]; s_f = s_f[valid]; sl_dist = sl_dist[valid]

    nxt_news = feats["next_news_s"][bi]
    force_exit_s = np.where(nxt_news > 0, nxt_news - DEFAULT_RISK.pre_news_exit_min * 60, 0).astype(np.int64)

    sig_df = pd.DataFrame({
        "bar": bi,
        "side": sd,
        "sl_dist": sl_dist,
        "tp_dist": np.zeros(len(bi), dtype=np.float64),
        "exit_mode": np.full(len(bi), EXIT_MODE_FIXED, dtype=np.int8),
        "force_exit_s": force_exit_s,
        "trail_trig_r": np.zeros(len(bi), dtype=np.float64),
        "trail_off_r": np.zeros(len(bi), dtype=np.float64),
        "pillar": "P3b_SilverGap",
        "ny_day_id": feats["ny_day_id"][bi],
        "gold_int_1d_aligned": s_f * feats["gold_intrinsic_r1d"][bi],
    })

    c_i = feats["close"][bi]
    ah1 = feats["h1_atr24"][bi]
    ad1 = feats["ny_d1_atr14"][bi]
    X = pd.DataFrame({
        "side": s_f,
        "hour": ((data.utc_s[bi] // 3600) % 24).astype(np.float64),
        "dow": feats["dow"][bi].astype(np.float64),
        "mins": feats["ny_mins"][bi].astype(np.float64),
        "abs_z30": np.abs(feats["silver_gap_z30"][bi]),
        "silver_beta": feats["silver_beta"][bi],
        "vol_regime": feats["vol_regime"][bi],
        "h1_vs_d1_atr": ah1 / ad1,
        "day_move": s_f * (c_i - feats["ny_day_open"][bi]) / ad1,
        "trend_h1": s_f * (c_i - feats["h1_ema50"][bi]) / ah1,
        "trend_h4": s_f * (c_i - feats["h4_ema20"][bi]) / ad1,
        "mom_60": s_f * (c_i - feats["c_lag60"][bi]) / ah1,
        "spread_rel": feats["spread_rel_20d"][bi],
        "ca_gold_int_1d": s_f * feats["gold_intrinsic_r1d"][bi],
        "ca_gold_int_5d": s_f * feats["gold_intrinsic_r5d"][bi],
        "ca_usd_against_60": -s_f * feats["usd_syn_r60"][bi],
    })
    return sig_df, X


def run_p3b_silver_gap_arms(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    test_years: list[int],
):
    """Evaluate all 3 pre-registered H3 arms under BOTH BASE & STRESS in one ML pass."""
    from apex.config import STRESS_COSTS

    sig_df, X_all = generate_p3b_silver_gap_candidates(data, feats)
    sig_df["_rid"] = np.arange(len(sig_df), dtype=np.int64)
    sim_base = simulate_signal_df(data, sig_df, costs=BASE_COSTS)
    rids = sim_base["_rid"].to_numpy(dtype=np.int64)
    X_sim = X_all.iloc[rids].reset_index(drop=True)

    y_bin = (sim_base["r_net"].to_numpy(dtype=np.float64) > 0.0).astype(np.float64)
    raw_p, pct_p, models, init_bufs = walk_forward_classify(
        X_sim[SILVER_GAP_FEATS],
        y_bin,
        years=sim_base["year"].to_numpy(dtype=np.int32),
        day_ids=sim_base["ny_day_id"].to_numpy(dtype=np.int32),
        sides=sim_base["side"].to_numpy(dtype=np.int8),
        test_years=test_years,
        lgb_params={"num_leaves": 8, "max_depth": 3, "min_child_samples": 120, "reg_alpha": 3.0, "reg_lambda": 15.0},
        n_estimators=200,
        cal_buf_size=800,
        use_concurrency_weights=True,
    )

    sim_stress = simulate_signal_df(data, sig_df, costs=STRESS_COSTS).set_index("_rid").reindex(rids).reset_index()
    for df_e in (sim_base, sim_stress):
        df_e["p_raw"] = raw_p
        df_e["p_pct"] = pct_p

    out_b, out_s = {}, {}
    for key, src, dst in (("base", sim_base, out_b), ("stress", sim_stress, out_s)):
        oos = src[np.isin(src["year"].to_numpy(), test_years) & np.isfinite(src["r_net"])].reset_index(drop=True)
        dst["raw"] = filter_causal_engine_trades(oos, max_concurrent=1, max_per_day=3, cooldown_min=30)
        dst["macro"] = filter_causal_engine_trades(
            oos[oos["gold_int_1d_aligned"] >= -0.25].reset_index(drop=True),
            max_concurrent=1, max_per_day=3, cooldown_min=30,
        )
        dst["ai_top40"] = filter_causal_engine_trades(
            oos[oos["p_pct"] >= 0.60].reset_index(drop=True),
            max_concurrent=1, max_per_day=3, cooldown_min=30,
        )
    oos_b = sim_base[np.isin(sim_base["year"].to_numpy(), test_years) & np.isfinite(sim_base["r_net"])].reset_index(drop=True)
    return out_b, out_s, oos_b, models, init_bufs
