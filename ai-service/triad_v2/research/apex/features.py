"""
Layer 1 — Unified Strictly-Causal Feature Library for GOLD APEX v2 (Numba-accelerated).

Every single array at bar index i depends STRICTLY on bars 0..i (zero lookahead).
Verified bit-for-bit by truncation invariance tests in `tests/test_apex_integrity.py`.
All formulas are 100% MQL5-portable (no opaque pandas shortcuts).
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd
from numba import njit

from apex.config import REQUIRED_CROSS_SYMBOLS
from apex.data import ApexMarketData
from src.cross_data import _causal_vol_norm_returns
from src.engines.ai_v2 import _compute_regime_invariant_extras
from src.features import compute_core_features
from src.ml_features import _compute_extra_causal_arrays


@njit(cache=True)
def _causal_ny_levels_and_htf(
    open_p: np.ndarray,
    high_p: np.ndarray,
    low_p: np.ndarray,
    close_p: np.ndarray,
    tickvol: np.ndarray,
    utc_s: np.ndarray,
    ny_day_id: np.ndarray,
    ny_mins: np.ndarray,
    dow: np.ndarray,
):
    """
    Strictly causal NY-session levels & completed HTF (M15/H1/H4/D1) state for P1, P5, P6.
    Zero lookahead: every HTF bar updates ONLY at its close or when the next bar begins!
    """
    n = len(close_p)

    # NY Levels (known BEFORE bar i opens!)
    pdh = np.full(n, np.nan, dtype=np.float64)
    pdl = np.full(n, np.nan, dtype=np.float64)
    pwh = np.full(n, np.nan, dtype=np.float64)
    pwl = np.full(n, np.nan, dtype=np.float64)
    ash = np.full(n, np.nan, dtype=np.float64)
    asl = np.full(n, np.nan, dtype=np.float64)
    h4h = np.full(n, np.nan, dtype=np.float64)
    h4l = np.full(n, np.nan, dtype=np.float64)
    rnd25_up = np.full(n, np.nan, dtype=np.float64)
    rnd25_dn = np.full(n, np.nan, dtype=np.float64)

    # NY Day aggregates
    ny_day_open = np.full(n, np.nan, dtype=np.float64)
    ny_day_high = np.full(n, np.nan, dtype=np.float64)
    ny_day_low = np.full(n, np.nan, dtype=np.float64)
    ny_day_vwap = np.full(n, np.nan, dtype=np.float64)
    ny_d1_atr14 = np.full(n, np.nan, dtype=np.float64)
    ny_prev_ret = np.full(n, np.nan, dtype=np.float64)

    # Completed H1 & H4 causal indicators
    h1_atr24 = np.full(n, np.nan, dtype=np.float64)
    vol_regime = np.full(n, np.nan, dtype=np.float64)
    h1_ema50 = np.full(n, np.nan, dtype=np.float64)
    h4_ema20 = np.full(n, np.nan, dtype=np.float64)
    h4_ema20_prev3 = np.full(n, np.nan, dtype=np.float64)
    h4_trend = np.zeros(n, dtype=np.int8)

    # Completed M15 indicators for P6 (COMP)
    m15_ema20 = np.full(n, np.nan, dtype=np.float64)
    m15_ema50 = np.full(n, np.nan, dtype=np.float64)
    m15_macd_h = np.full(n, np.nan, dtype=np.float64)
    m15_macd_hp = np.full(n, np.nan, dtype=np.float64)
    m15_rsi14 = np.full(n, np.nan, dtype=np.float64)
    m15_end_flag = np.zeros(n, dtype=np.bool_)

    # --- NY Day & Week tracking ---
    cur_d = -1
    d_o = 0.0; d_h = -1e18; d_l = 1e18; d_c = 0.0
    pd_h = np.nan; pd_l = np.nan; pd_c = np.nan; p_ret = np.nan
    d_atr = np.nan; d_cnt = 0
    vw_pv = 0.0; vw_v = 0.0

    # Week tracking (roll when dow drops or gap > 36h)
    cur_wk_h = -1e18; cur_wk_l = 1e18; wk_has = False
    pw_h = np.nan; pw_l = np.nan
    last_dow = -1; last_utc = -1

    # Asia (ny_mins < 480 = 18:00..02:00 NY)
    a_h = -1e18; a_l = 1e18; a_has = False

    # NY H4 block (ny_day_id * 6 + ny_mins // 240)
    cur_b4 = -1; b4_h = -1e18; b4_l = 1e18; b4_has = False
    prev_b4_h = np.nan; prev_b4_l = np.nan

    # UTC H1 completed bar state (utc_s // 3600)
    cur_h1 = -1; h1_h = -1e18; h1_l = 1e18; h1_c = 0.0; h1_has = False
    h1_last_c = np.nan; h1_a24 = np.nan; h1_e50 = np.nan; h1_cnt = 0
    # Causal 480-bar H1 ATR EMA baseline (fast, smooth, MQL5-identical!)
    h1_a_base = np.nan

    # UTC H4 completed bar state (utc_s // 14400)
    cur_h4 = -1; h4_c = 0.0; h4_has = False
    h4_e20 = np.nan; h4_ring = np.full(4, np.nan, dtype=np.float64); h4_cnt = 0

    # UTC M15 completed bar state (utc_s // 900)
    cur_m15 = -1; m15_c = 0.0; m15_has = False
    m15_e20 = np.nan; m15_e50 = np.nan
    m15_e12 = np.nan; m15_e26 = np.nan; m15_sig9 = np.nan
    m15_mh = np.nan; m15_mhp = np.nan
    m15_rg = 0.0; m15_rl = 0.0; m15_rc = 0; m15_lc = np.nan; m15_rsi = np.nan

    for i in range(n):
        d = int(ny_day_id[i])
        nm = int(ny_mins[i])
        dw = int(dow[i])
        t = int(utc_s[i])
        o = open_p[i]; h = high_p[i]; l = low_p[i]; c = close_p[i]

        # 1. Finalize prior NY day / week on new NY day
        if d != cur_d:
            if cur_d >= 0:
                tr = d_h - d_l
                if d_cnt > 0 and not np.isnan(pd_c):
                    hc = abs(d_h - pd_c); lc = abs(d_l - pd_c)
                    if hc > tr: tr = hc
                    if lc > tr: tr = lc
                    d_atr = d_atr + (tr - d_atr) / 14.0
                else:
                    d_atr = tr
                pd_h = d_h; pd_l = d_l; pd_c = d_c; p_ret = d_c - d_o
                d_cnt += 1

            # Detect new trading week (weekend gap > 30h or weekday wrapped)
            if wk_has and ((last_utc > 0 and (t - last_utc) > 30 * 3600) or (dw < last_dow)):
                pw_h = cur_wk_h; pw_l = cur_wk_l
                cur_wk_h = -1e18; cur_wk_l = 1e18; wk_has = False

            cur_d = d
            d_o = o; d_h = h; d_l = l; d_c = c
            vw_pv = 0.0; vw_v = 0.0
            a_h = -1e18; a_l = 1e18; a_has = False
        else:
            if h > d_h: d_h = h
            if l < d_l: d_l = l
            d_c = c

        # Update current week H/L AFTER recording pwh/pwl
        pwh[i] = pw_h; pwl[i] = pw_l
        if not wk_has:
            cur_wk_h = h; cur_wk_l = l; wk_has = True
        else:
            if h > cur_wk_h: cur_wk_h = h
            if l < cur_wk_l: cur_wk_l = l
        last_dow = dw; last_utc = t

        # 2. NY H4 block level (known before bar i opens!)
        b4 = d * 6 + (nm // 240)
        if b4_has and b4 != cur_b4:
            prev_b4_h = b4_h; prev_b4_l = b4_l
            b4_has = False
        h4h[i] = prev_b4_h; h4l[i] = prev_b4_l
        if not b4_has:
            cur_b4 = b4; b4_h = h; b4_l = l; b4_has = True
        else:
            if h > b4_h: b4_h = h
            if l < b4_l: b4_l = l

        # 3. Asia level (18:00..02:00 NY = ny_mins < 480)
        if nm < 480:
            if h > a_h: a_h = h
            if l < a_l: a_l = l
            a_has = True
        elif a_has:
            ash[i] = a_h; asl[i] = a_l

        # 4. Round $25 levels known BEFORE bar i opens (from prev_close!)
        if i > 0:
            pc = close_p[i - 1]
            ru = math.ceil(pc / 25.0) * 25.0
            rd = math.floor(pc / 25.0) * 25.0
            if ru == pc: ru += 25.0
            if rd == pc: rd -= 25.0
            rnd25_up[i] = ru; rnd25_dn[i] = rd

        # 5. NY Day VWAP & aggregates
        tp = (h + l + c) / 3.0
        v = float(tickvol[i]) if tickvol[i] > 0 else 1.0
        vw_pv += tp * v; vw_v += v
        pdh[i] = pd_h; pdl[i] = pd_l
        ny_day_open[i] = d_o; ny_day_high[i] = d_h; ny_day_low[i] = d_l
        ny_day_vwap[i] = vw_pv / vw_v
        ny_d1_atr14[i] = d_atr
        ny_prev_ret[i] = p_ret

        # 6. UTC H1 completed bars (finalized on bucket change OR minute == 59!)
        hb = t // 3600
        if h1_has and hb != cur_h1:
            tr1 = h1_h - h1_l
            if h1_cnt > 0 and not np.isnan(h1_last_c):
                hc1 = abs(h1_h - h1_last_c); lc1 = abs(h1_l - h1_last_c)
                if hc1 > tr1: tr1 = hc1
                if lc1 > tr1: tr1 = lc1
                h1_a24 = h1_a24 + (tr1 - h1_a24) / 24.0
                h1_e50 = (2.0 / 51.0) * h1_c + (49.0 / 51.0) * h1_e50
            else:
                h1_a24 = tr1; h1_e50 = h1_c
            if h1_cnt >= 24:
                if np.isnan(h1_a_base):
                    h1_a_base = h1_a24
                else:
                    h1_a_base = h1_a_base + (h1_a24 - h1_a_base) / 240.0
            h1_last_c = h1_c; h1_cnt += 1; h1_has = False

        if not h1_has:
            cur_h1 = hb; h1_h = h; h1_l = l; h1_c = c; h1_has = True
        else:
            if h > h1_h: h1_h = h
            if l < h1_l: h1_l = l
            h1_c = c

        if ((t // 60) % 60) == 59:
            tr1 = h1_h - h1_l
            if h1_cnt > 0 and not np.isnan(h1_last_c):
                hc1 = abs(h1_h - h1_last_c); lc1 = abs(h1_l - h1_last_c)
                if hc1 > tr1: tr1 = hc1
                if lc1 > tr1: tr1 = lc1
                h1_a24 = h1_a24 + (tr1 - h1_a24) / 24.0
                h1_e50 = (2.0 / 51.0) * h1_c + (49.0 / 51.0) * h1_e50
            else:
                h1_a24 = tr1; h1_e50 = h1_c
            if h1_cnt >= 24:
                if np.isnan(h1_a_base):
                    h1_a_base = h1_a24
                else:
                    h1_a_base = h1_a_base + (h1_a24 - h1_a_base) / 240.0
            h1_last_c = h1_c; h1_cnt += 1; h1_has = False

        if h1_cnt >= 24:
            h1_atr24[i] = h1_a24
            h1_ema50[i] = h1_e50
            if not np.isnan(h1_a_base) and h1_a_base > 1e-9:
                vol_regime[i] = h1_a24 / h1_a_base

        # 7. UTC H4 completed bars (utc_s // 14400)
        b4u = t // 14400
        if h4_has and b4u != cur_h4:
            if h4_cnt == 0:
                h4_e20 = h4_c
            else:
                h4_e20 = (2.0 / 21.0) * h4_c + (19.0 / 21.0) * h4_e20
            h4_ring[h4_cnt % 4] = h4_e20
            h4_cnt += 1; h4_has = False
        cur_h4 = b4u; h4_c = c; h4_has = True
        if ((t // 60) % 240) == 239:
            if h4_cnt == 0:
                h4_e20 = h4_c
            else:
                h4_e20 = (2.0 / 21.0) * h4_c + (19.0 / 21.0) * h4_e20
            h4_ring[h4_cnt % 4] = h4_e20
            h4_cnt += 1; h4_has = False

        if h4_cnt >= 1:
            h4_ema20[i] = h4_e20
        if h4_cnt >= 4:
            ep3 = h4_ring[(h4_cnt - 4) % 4]
            h4_ema20_prev3[i] = ep3
            if c > h4_e20 and h4_e20 > ep3:
                h4_trend[i] = 1
            elif c < h4_e20 and h4_e20 < ep3:
                h4_trend[i] = -1

        # 8. UTC M15 completed bars (for COMP: EMA20, EMA50, MACD 12/26/9, RSI14)
        bm15 = t // 900
        if m15_has and bm15 != cur_m15:
            if np.isnan(m15_e20):
                m15_e20 = m15_c; m15_e50 = m15_c; m15_e12 = m15_c; m15_e26 = m15_c; m15_sig9 = 0.0
                m15_mhp = 0.0; m15_mh = 0.0
            else:
                m15_e20 = (2.0 / 21.0) * m15_c + (19.0 / 21.0) * m15_e20
                m15_e50 = (2.0 / 51.0) * m15_c + (49.0 / 51.0) * m15_e50
                m15_e12 = (2.0 / 13.0) * m15_c + (11.0 / 13.0) * m15_e12
                m15_e26 = (2.0 / 27.0) * m15_c + (25.0 / 27.0) * m15_e26
                macd = m15_e12 - m15_e26
                m15_sig9 = (2.0 / 10.0) * macd + (8.0 / 10.0) * m15_sig9
                m15_mhp = m15_mh; m15_mh = macd - m15_sig9
            if not np.isnan(m15_lc):
                dc = m15_c - m15_lc
                g_ = dc if dc > 0.0 else 0.0
                l_ = -dc if dc < 0.0 else 0.0
                if m15_rc < 14:
                    m15_rg += g_; m15_rl += l_; m15_rc += 1
                    if m15_rc == 14: m15_rg /= 14.0; m15_rl /= 14.0
                else:
                    m15_rg = (m15_rg * 13.0 + g_) / 14.0
                    m15_rl = (m15_rl * 13.0 + l_) / 14.0
                if m15_rc >= 14:
                    m15_rsi = 100.0 if m15_rl <= 1e-12 else 100.0 - 100.0 / (1.0 + m15_rg / m15_rl)
            m15_lc = m15_c; m15_has = False

        cur_m15 = bm15; m15_c = c; m15_has = True
        if ((t // 60) % 15) == 14:
            if np.isnan(m15_e20):
                m15_e20 = m15_c; m15_e50 = m15_c; m15_e12 = m15_c; m15_e26 = m15_c; m15_sig9 = 0.0
                m15_mhp = 0.0; m15_mh = 0.0
            else:
                m15_e20 = (2.0 / 21.0) * m15_c + (19.0 / 21.0) * m15_e20
                m15_e50 = (2.0 / 51.0) * m15_c + (49.0 / 51.0) * m15_e50
                m15_e12 = (2.0 / 13.0) * m15_c + (11.0 / 13.0) * m15_e12
                m15_e26 = (2.0 / 27.0) * m15_c + (25.0 / 27.0) * m15_e26
                macd = m15_e12 - m15_e26
                m15_sig9 = (2.0 / 10.0) * macd + (8.0 / 10.0) * m15_sig9
                m15_mhp = m15_mh; m15_mh = macd - m15_sig9
            if not np.isnan(m15_lc):
                dc = m15_c - m15_lc
                g_ = dc if dc > 0.0 else 0.0
                l_ = -dc if dc < 0.0 else 0.0
                if m15_rc < 14:
                    m15_rg += g_; m15_rl += l_; m15_rc += 1
                    if m15_rc == 14: m15_rg /= 14.0; m15_rl /= 14.0
                else:
                    m15_rg = (m15_rg * 13.0 + g_) / 14.0
                    m15_rl = (m15_rl * 13.0 + l_) / 14.0
                if m15_rc >= 14:
                    m15_rsi = 100.0 if m15_rl <= 1e-12 else 100.0 - 100.0 / (1.0 + m15_rg / m15_rl)
            m15_lc = m15_c; m15_has = False; m15_end_flag[i] = True

        m15_ema20[i] = m15_e20; m15_ema50[i] = m15_e50
        m15_macd_h[i] = m15_mh; m15_macd_hp[i] = m15_mhp; m15_rsi14[i] = m15_rsi

    return (
        pdh, pdl, pwh, pwl, ash, asl, h4h, h4l, rnd25_up, rnd25_dn,
        ny_day_open, ny_day_high, ny_day_low, ny_day_vwap, ny_d1_atr14, ny_prev_ret,
        h1_atr24, vol_regime, h1_ema50, h4_ema20, h4_ema20_prev3, h4_trend,
        m15_ema20, m15_ema50, m15_macd_h, m15_macd_hp, m15_rsi14, m15_end_flag,
    )


@njit(cache=True)
def _causal_silver_gap_z30(gold_px: np.ndarray, xag_px: np.ndarray, horizon: int = 30):
    """
    Strictly causal O(N) rolling 5-day beta-adjusted Gold-vs-Silver residual z-score!
    Beta & residual volatility use ONLY strictly past bars (0..i-1) -> zero leakage!
    Negative z (gold lagged silver up) -> bullish Gold; positive z -> bearish Gold.
    """
    n = len(gold_px)
    out_z = np.full(n, np.nan, dtype=np.float64)
    out_beta = np.full(n, np.nan, dtype=np.float64)

    W_BETA = 7200   # ~5 trading days of M1 bars
    W_SD = 1440     # ~1 trading day of M1 bars

    # Ring buffers for O(1) rolling cov/var and residual variance
    rg_buf = np.zeros(W_BETA, dtype=np.float64)
    rs_buf = np.zeros(W_BETA, dtype=np.float64)
    ok_b = np.zeros(W_BETA, dtype=np.int8)
    s_g = 0.0; s_s = 0.0; s_gs = 0.0; s_ss = 0.0; cnt_b = 0

    res_buf = np.zeros(W_SD, dtype=np.float64)
    ok_r = np.zeros(W_SD, dtype=np.int8)
    s_r = 0.0; s_rr = 0.0; cnt_r = 0

    sqrt_h = math.sqrt(float(horizon))

    for i in range(1, n):
        # 1. Compute z-score at bar i using STRICTLY PAST beta & residual sd (bars 0..i-1)!
        beta = np.nan
        if cnt_b >= 2400:
            inv_n = 1.0 / float(cnt_b)
            var_s = s_ss * inv_n - (s_s * inv_n) ** 2
            if var_s > 1e-12:
                cov_gs = s_gs * inv_n - (s_g * inv_n) * (s_s * inv_n)
                b_raw = cov_gs / var_s
                if b_raw < 0.15: b_raw = 0.15
                if b_raw > 2.50: b_raw = 2.50
                beta = b_raw
                out_beta[i] = beta

        if (not np.isnan(beta)) and cnt_r >= 600 and i >= horizon:
            g0 = gold_px[i - horizon]; g1 = gold_px[i]
            x0 = xag_px[i - horizon]; x1 = xag_px[i]
            if (not np.isnan(g0)) and (not np.isnan(g1)) and (not np.isnan(x0)) and (not np.isnan(x1)):
                if g0 > 0.0 and g1 > 0.0 and x0 > 0.0 and x1 > 0.0:
                    inv_r = 1.0 / float(cnt_r)
                    var_r = s_rr * inv_r - (s_r * inv_r) ** 2
                    if var_r > 1e-14:
                        sd_h = math.sqrt(var_r) * sqrt_h
                        res_h = math.log(g1 / g0) - beta * math.log(x1 / x0)
                        out_z[i] = res_h / sd_h

        # 2. Update rolling windows with bar i's 1-minute return (available for bar i+1!)
        gp0 = gold_px[i - 1]; gp1 = gold_px[i]
        xp0 = xag_px[i - 1]; xp1 = xag_px[i]
        valid = False
        rg = 0.0; rs = 0.0
        if (not np.isnan(gp0)) and (not np.isnan(gp1)) and (not np.isnan(xp0)) and (not np.isnan(xp1)):
            if gp0 > 0.0 and gp1 > 0.0 and xp0 > 0.0 and xp1 > 0.0:
                rg = math.log(gp1 / gp0)
                rs = math.log(xp1 / xp0)
                # Filter corrupt outlier ticks (> 3% in 1 minute) causally
                if abs(rg) < 0.03 and abs(rs) < 0.03:
                    valid = True

        pb = i % W_BETA
        if ok_b[pb] == 1:
            og = rg_buf[pb]; os = rs_buf[pb]
            s_g -= og; s_s -= os; s_gs -= og * os; s_ss -= os * os; cnt_b -= 1
            ok_b[pb] = 0
        if valid:
            rg_buf[pb] = rg; rs_buf[pb] = rs; ok_b[pb] = 1
            s_g += rg; s_s += rs; s_gs += rg * rs; s_ss += rs * rs; cnt_b += 1

        pr = i % W_SD
        if ok_r[pr] == 1:
            or_ = res_buf[pr]
            s_r -= or_; s_rr -= or_ * or_; cnt_r -= 1
            ok_r[pr] = 0
        if valid and (not np.isnan(beta)):
            r1 = rg - beta * rs
            res_buf[pr] = r1; ok_r[pr] = 1
            s_r += r1; s_rr += r1 * r1; cnt_r += 1

    return out_z, out_beta


def build_apex_features(data: ApexMarketData) -> dict[str, np.ndarray]:
    """Build the complete unified causal feature dictionary for all 6 GOLD APEX v2 pillars."""
    df = data.df
    core = compute_core_features(df)
    sp = df["spread_pts"].to_numpy(dtype=np.float64)
    ex = _compute_extra_causal_arrays(
        core["open"], core["high"], core["low"], core["close"], core["tickvol"], sp,
        core["day_id"], core["minute_of_day"], core["daily_atr14"], core["m15_atr"], core["m5_atr"],
    )
    rx = _compute_regime_invariant_extras(
        core["open"], core["high"], core["low"], core["close"], sp,
        core["day_id"], core["minute_of_day"], core["daily_atr14"], core["m15_don_h20"], core["m15_don_l20"],
    )

    (
        pdh, pdl, pwh, pwl, ash, asl, h4h, h4l, rnd25_up, rnd25_dn,
        ny_day_open, ny_day_high, ny_day_low, ny_day_vwap, ny_d1_atr14, ny_prev_ret,
        h1_atr24, vol_regime, h1_ema50, h4_ema20, h4_ema20_prev3, h4_trend,
        m15_ema20, m15_ema50, m15_macd_h, m15_macd_hp, m15_rsi14, m15_end_flag,
    ) = _causal_ny_levels_and_htf(
        core["open"], core["high"], core["low"], core["close"], core["tickvol"],
        data.utc_s, data.ny_day_id, data.ny_mins, data.dow,
    )

    # Cross-Asset Vol-Normalized Returns (identical formula to src/cross_data.py!)
    g_close = core["close"]
    did = core["day_id"]
    ca: dict[str, np.ndarray] = {}
    _, _, _, gr60, _, gr1d, gr5d, _ = _causal_vol_norm_returns(g_close, did)
    ca["xau_r60"] = gr60; ca["xau_r1d"] = gr1d; ca["xau_r5d"] = gr5d

    for sym in REQUIRED_CROSS_SYMBOLS:
        _, _, _, r60, _, r1d, r5d, _ = _causal_vol_norm_returns(data.cross_px[sym], did)
        k = sym.lower()
        ca[f"{k}_r60"] = r60; ca[f"{k}_r1d"] = r1d; ca[f"{k}_r5d"] = r5d

    for h_suf in ("r60", "r1d", "r5d"):
        usd_s = (
            -0.68 * ca[f"eurusd_{h_suf}"]
            + 0.16 * ca[f"usdjpy_{h_suf}"]
            + 0.11 * ca[f"usdcad_{h_suf}"]
            + 0.05 * ca[f"usdchf_{h_suf}"]
        )
        ca[f"usd_syn_{h_suf}"] = usd_s
        ca[f"gold_intrinsic_{h_suf}"] = ca[f"xau_{h_suf}"] + usd_s

    silver_gap_z30, silver_beta = _causal_silver_gap_z30(g_close, data.cross_px["XAGUSD"], horizon=30)

    # Strictly causal USD High-Impact News timing (known at close of bar i = utc_s[i] + 60)
    bar_close_s = data.utc_s + 60
    ev_s = data.usd_hi_utc_s
    idx_nxt = np.searchsorted(ev_s, bar_close_s, side="left")
    next_news_s = np.zeros(len(df), dtype=np.int64)
    mins_to_news = np.full(len(df), 1440.0, dtype=np.float64)
    ok_n = idx_nxt < len(ev_s)
    next_news_s[ok_n] = ev_s[idx_nxt[ok_n]]
    mins_to_news[ok_n] = np.minimum((next_news_s[ok_n] - bar_close_s[ok_n]) / 60.0, 1440.0)

    idx_prv = np.searchsorted(ev_s, bar_close_s, side="right") - 1
    mins_since_news = np.full(len(df), 1440.0, dtype=np.float64)
    last_news_imp = np.zeros(len(df), dtype=np.int8)
    ok_p = idx_prv >= 0
    mins_since_news[ok_p] = np.minimum((bar_close_s[ok_p] - ev_s[idx_prv[ok_p]]) / 60.0, 1440.0)
    last_news_imp[ok_p] = data.usd_hi_impact[idx_prv[ok_p]]

    # Causal spread_rel (relative to trailing 20-day daily mean spread) & tickvol_rel (60m)
    tv_s = pd.Series(core["tickvol"].astype(np.float64))
    tickvol_rel60 = (tv_s / tv_s.rolling(60, min_periods=20).mean()).to_numpy(dtype=np.float64)
    # 15/60/240m close lags
    c_s = pd.Series(g_close)
    c_lag15 = c_s.shift(15).to_numpy(dtype=np.float64)
    c_lag60 = c_s.shift(60).to_numpy(dtype=np.float64)
    c_lag240 = c_s.shift(240).to_numpy(dtype=np.float64)

    feats: dict[str, np.ndarray] = {
        # Core OHLC / ATR / Session
        "open": core["open"], "high": core["high"], "low": core["low"], "close": core["close"],
        "tickvol": core["tickvol"], "spread_pts": sp,
        "srv_day_id": core["day_id"], "srv_mod": core["minute_of_day"],
        "ny_day_id": data.ny_day_id, "ny_mod": data.ny_mod, "ny_mins": data.ny_mins, "dow": data.dow,
        "atr_m1_14": core["atr_m1_14"], "m15_atr": core["m15_atr"], "h1_atr24": h1_atr24,
        "daily_atr14": core["daily_atr14"], "ny_d1_atr14": ny_d1_atr14, "vol_regime": vol_regime,
        "m15_don_h20": core["m15_don_h20"], "m15_don_l20": core["m15_don_l20"],
        "m15_closed": core["m15_closed"], "m15_end_flag": m15_end_flag,
        # GOLD_EA extras
        "ret_5d": ex[1], "d1_ema20_dist": ex[5], "ret_30m": ex[8], "pos_in_60m": ex[15],
        "vol_ratio_15_240": ex[19], "choppiness_60m": ex[21], "trend_cons_10d": rx[1],
        "spread_rel_20d": rx[3], "tickvol_rel60": tickvol_rel60,
        # NY Level Map (known BEFORE bar i opens!)
        "pdh": pdh, "pdl": pdl, "pwh": pwh, "pwl": pwl, "ash": ash, "asl": asl,
        "h4h": h4h, "h4l": h4l, "rnd25_up": rnd25_up, "rnd25_dn": rnd25_dn,
        "ny_day_open": ny_day_open, "ny_day_high": ny_day_high, "ny_day_low": ny_day_low,
        "ny_day_vwap": ny_day_vwap, "ny_prev_ret": ny_prev_ret,
        # HTF Trend & COMP indicators
        "h1_ema50": h1_ema50, "h4_ema20": h4_ema20, "h4_ema20_prev3": h4_ema20_prev3, "h4_trend": h4_trend,
        "m15_ema20": m15_ema20, "m15_ema50": m15_ema50,
        "m15_macd_h": m15_macd_h, "m15_macd_hp": m15_macd_hp, "m15_rsi14": m15_rsi14,
        "c_lag15": c_lag15, "c_lag60": c_lag60, "c_lag240": c_lag240,
        # Cross-Asset Macro + Beta Silver Gap
        "xagusd_r60": ca["xagusd_r60"], "usd_syn_r60": ca["usd_syn_r60"],
        "usd_syn_r1d": ca["usd_syn_r1d"], "usd_syn_r5d": ca["usd_syn_r5d"],
        "gold_intrinsic_r60": ca["gold_intrinsic_r60"],
        "gold_intrinsic_r1d": ca["gold_intrinsic_r1d"],
        "gold_intrinsic_r5d": ca["gold_intrinsic_r5d"],
        "silver_gap_z30": silver_gap_z30, "silver_beta": silver_beta,
        # News
        "next_news_s": next_news_s, "mins_to_news": mins_to_news,
        "mins_since_news": mins_since_news, "last_news_imp": last_news_imp,
    }
    return feats
