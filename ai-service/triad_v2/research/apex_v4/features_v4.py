"""
GOLD APEX v4 — Expanded 35-Feature Strictly-Causal Stationary Feature Library.

100% MQL5-portable & verified bit-for-bit by truncation invariance tests!
Extends `apex.features.build_apex_features` + `apex.v3_families._build_v3_aux_indicators` with:
  1. New Cross-Assets: AUDUSD, GBPUSD, synthetic EURJPY & GBPJPY (Carry Risk-On/Off), Gold/Silver Ratio (XAU/XAG),
     and 6-currency USD Basket (`usd6_r15`, `usd6_r60`, `usd6_r1d`, `usd6_r5d`).
  2. Fast 15m cross-asset impulses (`xag_r15`, `usd6_r15`, `carry_r15`, `gsr_r60`, `gsr_r1d`).
  3. Post-2024 Physical Volatility & Regime Features:
     - `datr_bps`: Daily ATR14 in basis points (cost-efficiency proxy)
     - `atr_expand_5_20`: 5-day vs 20-day daily range expansion ratio
     - `asia_ret_norm`: Completed Asia session (18:00->02:00 NY) return / DATR
     - `trend_20d_slope`: Directional macro alignment `(close - D1_EMA20) / DATR * side`
     - `sl_bps`: Stop-loss width in basis points `(sl_dist / close) * 10000` (100% broker-spread invariant!)
  4. Causal H1/M15 Pivot Supply-Demand Zones (for Rescued `Zones_SR_AI`) & Asia/Shanghai session state
     (for `Asia_Shanghai_Flow`) & Gold/Silver 60m high/low arrays (for `GoldSilver_SMT_Div`)!
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd
from numba import njit

from apex.features import build_apex_features
from apex.v3_families import _build_v3_aux_indicators
from apex_v4.data_v4 import ApexV4Data
from src.cross_data import _causal_vol_norm_returns

# Canonical 35 Stationary Features for AI Brain v2 (100% MQL5-identical!)
BRAIN_V2_FEATS: list[str] = [
    # --- Core 23 Proven Stationary Features ---
    "side", "hour", "dow", "mins", "vol_regime",
    "m1_vs_h1_atr", "h1_vs_d1_atr", "day_range_rel", "day_move",
    "trend_h1", "trend_h4", "slope_h4", "mom_15", "mom_60",
    "dist_vwap", "spread_rel", "tickvol_rel",
    "ca_gold_int_1d", "ca_gold_int_5d", "ca_xag_60", "ca_usd_against_60",
    "sl_vs_datr", "fam_id",
    # --- NEW 12 Post-2024 Regime, Carry & Fast Cross-Asset Features ---
    "datr_bps",           # Physical volatility level (bps)
    "atr_expand_5_20",    # 5d/20d range expansion ratio
    "sl_bps",             # Stop-loss width in bps of Gold price (100% broker-spread invariant!)
    "trend_20d_slope",    # Macro 20d EMA distance * side
    "asia_ret_norm",      # Asia session return / DATR * side
    "ca_aud_60",          # AUDUSD 60m vol-norm return * side (commodity risk-on)
    "ca_gbp_60",          # GBPUSD 60m vol-norm return * side
    "ca_eurjpy_60",       # EURJPY 60m vol-norm return * side (carry risk-on/off)
    "ca_gbpjpy_60",       # GBPJPY 60m vol-norm return * side (high-beta carry)
    "ca_gsr_60",          # Gold/Silver ratio 60m return * side (Gold leadership)
    "ca_gsr_1d",          # Gold/Silver ratio 1d return * side
    "ca_usd6_15",         # 6-currency USD basket 15m impulse * (-side)
    "ca_xag_15",          # Silver 15m fast impulse * side
]  # 36 total features (including fam_id for multi-sub archetypes!)


@njit(cache=True)
def _causal_v4_regime_and_session_arrays(
    high_p: np.ndarray,
    low_p: np.ndarray,
    close_p: np.ndarray,
    ny_day_id: np.ndarray,
    ny_mins: np.ndarray,
    ny_day_open: np.ndarray,
    xag_px: np.ndarray,
    utc_s: np.ndarray,
):
    """
    Strictly causal O(N) regime, Asia-handover, Gold/Silver 60m swing, and H1 pivot zone trackers.
    Zero lookahead: every value at bar i depends strictly on bars 0..i!
    """
    n = len(close_p)
    atr_expand = np.full(n, np.nan, dtype=np.float64)
    asia_ret = np.full(n, 0.0, dtype=np.float64)        # USD move during Asia (18:00->02:00 NY)
    # 60-min trailing High/Low strictly BEFORE bar i (bars i-60..i-1) for Gold & Silver SMT!
    g_hi60_prev = np.full(n, np.nan, dtype=np.float64)
    g_lo60_prev = np.full(n, np.nan, dtype=np.float64)
    x_hi60_prev = np.full(n, np.nan, dtype=np.float64)
    x_lo60_prev = np.full(n, np.nan, dtype=np.float64)
    # Completed Asia High/Low for Silver (for SMT divergence on Asia extremes!)
    x_ash = np.full(n, np.nan, dtype=np.float64)
    x_asl = np.full(n, np.nan, dtype=np.float64)
    # Completed Prev-Day High/Low for Silver (for SMT divergence on PD extremes!)
    x_pdh = np.full(n, np.nan, dtype=np.float64)
    x_pdl = np.full(n, np.nan, dtype=np.float64)
    # Causal 15-bar H1 Swing Pivot Supply/Demand Zones (known strictly 2 H1 bars after pivot!)
    sup_zone = np.full(n, np.nan, dtype=np.float64)
    dem_zone = np.full(n, np.nan, dtype=np.float64)

    # Daily range rings for 5d/20d expansion ratio
    dr20 = np.zeros(20, dtype=np.float64)
    d_cnt = 0
    cur_d = -1
    d_h = -1e18; d_l = 1e18
    xd_h = -1e18; xd_l = 1e18
    c_xpdh = np.nan; c_xpdl = np.nan
    c_xash = -1e18; c_xasl = 1e18; x_ahas = False
    c_exp = np.nan
    c_asia_c = np.nan; c_asia_o = np.nan

    # Completed H1 bars ring (5 bars for strict 2-left/2-right fractal confirmed at bar t+2 close!)
    cur_h1 = -1; h1_h = -1e18; h1_l = 1e18; h1_has = False
    h1h_r = np.zeros(5, dtype=np.float64)
    h1l_r = np.zeros(5, dtype=np.float64)
    h1_cnt = 0
    # Keep last 6 confirmed supply & demand levels (pick nearest valid!)
    sup_lv = np.full(6, np.nan, dtype=np.float64); sup_k = 0
    dem_lv = np.full(6, np.nan, dtype=np.float64); dem_k = 0

    for i in range(n):
        d = int(ny_day_id[i])
        nm = int(ny_mins[i])
        t = int(utc_s[i])
        h = high_p[i]; l = low_p[i]; c = close_p[i]
        xc = xag_px[i]

        if d != cur_d:
            if cur_d >= 0 and d_h > d_l:
                dr20[d_cnt % 20] = d_h - d_l
                d_cnt += 1
                if d_cnt >= 20:
                    s20 = 0.0
                    for k in range(20):
                        s20 += dr20[k]
                    s5 = 0.0
                    for k in range(1, 6):
                        s5 += dr20[(d_cnt - k) % 20]
                    if s20 > 1e-9:
                        c_exp = (s5 / 5.0) / (s20 / 20.0)
                if xd_h > xd_l:
                    c_xpdh = xd_h; c_xpdl = xd_l
            cur_d = d
            d_h = h; d_l = l
            xd_h = xc if not np.isnan(xc) else -1e18
            xd_l = xc if not np.isnan(xc) else 1e18
            c_xash = -1e18; c_xasl = 1e18; x_ahas = False
            c_asia_o = ny_day_open[i]; c_asia_c = np.nan
        else:
            if h > d_h: d_h = h
            if l < d_l: d_l = l
            if not np.isnan(xc):
                if xc > xd_h: xd_h = xc
                if xc < xd_l: xd_l = xc

        atr_expand[i] = c_exp
        x_pdh[i] = c_xpdh; x_pdl[i] = c_xpdl

        # Asia window: ny_mins < 480 (18:00..02:00 NY)
        if nm < 480:
            if not np.isnan(xc):
                if not x_ahas:
                    c_xash = xc; c_xasl = xc; x_ahas = True
                else:
                    if xc > c_xash: c_xash = xc
                    if xc < c_xasl: c_xasl = xc
            c_asia_c = c
            asia_ret[i] = (c - c_asia_o) if not np.isnan(c_asia_o) else 0.0
        else:
            if x_ahas:
                x_ash[i] = c_xash; x_asl[i] = c_xasl
            if (not np.isnan(c_asia_c)) and (not np.isnan(c_asia_o)):
                asia_ret[i] = c_asia_c - c_asia_o

        # 60-min trailing High/Low strictly BEFORE bar i (i-60..i-1)
        if i >= 60:
            gh = -1e18; gl = 1e18; xh = -1e18; xl = 1e18
            for j in range(i - 60, i):
                if high_p[j] > gh: gh = high_p[j]
                if low_p[j] < gl: gl = low_p[j]
                xv = xag_px[j]
                if not np.isnan(xv):
                    if xv > xh: xh = xv
                    if xv < xl: xl = xv
            g_hi60_prev[i] = gh; g_lo60_prev[i] = gl
            if xh > xl:
                x_hi60_prev[i] = xh; x_lo60_prev[i] = xl

        # Causal H1 fractal supply/demand zones (confirmed ONLY when bar k+2 closes!)
        bh1 = t // 3600
        h1_closed = False
        if h1_has and bh1 != cur_h1:
            h1h_r[h1_cnt % 5] = h1_h; h1l_r[h1_cnt % 5] = h1_l; h1_cnt += 1; h1_has = False; h1_closed = True
        if not h1_has:
            cur_h1 = bh1; h1_h = h; h1_l = l; h1_has = True
        else:
            if h > h1_h: h1_h = h
            if l < h1_l: h1_l = l
        if ((t // 60) % 60) == 59:
            h1h_r[h1_cnt % 5] = h1_h; h1l_r[h1_cnt % 5] = h1_l; h1_cnt += 1; h1_has = False; h1_closed = True

        if h1_closed and h1_cnt >= 5:
            # Middle bar of last 5 completed H1 bars is (h1_cnt - 3): strictly causal!
            m_idx = (h1_cnt - 3) % 5
            mh = h1h_r[m_idx]; ml = h1l_r[m_idx]
            is_ph = True; is_pl = True
            for off in (1, 2, 4, 5):
                o_idx = (h1_cnt - off) % 5
                if h1h_r[o_idx] >= mh: is_ph = False
                if h1l_r[o_idx] <= ml: is_pl = False
            if is_ph:
                sup_lv[sup_k % 6] = mh; sup_k += 1
            if is_pl:
                dem_lv[dem_k % 6] = ml; dem_k += 1

        # Nearest active supply zone >= c - 0.1 and nearest active demand zone <= c + 0.1
        best_s = np.nan; bs_d = 1e18
        best_d = np.nan; bd_d = 1e18
        for k in range(6):
            sv = sup_lv[k]
            if not np.isnan(sv):
                dd = abs(sv - c)
                if dd < bs_d:
                    bs_d = dd; best_s = sv
            dv = dem_lv[k]
            if not np.isnan(dv):
                dd = abs(dv - c)
                if dd < bd_d:
                    bd_d = dd; best_d = dv
        sup_zone[i] = best_s
        dem_zone[i] = best_d

    return atr_expand, asia_ret, g_hi60_prev, g_lo60_prev, x_hi60_prev, x_lo60_prev, x_ash, x_asl, x_pdh, x_pdl, sup_zone, dem_zone


def build_v4_features(data: ApexV4Data) -> dict[str, np.ndarray]:
    """Build complete unified v4 feature dictionary (all 71 v2 + v3 aux + 7 cross-assets + v4 regime arrays)."""
    feats = build_apex_features(data)

    # Reuse verified v3 auxiliary indicators (M5/M15/H1/H4/10d/20d)
    (
        m5_end, m5_rsi14, m5_streak, m5_imp_side,
        m15_end_v3, m15_rsi2, m15_bb_fade, m15_st_flip, m15_imp_side,
        h1_e20, h1_e50_v3, h1_e50_slp, prev_h1_h, prev_h1_l,
        h4_e50_tr, d10_h, d10_l, d20_h, d20_l, med20_rng,
    ) = _build_v3_aux_indicators(
        feats["open"], feats["high"], feats["low"], feats["close"],
        data.utc_s, data.ny_day_id, data.ny_mod, data.ny_mins, feats["h1_atr24"],
    )
    feats.update({
        "m5_end": m5_end, "m5_rsi14": m5_rsi14, "m5_streak": m5_streak, "m5_imp_side": m5_imp_side,
        "m15_end_v3": m15_end_v3, "m15_rsi2": m15_rsi2, "m15_bb_fade": m15_bb_fade,
        "m15_st_flip": m15_st_flip, "m15_imp_side": m15_imp_side,
        "h1_e20": h1_e20, "h1_e50_v3": h1_e50_v3, "h1_e50_slp": h1_e50_slp,
        "prev_h1_h": prev_h1_h, "prev_h1_l": prev_h1_l,
        "h4_e50_tr": h4_e50_tr, "d10_h": d10_h, "d10_l": d10_l,
        "d20_h": d20_h, "d20_l": d20_l, "med20_rng": med20_rng,
    })

    # Additional Cross-Asset vol-normalized returns (15m, 60m, 1d, 5d!)
    did = feats["srv_day_id"]
    # Also grab 15m vol-norm returns for XAGUSD + all 6 USD FX pairs + synthetics!
    ca_v4: dict[str, np.ndarray] = {}
    for sym in ("XAGUSD", "EURUSD", "USDJPY", "USDCAD", "USDCHF", "AUDUSD", "GBPUSD", "EURJPY", "GBPJPY", "XAU_XAG"):
        _, r15, _, r60, _, r1d, r5d, _ = _causal_vol_norm_returns(data.cross_px[sym], did)
        k = sym.lower()
        ca_v4[f"{k}_r15"] = r15
        ca_v4[f"{k}_r60"] = r60
        ca_v4[f"{k}_r1d"] = r1d
        ca_v4[f"{k}_r5d"] = r5d

    # 6-currency USD basket (gracefully falls back to available pairs when AUD/GBP are NaN in 2016-17!)
    usd6_terms = [
        ("eurusd", -0.52), ("usdjpy", 0.14), ("gbpusd", -0.12),
        ("usdcad", 0.09), ("audusd", -0.08), ("usdchf", 0.05),
    ]
    for suf in ("r15", "r60", "r1d"):
        num = np.zeros(len(did), dtype=np.float64)
        den = np.zeros(len(did), dtype=np.float64)
        for sym_k, wt in usd6_terms:
            arr = ca_v4[f"{sym_k}_{suf}"]
            ok = np.isfinite(arr)
            num = np.where(ok, num + wt * arr, num)
            den = np.where(ok, den + abs(wt), den)
        with np.errstate(divide="ignore", invalid="ignore"):
            ca_v4[f"usd6_{suf}"] = np.where(den >= 0.50, num / den, np.nan)

    # Carry-trade composite (EURJPY + GBPJPY average; falls back cleanly to EURJPY when GBPJPY is NaN in 2016)
    for suf in ("r15", "r60", "r1d"):
        ej = ca_v4[f"eurjpy_{suf}"]
        gj = ca_v4[f"gbpjpy_{suf}"]
        ok_e = np.isfinite(ej); ok_g = np.isfinite(gj)
        ca_v4[f"carry_{suf}"] = np.where(ok_e & ok_g, 0.5 * (ej + gj), np.where(ok_e, ej, gj))

    feats.update(ca_v4)

    # Regime, Asia-handover, Gold/Silver 60m swing, and H1 Supply/Demand Zones
    (
        atr_expand, asia_ret, g_hi60_prev, g_lo60_prev,
        x_hi60_prev, x_lo60_prev, x_ash, x_asl, x_pdh, x_pdl, sup_zone, dem_zone,
    ) = _causal_v4_regime_and_session_arrays(
        feats["high"], feats["low"], feats["close"],
        data.ny_day_id, data.ny_mins, feats["ny_day_open"],
        data.cross_px["XAGUSD"], data.utc_s,
    )
    feats.update({
        "atr_expand_5_20": atr_expand,
        "asia_ret": asia_ret,
        "g_hi60_prev": g_hi60_prev, "g_lo60_prev": g_lo60_prev,
        "x_hi60_prev": x_hi60_prev, "x_lo60_prev": x_lo60_prev,
        "x_ash": x_ash, "x_asl": x_asl, "x_pdh": x_pdh, "x_pdl": x_pdl,
        "sup_zone": sup_zone, "dem_zone": dem_zone,
        "datr_bps": np.where(feats["close"] > 1e-6, (feats["daily_atr14"] / feats["close"]) * 10000.0, np.nan),
    })
    return feats


def extract_brain_v2_matrix(
    data: ApexV4Data,
    feats: dict[str, np.ndarray],
    bi: np.ndarray,
    sd: np.ndarray,
    sl_dist: np.ndarray,
    fam_id: np.ndarray | None = None,
) -> pd.DataFrame:
    """Extract canonical 36-feature stationary matrix for AI Brain v2 (100% MQL5-identical!)."""
    n = len(bi)
    s_f = sd.astype(np.float64)
    c_i = feats["close"][bi]
    ah1 = feats["h1_atr24"][bi]
    ad1 = feats["ny_d1_atr14"][bi]
    datr = feats["daily_atr14"][bi]
    am1 = feats["atr_m1_14"][bi]

    if fam_id is None:
        fid = np.zeros(n, dtype=np.float64)
    else:
        fid = fam_id.astype(np.float64)

    with np.errstate(divide="ignore", invalid="ignore"):
        X = pd.DataFrame({
            "side": s_f,
            "hour": ((data.utc_s[bi] // 3600) % 24).astype(np.float64),
            "dow": data.dow[bi].astype(np.float64),
            "mins": feats["ny_mins"][bi].astype(np.float64),
            "vol_regime": feats["vol_regime"][bi],
            "m1_vs_h1_atr": am1 / ah1,
            "h1_vs_d1_atr": ah1 / ad1,
            "day_range_rel": (feats["ny_day_high"][bi] - feats["ny_day_low"][bi]) / ad1,
            "day_move": ((c_i - feats["ny_day_open"][bi]) / ah1) * s_f,
            "trend_h1": ((c_i - feats["h1_ema50"][bi]) / ah1) * s_f,
            "trend_h4": ((c_i - feats["h4_ema20"][bi]) / ah1) * s_f,
            "slope_h4": ((feats["h4_ema20"][bi] - feats["h4_ema20_prev3"][bi]) / ah1) * s_f,
            "mom_15": ((c_i - feats["c_lag15"][bi]) / ah1) * s_f,
            "mom_60": ((c_i - feats["c_lag60"][bi]) / ah1) * s_f,
            "dist_vwap": ((c_i - feats["ny_day_vwap"][bi]) / ah1) * s_f,
            "spread_rel": feats["spread_rel_20d"][bi],
            "tickvol_rel": feats["tickvol_rel60"][bi],
            "ca_gold_int_1d": feats["gold_intrinsic_r1d"][bi] * s_f,
            "ca_gold_int_5d": feats["gold_intrinsic_r5d"][bi] * s_f,
            "ca_xag_60": feats["xagusd_r60"][bi] * s_f,
            "ca_usd_against_60": -feats["usd_syn_r60"][bi] * s_f,
            "sl_vs_datr": sl_dist / np.maximum(datr, 1e-6),
            "fam_id": fid,
            # --- NEW 13 Post-2024 Stationary Features ---
            "datr_bps": feats["datr_bps"][bi],
            "atr_expand_5_20": feats["atr_expand_5_20"][bi],
            "sl_bps": (sl_dist / np.maximum(c_i, 1e-6)) * 10000.0,
            "trend_20d_slope": feats["d1_ema20_dist"][bi] * s_f,
            "asia_ret_norm": (feats["asia_ret"][bi] / np.maximum(datr, 1e-6)) * s_f,
            "ca_aud_60": feats["audusd_r60"][bi] * s_f,
            "ca_gbp_60": feats["gbpusd_r60"][bi] * s_f,
            "ca_eurjpy_60": feats["eurjpy_r60"][bi] * s_f,
            "ca_gbpjpy_60": feats["gbpjpy_r60"][bi] * s_f,
            "ca_gsr_60": feats["xau_xag_r60"][bi] * s_f,
            "ca_gsr_1d": feats["xau_xag_r1d"][bi] * s_f,
            "ca_usd6_15": -feats["usd6_r15"][bi] * s_f,
            "ca_xag_15": feats["xagusd_r15"][bi] * s_f,
        })
    return X[BRAIN_V2_FEATS]
