"""
Pillar 5 (`P5_Round50_AI`) — Psychological $50 Magnet Retouch + Structural 50% Partial-Exit + AI Filter.

Clean-room rebuild of BookV11's `$50` engine (negative correlation with `E2` & `CA1`!),
upgraded with:
  1. Hard Stop Floor (`max(1.25*H1_ATR24, 0.35*DATR, cost/0.05)`) so quiet 2019-22 spreads never eat 1R.
  2. Structural 50% Partial Target at next real level >= 1R (day H/L, PDH/PDL, next $50, VWAP, capped by causal 20-day room)
     + BE + costs + 1.0R causal trail on remaining 50%.
  3. Pre-registered Hypothesis H4: Test Raw `$50` vs Dedicated shallow purged walk-forward LightGBM
     (20 stationary + Cross-Asset features, selecting top 50% and top 40%).
     Keep ONLY if turns 2019-22 clearly positive (>= +0.05 R), PF_Stress >= 1.05 full 7yr, & Placebo p < 0.05!
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd
from numba import njit

from apex.config import ApexCostConfig, BASE_COSTS, DEFAULT_RISK
from apex.data import ApexMarketData
from apex.ml_core import walk_forward_classify
from apex.pillars import enforce_hard_stop_floor, filter_causal_engine_trades
from apex.simulator import EXIT_MODE_PARTIAL, simulate_signal_df


@njit(cache=True)
def _causal_r50_retouch_and_room(
    high_p: np.ndarray,
    low_p: np.ndarray,
    close_p: np.ndarray,
    h1_atr: np.ndarray,
    ny_day_id: np.ndarray,
    ny_mins: np.ndarray,
    step: float = 50.0,
    retouch_atr: float = 1.0,
):
    """
    Strictly causal scan for every $50 multiple cross (re-armed once price moves >= 1.0*H1_ATR away)
    AND causal 20-day rolling median daily range (strictly completed prior days!) for `room`.
    """
    n = len(close_p)
    out_bar = np.empty(n // 20 + 1024, dtype=np.int64)
    out_side = np.empty(n // 20 + 1024, dtype=np.int8)
    out_lvl = np.empty(n // 20 + 1024, dtype=np.float64)
    out_room = np.empty(n // 20 + 1024, dtype=np.float64)
    out_cnt = 0

    # Track up to 32 touched $50 levels in the current NY day (plenty even for $500+ moves!)
    lv_val = np.zeros(32, dtype=np.float64)
    lv_armed = np.zeros(32, dtype=np.int8)
    lv_n = 0

    # Track prior 20 completed NY-day ranges for causal median
    rng_ring = np.zeros(20, dtype=np.float64)
    rng_cnt = 0
    cur_d = -1
    d_hi = -1e18; d_lo = 1e18
    med20 = np.nan

    for i in range(1, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            if cur_d >= 0 and d_hi > d_lo:
                rng_ring[rng_cnt % 20] = d_hi - d_lo
                rng_cnt += 1
                if rng_cnt >= 10:
                    k = 20 if rng_cnt >= 20 else rng_cnt
                    tmp = np.sort(rng_ring[:k].copy())
                    med20 = 0.5 * (tmp[k // 2 - 1] + tmp[k // 2]) if (k % 2 == 0) else tmp[k // 2]
            cur_d = d
            d_hi = high_p[i]; d_lo = low_p[i]
            lv_n = 0
        else:
            if high_p[i] > d_hi: d_hi = high_p[i]
            if low_p[i] < d_lo: d_lo = low_p[i]

        a = h1_atr[i]
        c = close_p[i]
        if np.isnan(a) or a <= 0.0:
            continue

        # Re-arm any previously touched level once price moves >= retouch_atr * H1_ATR away
        for k in range(lv_n):
            if lv_armed[k] == 0 and abs(c - lv_val[k]) >= retouch_atr * a:
                lv_armed[k] = 1

        nm = int(ny_mins[i])
        if nm < 30 or nm >= 21 * 60:
            continue

        pc = close_p[i - 1]
        lu = math.floor(pc / step) * step + step
        ld = math.ceil(pc / step) * step - step

        up = (high_p[i] >= lu)
        dn = (low_p[i] <= ld) and (not up)
        if not (up or dn):
            continue

        L = lu if up else ld
        side = 1 if up else -1

        # Check if level L is new today or re-armed
        found = -1
        for k in range(lv_n):
            if abs(lv_val[k] - L) < 1e-4:
                found = k
                break

        fire = False
        if found < 0:
            if lv_n < 32:
                lv_val[lv_n] = L
                lv_armed[lv_n] = 0
                lv_n += 1
                fire = True
        elif lv_armed[found] == 1:
            lv_armed[found] = 0
            fire = True

        if fire:
            if out_cnt >= len(out_bar):
                break
            rem = (med20 - (d_hi - d_lo)) if not np.isnan(med20) else 0.0
            if rem < 0.0:
                rem = 0.0
            out_bar[out_cnt] = i
            out_side[out_cnt] = side
            out_lvl[out_cnt] = L
            out_room[out_cnt] = rem
            out_cnt += 1

    return out_bar[:out_cnt], out_side[:out_cnt], out_lvl[:out_cnt], out_room[:out_cnt]


R50_FEATS: list[str] = [
    "side", "hour", "dow", "mins", "vol_regime", "m1_vs_h1_atr", "h1_vs_d1_atr",
    "day_range_rel", "day_move", "trend_h1", "trend_h4", "slope_h4",
    "mom_15", "mom_60", "room_r", "tp1_r", "spread_rel", "tickvol_rel",
    "ca_gold_int_1d", "ca_gold_int_5d", "ca_xag_60", "ca_usd_against_60",
]


def generate_p5_r50_candidates(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    bi, sd, lvl, room = _causal_r50_retouch_and_room(
        feats["high"], feats["low"], feats["close"],
        feats["h1_atr24"], feats["ny_day_id"], feats["ny_mins"],
        step=50.0, retouch_atr=1.0,
    )
    if len(bi) == 0:
        return pd.DataFrame(), pd.DataFrame()

    s_f = sd.astype(np.float64)
    c_i = feats["close"][bi]
    ah1 = feats["h1_atr24"][bi]
    ad1 = feats["ny_d1_atr14"][bi]
    am1 = feats["atr_m1_14"][bi]
    sp_pts = feats["spread_pts"][bi]

    # Stop: max(1.25 * H1_ATR24, 0.35 * DATR, cost/0.05)
    sl_dist = enforce_hard_stop_floor(
        1.25 * ah1, ad1, ah1, sp_pts, costs=BASE_COSTS, min_datr_mult=0.35, min_h1_mult=1.25,
    )
    valid = np.isfinite(sl_dist) & np.isfinite(ah1) & np.isfinite(ad1) & (ah1 > 1e-9) & (ad1 > 1e-9)
    bi = bi[valid]; sd = sd[valid]; s_f = s_f[valid]; lvl = lvl[valid]; room = room[valid]
    sl_dist = sl_dist[valid]; c_i = c_i[valid]; ah1 = ah1[valid]; ad1 = ad1[valid]; am1 = am1[valid]

    # Structural TP1 target (exact causal mirror of exit_lab.py's `level` target, using bar m close c_i!):
    r50_up = np.ceil(c_i / 50.0) * 50.0
    r50_dn = np.floor(c_i / 50.0) * 50.0
    lv_mat = np.column_stack([
        np.where(sd > 0, feats["ny_day_high"][bi] - c_i, c_i - feats["ny_day_low"][bi]),
        np.where(sd > 0, feats["pdh"][bi] - c_i, c_i - feats["pdl"][bi]),
        np.where(sd > 0, r50_up - c_i, c_i - r50_dn),
        np.where(sd > 0, r50_up + 50.0 - c_i, c_i - (r50_dn - 50.0)),
        np.where(sd > 0, feats["ny_day_vwap"][bi] - c_i, c_i - feats["ny_day_vwap"][bi]),
    ])
    with np.errstate(invalid="ignore"):
        d_min = np.where(lv_mat >= sl_dist[:, None], lv_mat, np.inf).min(axis=1)
    d_min = np.where(np.isfinite(d_min), d_min, sl_dist * 3.0)
    tp1_dist = np.maximum(sl_dist, np.minimum(d_min, np.maximum(room, sl_dist)))

    nxt_news = feats["next_news_s"][bi]
    force_exit_s = np.where(nxt_news > 0, nxt_news - DEFAULT_RISK.pre_news_exit_min * 60, 0).astype(np.int64)

    sig_df = pd.DataFrame({
        "bar": bi,
        "side": sd,
        "sl_dist": sl_dist,
        "tp_dist": tp1_dist,
        "exit_mode": np.full(len(bi), EXIT_MODE_PARTIAL, dtype=np.int8),
        "force_exit_s": force_exit_s,
        "trail_trig_r": np.full(len(bi), 1.0, dtype=np.float64),
        "trail_off_r": np.full(len(bi), 1.0, dtype=np.float64),
        "pillar": "P5_Round50",
        "ny_day_id": feats["ny_day_id"][bi],
    })

    X = pd.DataFrame({
        "side": s_f,
        "hour": ((data.utc_s[bi] // 3600) % 24).astype(np.float64),
        "dow": feats["dow"][bi].astype(np.float64),
        "mins": feats["ny_mins"][bi].astype(np.float64),
        "vol_regime": feats["vol_regime"][bi],
        "m1_vs_h1_atr": am1 / ah1,
        "h1_vs_d1_atr": ah1 / ad1,
        "day_range_rel": (feats["ny_day_high"][bi] - feats["ny_day_low"][bi]) / ad1,
        "day_move": s_f * (c_i - feats["ny_day_open"][bi]) / ad1,
        "trend_h1": s_f * (c_i - feats["h1_ema50"][bi]) / ah1,
        "trend_h4": s_f * (c_i - feats["h4_ema20"][bi]) / ad1,
        "slope_h4": s_f * (feats["h4_ema20"][bi] - feats["h4_ema20_prev3"][bi]) / ah1,
        "mom_15": s_f * (c_i - feats["c_lag15"][bi]) / ah1,
        "mom_60": s_f * (c_i - feats["c_lag60"][bi]) / ah1,
        "room_r": room / sl_dist,
        "tp1_r": tp1_dist / sl_dist,
        "spread_rel": feats["spread_rel_20d"][bi],
        "tickvol_rel": feats["tickvol_rel60"][bi],
        "ca_gold_int_1d": s_f * feats["gold_intrinsic_r1d"][bi],
        "ca_gold_int_5d": s_f * feats["gold_intrinsic_r5d"][bi],
        "ca_xag_60": s_f * feats["xagusd_r60"][bi],
        "ca_usd_against_60": -s_f * feats["usd_syn_r60"][bi],
    })
    return sig_df, X


def run_p5_r50_arms(
    data: ApexMarketData,
    feats: dict[str, np.ndarray],
    test_years: list[int],
):
    """Evaluate Raw `$50` vs Dedicated Shallow Walk-Forward AI (top 50% & top 40%) under BOTH BASE & STRESS."""
    from apex.config import STRESS_COSTS

    sig_df, X_all = generate_p5_r50_candidates(data, feats)
    sig_df["_rid"] = np.arange(len(sig_df), dtype=np.int64)
    sim_base = simulate_signal_df(data, sig_df, costs=BASE_COSTS)
    rids = sim_base["_rid"].to_numpy(dtype=np.int64)
    X_sim = X_all.iloc[rids].reset_index(drop=True)

    y_bin = (sim_base["r_net"].to_numpy(dtype=np.float64) > 0.0).astype(np.float64)
    raw_p, pct_p, models, init_bufs = walk_forward_classify(
        X_sim[R50_FEATS],
        y_bin,
        years=sim_base["year"].to_numpy(dtype=np.int32),
        day_ids=sim_base["ny_day_id"].to_numpy(dtype=np.int32),
        sides=sim_base["side"].to_numpy(dtype=np.int8),
        test_years=test_years,
        lgb_params={"num_leaves": 8, "max_depth": 3, "min_child_samples": 120, "reg_alpha": 3.0, "reg_lambda": 15.0},
        n_estimators=200,
        cal_buf_size=600,
        use_concurrency_weights=True,
    )

    sim_stress = simulate_signal_df(data, sig_df, costs=STRESS_COSTS).set_index("_rid").reindex(rids).reset_index()
    for df_e in (sim_base, sim_stress):
        df_e["p_raw"] = raw_p
        df_e["p_pct"] = pct_p

    out_b, out_s = {}, {}
    for src, dst in ((sim_base, out_b), (sim_stress, out_s)):
        oos = src[np.isin(src["year"].to_numpy(), test_years) & np.isfinite(src["r_net"])].reset_index(drop=True)
        dst["raw"] = filter_causal_engine_trades(oos, max_concurrent=2, max_per_day=3, cooldown_min=15)
        dst["ai_top50"] = filter_causal_engine_trades(oos[oos["p_pct"] >= 0.50].reset_index(drop=True), max_concurrent=2, max_per_day=3, cooldown_min=15)
        dst["ai_top40"] = filter_causal_engine_trades(oos[oos["p_pct"] >= 0.60].reset_index(drop=True), max_concurrent=2, max_per_day=3, cooldown_min=15)
    oos_b = sim_base[np.isin(sim_base["year"].to_numpy(), test_years) & np.isfinite(sim_base["r_net"])].reset_index(drop=True)
    return out_b, out_s, oos_b, models, init_bufs
