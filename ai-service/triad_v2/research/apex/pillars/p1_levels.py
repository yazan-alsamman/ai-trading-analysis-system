"""
Pillar 1 (`P1_Levels_AI`) — Structural Level-Break Engine + Dedicated Walk-Forward LightGBM.

Clean-room rebuild of TRIAD's `#1` engine (`T_LEVELS`, 0.73 tr/day, +0.241 R/tr, PF 1.485,
balanced Long & Short across BOTH 2019-22 and 2023-26!), upgraded with:
  1. Strictly causal `side='left'` rolling OOS quantile buffer (fixes legacy `ref` & `side='right'` leaks).
  2. Concurrency sample weighting + 3-day purge gap + Model Health Guard.
  3. Pre-registered Hypothesis H1: Test Gold-only (24 stationary features) vs +5 Cross-Asset
     stationary features (`gold_intrinsic_r1d/r5d`, `xagusd_r60`, `usd_syn_r60`, `silver_gap_z30`).
     Keep Cross-Asset features ONLY if they improve BOTH 2019-22 AND 2023-26 under BASE & STRESS!
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from apex.config import ApexCostConfig, BASE_COSTS, DEFAULT_RISK
from apex.data import ApexMarketData
from apex.ml_core import walk_forward_classify
from apex.pillars import enforce_hard_stop_floor, filter_causal_engine_trades
from apex.simulator import EXIT_MODE_FIXED, simulate_signal_df

LEVEL_GROUPS: tuple[tuple[str, int, tuple[str, str]], ...] = (
    ("PD", 0, ("pdh", "pdl")),
    ("PW", 1, ("pwh", "pwl")),
    ("ASIA", 2, ("ash", "asl")),
    ("H4", 3, ("h4h", "h4l")),
    ("ROUND", 4, ("rnd25_up", "rnd25_dn")),
)
ALL_LEVEL_COLS: tuple[str, ...] = (
    "pdh", "pdl", "pwh", "pwl", "ash", "asl", "h4h", "h4l", "rnd25_up", "rnd25_dn",
)

GOLD_FEATURE_COLS: list[str] = [
    "group", "side", "hour", "dow", "mins", "vol_regime",
    "m1_vs_h1_atr", "h1_vs_d1_atr", "day_range_rel", "day_move", "prev_day_ret",
    "trend_h1", "trend_h4", "slope_h4", "break_strength", "break_body",
    "tickvol_rel", "spread_rel", "breaks_before",
    "mom_15", "mom_60", "mom_240", "pos_in_prev_day", "room",
]

XASSET_FEATURE_COLS: list[str] = [
    "ca_gold_int_1d", "ca_gold_int_5d", "ca_xag_60", "ca_usd_against_60", "ca_silver_gap",
]


def generate_p1_candidates(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    costs: ApexCostConfig = BASE_COSTS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Generate all first close-through level break events + their 29 strictly causal features
    (24 Gold-only + 5 Cross-Asset). Returns (sig_df, X_all_df) aligned row-for-row.
    """
    c = feats["close"]
    c_prev = np.r_[np.nan, c[:-1]]
    ny_mins = feats["ny_mins"]
    ny_day = feats["ny_day_id"]
    ok_win = (ny_mins >= 30) & (ny_mins < 22 * 60)

    parts = []
    for gname, gcode, cols in LEVEL_GROUPS:
        for col in cols:
            L = feats[col]
            with np.errstate(invalid="ignore"):
                b_up = ok_win & (c_prev < L) & (c > L)
                b_dn = ok_win & (c_prev > L) & (c < L)
            for side_v, mask in ((1, b_up), (-1, b_dn)):
                idx = np.flatnonzero(mask)
                idx = idx[idx > 0]
                if len(idx) > 0:
                    parts.append(pd.DataFrame({
                        "bar": idx.astype(np.int64),
                        "side": np.full(len(idx), side_v, dtype=np.int8),
                        "group": np.full(len(idx), gcode, dtype=np.int8),
                        "level_col": col,
                        "level": L[idx],
                        "ny_day_id": ny_day[idx],
                    }))

    ev = pd.concat(parts, ignore_index=True)
    ev["lvl_key"] = np.round(ev["level"], 4)
    ev = ev.sort_values(["bar", "group", "side"]).drop_duplicates(
        ["ny_day_id", "level_col", "side", "lvl_key"], keep="first"
    ).reset_index(drop=True)
    # Strictly causal count of earlier level breaks on the same NY trading day
    ev["breaks_before"] = ev.groupby("ny_day_id").cumcount().astype(np.float64)

    bi = ev["bar"].to_numpy(dtype=np.int64)
    sd = ev["side"].to_numpy(dtype=np.int8)
    s_f = sd.astype(np.float64)

    h1_atr = feats["h1_atr24"][bi]
    d1_atr = feats["ny_d1_atr14"][bi]
    m1_atr = feats["atr_m1_14"][bi]
    sp_pts = feats["spread_pts"][bi]

    # Stop: Hard Stop Floor max(1.5 * H1_ATR24, 0.35 * DATR, cost / 0.05) -> prevents quiet-hour wick-outs!
    raw_sl = 1.5 * h1_atr
    sl_dist = enforce_hard_stop_floor(raw_sl, d1_atr, h1_atr, sp_pts, costs=BASE_COSTS, min_datr_mult=0.35, min_h1_mult=1.5)

    valid = np.isfinite(sl_dist) & np.isfinite(h1_atr) & np.isfinite(d1_atr) & (h1_atr > 1e-9) & (d1_atr > 1e-9)
    ev = ev.loc[valid].reset_index(drop=True)
    bi = ev["bar"].to_numpy(dtype=np.int64)
    sd = ev["side"].to_numpy(dtype=np.int8)
    s_f = sd.astype(np.float64)
    sl_dist = sl_dist[valid]

    # Pre-news -5m forced exit timestamp (UTC seconds)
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
        "pillar": "P1_Levels",
        "ny_day_id": ev["ny_day_id"].to_numpy(dtype=np.int32),
        "group": ev["group"].to_numpy(dtype=np.int8),
        "level_col": ev["level_col"].to_numpy(),
    })

    # Build 24 Gold-only + 5 Cross-Asset strictly causal features at signal bar close
    c_i = feats["close"][bi]
    o_i = feats["open"][bi]
    h_i = feats["high"][bi]
    l_i = feats["low"][bi]
    ah1 = feats["h1_atr24"][bi]
    am1 = feats["atr_m1_14"][bi]
    ad1 = feats["ny_d1_atr14"][bi]
    utc_hr = ((data.utc_s[bi] // 3600) % 24).astype(np.float64)

    pdh_i = feats["pdh"][bi]; pdl_i = feats["pdl"][bi]
    pos_pd = (c_i - pdl_i) / np.maximum(pdh_i - pdl_i, 1e-9)

    lv_mat = np.column_stack([feats[col][bi] for col in ALL_LEVEL_COLS])
    ahead = (lv_mat - c_i[:, None]) * s_f[:, None]
    ahead[~(ahead > 0.0)] = np.inf
    room = np.minimum(ahead.min(axis=1) / ah1, 5.0)

    X = pd.DataFrame({
        "group": ev["group"].to_numpy(dtype=np.float64),
        "side": s_f,
        "hour": utc_hr,
        "dow": feats["dow"][bi].astype(np.float64),
        "mins": feats["ny_mins"][bi].astype(np.float64),
        "vol_regime": feats["vol_regime"][bi],
        "m1_vs_h1_atr": am1 / ah1,
        "h1_vs_d1_atr": ah1 / ad1,
        "day_range_rel": (feats["ny_day_high"][bi] - feats["ny_day_low"][bi]) / ad1,
        "day_move": s_f * (c_i - feats["ny_day_open"][bi]) / ad1,
        "prev_day_ret": s_f * feats["ny_prev_ret"][bi] / ad1,
        "trend_h1": s_f * (c_i - feats["h1_ema50"][bi]) / ah1,
        "trend_h4": s_f * (c_i - feats["h4_ema20"][bi]) / ad1,
        "slope_h4": s_f * (feats["h4_ema20"][bi] - feats["h4_ema20_prev3"][bi]) / ah1,
        "break_strength": s_f * (c_i - ev["level"].to_numpy()) / np.maximum(am1, 1e-9),
        "break_body": s_f * (c_i - o_i) / np.maximum(h_i - l_i, 1e-9),
        "tickvol_rel": feats["tickvol_rel60"][bi],
        "spread_rel": feats["spread_rel_20d"][bi],
        "breaks_before": ev["breaks_before"].to_numpy(dtype=np.float64),
        "mom_15": s_f * (c_i - feats["c_lag15"][bi]) / ah1,
        "mom_60": s_f * (c_i - feats["c_lag60"][bi]) / ah1,
        "mom_240": s_f * (c_i - feats["c_lag240"][bi]) / ah1,
        "pos_in_prev_day": np.where(s_f > 0.0, pos_pd, 1.0 - pos_pd),
        "room": room,
        # H1: 5 stationary Cross-Asset features (signed so '+' always favours the trade!)
        "ca_gold_int_1d": s_f * feats["gold_intrinsic_r1d"][bi],
        "ca_gold_int_5d": s_f * feats["gold_intrinsic_r5d"][bi],
        "ca_xag_60": s_f * feats["xagusd_r60"][bi],
        "ca_usd_against_60": -s_f * feats["usd_syn_r60"][bi],
        "ca_silver_gap": -s_f * feats["silver_gap_z30"][bi],
    })
    return sig_df, X


def run_p1_walkforward(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    test_years: list[int],
    use_xasset: bool = False,
    q_cut: float = 0.95,
    max_concurrent: int = 3,
):
    """
    Full purged expanding walk-forward evaluation for Pillar 1 under BOTH BASE & STRESS costs.
    Returns (sel_base, sel_stress, cands_base, models, init_buffers, feature_cols).
    """
    from apex.config import STRESS_COSTS

    sig_df, X_all = generate_p1_candidates(data, feats, costs=BASE_COSTS)
    sig_df["_rid"] = np.arange(len(sig_df), dtype=np.int64)
    sim_base = simulate_signal_df(data, sig_df, costs=BASE_COSTS)
    rids = sim_base["_rid"].to_numpy(dtype=np.int64)
    X_sim = X_all.iloc[rids].reset_index(drop=True)

    fcols = GOLD_FEATURE_COLS + (XASSET_FEATURE_COLS if use_xasset else [])
    y_bin = (sim_base["r_net"].to_numpy(dtype=np.float64) > 0.0).astype(np.float64)

    raw_p, pct_p, models, init_bufs = walk_forward_classify(
        X_sim[fcols],
        y_bin,
        years=sim_base["year"].to_numpy(dtype=np.int32),
        day_ids=sim_base["ny_day_id"].to_numpy(dtype=np.int32),
        sides=sim_base["side"].to_numpy(dtype=np.int8),
        test_years=test_years,
        lgb_params={
            "learning_rate": 0.02,
            "num_leaves": 15,
            "max_depth": 4,
            "min_child_samples": 250,
            "subsample": 0.8,
            "subsample_freq": 1,
            "colsample_bytree": 0.7,
            "reg_alpha": 2.0,
            "reg_lambda": 10.0,
        },
        n_estimators=350,
        cal_buf_size=2000,
        use_concurrency_weights=True,
    )

    sim_stress = simulate_signal_df(data, sig_df, costs=STRESS_COSTS).set_index("_rid").reindex(rids).reset_index()
    for df_e in (sim_base, sim_stress):
        df_e["p_raw"] = raw_p
        df_e["p_pct"] = pct_p

    oos_b = sim_base[np.isin(sim_base["year"].to_numpy(), test_years) & np.isfinite(sim_base["p_pct"]) & np.isfinite(sim_base["r_net"])].reset_index(drop=True)
    oos_s = sim_stress[np.isin(sim_stress["year"].to_numpy(), test_years) & np.isfinite(sim_stress["p_pct"]) & np.isfinite(sim_stress["r_net"])].reset_index(drop=True)

    sel_base = filter_causal_engine_trades(oos_b[oos_b["p_pct"] >= q_cut].reset_index(drop=True), max_concurrent=max_concurrent, max_per_day=6, cooldown_min=0)
    sel_stress = filter_causal_engine_trades(oos_s[oos_s["p_pct"] >= q_cut].reset_index(drop=True), max_concurrent=max_concurrent, max_per_day=6, cooldown_min=0)
    return sel_base, sel_stress, oos_b, models, init_bufs, fcols
