"""
GOLD APEX v3 — Clean-Room Strictly-Causal Orthogonal Intraday Family Library (24 Families).

Every single family generator:
  1. Uses strictly bars `0..i` (zero lookahead — 100% MQL5-portable formulas).
  2. Returns standardized `(bar_idx, side)` arrays for unified Bid/Ask simulation.
  3. Covers 4 orthogonal structural archetypes beyond our existing v2 6-pillar book:
     - Group A (Trend Pullbacks / Mean-Reversion-in-Trend): F01..F08
     - Group B (Session Ranges & Institutional Clock Momentum): F09..F14
     - Group C (Compression, SMC Sweeps, BB Fade, Supertrend, Disjoint $25): F15..F21
     - Group D (High-Cadence Momentum Pullback & Multi-Day/H1 Extremes): F22..F24
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd
from numba import njit

from apex.data import ApexMarketData


@njit(cache=True)
def _causal_dedup_per_side(bars_idx: np.ndarray, sides: np.ndarray, utc_s: np.ndarray, gap_min: int):
    """Strictly causal per-side cooldown deduplication."""
    n = len(bars_idx)
    keep = np.zeros(n, dtype=np.bool_)
    gap_s = int(gap_min) * 60
    last_pos = -10**18
    last_neg = -10**18
    for k in range(n):
        bi = int(bars_idx[k])
        sd = int(sides[k])
        t = int(utc_s[bi])
        if sd == 1:
            if t - last_pos >= gap_s:
                keep[k] = True
                last_pos = t
        else:
            if t - last_neg >= gap_s:
                keep[k] = True
                last_neg = t
    return bars_idx[keep], sides[keep]


@njit(cache=True)
def _build_v3_aux_indicators(
    open_p: np.ndarray,
    high_p: np.ndarray,
    low_p: np.ndarray,
    close_p: np.ndarray,
    utc_s: np.ndarray,
    ny_day_id: np.ndarray,
    ny_mod: np.ndarray,
    ny_mins: np.ndarray,
    h1_atr24: np.ndarray,
):
    """
    Strictly causal O(N) auxiliary indicators for v3 families (100% MQL5-portable!):
      - Completed M5: close, RSI(14), 4-bar down/up streak, ATR(14), end_flag
      - Completed M15: RSI(2), BB(20, 2.5) fade flags, Supertrend(10,3)+ADX(14), Impulse, end_flag
      - Completed H1: EMA20, EMA50, EMA50 slope(6h), prev completed H1 high/low
      - Completed H4: EMA50 slope(3 bars) -> h4_ema50_trend (exact BookV11 trend_sign!)
      - Completed Daily: 10-day & 20-day prior high/low, causal 20-day median NY range
    """
    n = len(close_p)

    # M5 outputs
    m5_end = np.zeros(n, dtype=np.bool_)
    m5_rsi14 = np.full(n, np.nan, dtype=np.float64)
    m5_streak = np.zeros(n, dtype=np.int8)       # +4 => 4 up closes, -4 => 4 down closes
    m5_imp_side = np.zeros(n, dtype=np.int8)     # M5 impulse bar (+1/-1)

    # M15 outputs
    m15_end = np.zeros(n, dtype=np.bool_)
    m15_rsi2 = np.full(n, np.nan, dtype=np.float64)
    m15_bb_fade = np.zeros(n, dtype=np.int8)     # +1 buy fade, -1 sell fade
    m15_st_flip = np.zeros(n, dtype=np.int8)     # Supertrend(10,3) flip + ADX>=20
    m15_imp_side = np.zeros(n, dtype=np.int8)    # M15 impulse bar (+1/-1)

    # H1 outputs
    h1_e20_arr = np.full(n, np.nan, dtype=np.float64)
    h1_e50_arr = np.full(n, np.nan, dtype=np.float64)
    h1_e50_slp = np.full(n, np.nan, dtype=np.float64)
    prev_h1_h = np.full(n, np.nan, dtype=np.float64)
    prev_h1_l = np.full(n, np.nan, dtype=np.float64)

    # H4 EMA50 trend (exact BookV11 trend_sign!)
    h4_e50_tr = np.zeros(n, dtype=np.int8)

    # Multi-day 10d/20d high/low + 20d median range
    d10_h = np.full(n, np.nan, dtype=np.float64)
    d10_l = np.full(n, np.nan, dtype=np.float64)
    d20_h = np.full(n, np.nan, dtype=np.float64)
    d20_l = np.full(n, np.nan, dtype=np.float64)
    med20_rng = np.full(n, np.nan, dtype=np.float64)

    # --- State variables ---
    # M5
    cur_m5 = -1; m5_o = 0.0; m5_h = -1e18; m5_l = 1e18; m5_c = 0.0; m5_has = False
    m5_lc = np.nan; m5_rg = 0.0; m5_rl = 0.0; m5_rc = 0; m5_rsi = np.nan
    m5_a14 = np.nan; m5_ac = 0; m5_dn_k = 0; m5_up_k = 0

    # M15
    cur_m15 = -1; m15_o = 0.0; m15_h = -1e18; m15_l = 1e18; m15_c = 0.0; m15_has = False
    m15_lc = np.nan; m15_r2g = 0.0; m15_r2l = 0.0; m15_r2init = False; m15_r2 = np.nan
    bb_ring = np.zeros(20, dtype=np.float64); bb_cnt = 0
    bb_prev_up = False; bb_prev_dn = False
    rng96 = np.zeros(96, dtype=np.float64); rng96_cnt = 0; rng96_sum = 0.0
    # Supertrend(10,3) + ADX(14)
    st_atr = np.nan; st_fu = np.nan; st_fl = np.nan; st_dir = 1; st_prev_dir = 1
    st_ph = np.nan; st_pl = np.nan
    adx_a14 = np.nan; adx_pdm = 0.0; adx_ndm = 0.0; adx_v = 0.0; adx_cnt = 0

    # H1
    cur_h1 = -1; h1_h = -1e18; h1_l = 1e18; h1_c = 0.0; h1_has = False
    h1_e20 = np.nan; h1_e50 = np.nan; h1_ring = np.full(7, np.nan, dtype=np.float64); h1_cnt = 0
    ph1_h = np.nan; ph1_l = np.nan

    # H4 EMA50
    cur_h4 = -1; h4_c = 0.0; h4_has = False
    h4_e50 = np.nan; h4_ring = np.full(4, np.nan, dtype=np.float64); h4_cnt = 0

    # Daily 20d ring
    cur_d = -1; d_h = -1e18; d_l = 1e18
    dh_ring = np.zeros(20, dtype=np.float64); dl_ring = np.zeros(20, dtype=np.float64)
    dr_ring = np.zeros(20, dtype=np.float64); d_cnt = 0
    c_d10_h = np.nan; c_d10_l = np.nan; c_d20_h = np.nan; c_d20_l = np.nan; c_med20 = np.nan

    for i in range(n):
        t = int(utc_s[i])
        d = int(ny_day_id[i])
        o = open_p[i]; h = high_p[i]; l = low_p[i]; c = close_p[i]

        # 1. Daily roll
        if d != cur_d:
            if cur_d >= 0 and d_h > d_l:
                sl = d_cnt % 20
                dh_ring[sl] = d_h; dl_ring[sl] = d_l; dr_ring[sl] = d_h - d_l
                d_cnt += 1
                if d_cnt >= 10:
                    hi10 = -1e18; lo10 = 1e18
                    for k in range(1, 11):
                        v_h = dh_ring[(d_cnt - k) % 20]; v_l = dl_ring[(d_cnt - k) % 20]
                        if v_h > hi10: hi10 = v_h
                        if v_l < lo10: lo10 = v_l
                    c_d10_h = hi10; c_d10_l = lo10
                    kr = 20 if d_cnt >= 20 else d_cnt
                    tmp = np.sort(dr_ring[:kr].copy())
                    c_med20 = 0.5 * (tmp[kr // 2 - 1] + tmp[kr // 2]) if (kr % 2 == 0) else tmp[kr // 2]
                if d_cnt >= 20:
                    hi20 = -1e18; lo20 = 1e18
                    for k in range(20):
                        if dh_ring[k] > hi20: hi20 = dh_ring[k]
                        if dl_ring[k] < lo20: lo20 = dl_ring[k]
                    c_d20_h = hi20; c_d20_l = lo20
            cur_d = d; d_h = h; d_l = l
        else:
            if h > d_h: d_h = h
            if l < d_l: d_l = l
        d10_h[i] = c_d10_h; d10_l[i] = c_d10_l; d20_h[i] = c_d20_h; d20_l[i] = c_d20_l; med20_rng[i] = c_med20

        # 2. H1 completed
        hb = t // 3600
        if h1_has and hb != cur_h1:
            ph1_h = h1_h; ph1_l = h1_l
            if h1_cnt == 0:
                h1_e20 = h1_c; h1_e50 = h1_c
            else:
                h1_e20 = (2.0 / 21.0) * h1_c + (19.0 / 21.0) * h1_e20
                h1_e50 = (2.0 / 51.0) * h1_c + (49.0 / 51.0) * h1_e50
            h1_ring[h1_cnt % 7] = h1_e50
            h1_cnt += 1; h1_has = False
        if not h1_has:
            cur_h1 = hb; h1_h = h; h1_l = l; h1_c = c; h1_has = True
        else:
            if h > h1_h: h1_h = h
            if l < h1_l: h1_l = l
            h1_c = c
        prev_h1_h[i] = ph1_h; prev_h1_l[i] = ph1_l
        if ((t // 60) % 60) == 59:
            ph1_h = h1_h; ph1_l = h1_l
            if h1_cnt == 0:
                h1_e20 = h1_c; h1_e50 = h1_c
            else:
                h1_e20 = (2.0 / 21.0) * h1_c + (19.0 / 21.0) * h1_e20
                h1_e50 = (2.0 / 51.0) * h1_c + (49.0 / 51.0) * h1_e50
            h1_ring[h1_cnt % 7] = h1_e50
            h1_cnt += 1; h1_has = False
        if h1_cnt >= 1:
            h1_e20_arr[i] = h1_e20; h1_e50_arr[i] = h1_e50
        if h1_cnt >= 7:
            h1_e50_slp[i] = h1_e50 - h1_ring[(h1_cnt - 7) % 7]

        # 3. H4 EMA50 trend (exact BookV11 trend_sign!)
        b4u = t // 14400
        if h4_has and b4u != cur_h4:
            h4_e50 = h4_c if h4_cnt == 0 else ((2.0 / 51.0) * h4_c + (49.0 / 51.0) * h4_e50)
            h4_ring[h4_cnt % 4] = h4_e50; h4_cnt += 1; h4_has = False
        cur_h4 = b4u; h4_c = c; h4_has = True
        if ((t // 60) % 240) == 239:
            h4_e50 = h4_c if h4_cnt == 0 else ((2.0 / 51.0) * h4_c + (49.0 / 51.0) * h4_e50)
            h4_ring[h4_cnt % 4] = h4_e50; h4_cnt += 1; h4_has = False
        if h4_cnt >= 4:
            sl4 = h4_e50 - h4_ring[(h4_cnt - 4) % 4]
            h4_e50_tr[i] = 1 if sl4 > 0.0 else (-1 if sl4 < 0.0 else 0)

        # 4. M5 completed bars
        bm5 = t // 300
        if m5_has and bm5 != cur_m5:
            m5_has = False
        if not m5_has:
            cur_m5 = bm5; m5_o = o; m5_h = h; m5_l = l; m5_c = c; m5_has = True
        else:
            if h > m5_h: m5_h = h
            if l < m5_l: m5_l = l
            m5_c = c
        if ((t // 60) % 5) == 4:
            m5_end[i] = True
            prev_a5 = m5_a14
            tr5 = m5_h - m5_l
            if not np.isnan(m5_lc):
                hc5 = abs(m5_h - m5_lc); lc5 = abs(m5_l - m5_lc)
                if hc5 > tr5: tr5 = hc5
                if lc5 > tr5: tr5 = lc5
                m5_a14 = m5_a14 + (tr5 - m5_a14) / 14.0 if m5_ac > 0 else tr5
                dc5 = m5_c - m5_lc
                g5 = dc5 if dc5 > 0.0 else 0.0; l5 = -dc5 if dc5 < 0.0 else 0.0
                if m5_rc < 14:
                    m5_rg += g5; m5_rl += l5; m5_rc += 1
                    if m5_rc == 14: m5_rg /= 14.0; m5_rl /= 14.0
                else:
                    m5_rg = (m5_rg * 13.0 + g5) / 14.0; m5_rl = (m5_rl * 13.0 + l5) / 14.0
                if m5_rc >= 14:
                    m5_rsi = 100.0 if m5_rl <= 1e-12 else 100.0 - 100.0 / (1.0 + m5_rg / m5_rl)
                if dc5 < 0.0:
                    m5_dn_k += 1; m5_up_k = 0
                elif dc5 > 0.0:
                    m5_up_k += 1; m5_dn_k = 0
                else:
                    m5_dn_k = 0; m5_up_k = 0
            else:
                m5_a14 = tr5
            m5_ac += 1
            if m5_ac >= 15 and not np.isnan(prev_a5) and prev_a5 > 1e-9:
                r5 = m5_h - m5_l; b5 = m5_c - m5_o
                if r5 >= 1.5 * prev_a5 and abs(b5) >= 0.6 * r5:
                    m5_imp_side[i] = 1 if b5 > 0.0 else -1
            m5_rsi14[i] = m5_rsi
            if m5_dn_k >= 4: m5_streak[i] = -4
            elif m5_up_k >= 4: m5_streak[i] = 4
            m5_lc = m5_c; m5_has = False

        # 5. M15 completed bars
        bm15 = t // 900
        if m15_has and bm15 != cur_m15:
            m15_has = False
        if not m15_has:
            cur_m15 = bm15; m15_o = o; m15_h = h; m15_l = l; m15_c = c; m15_has = True
        else:
            if h > m15_h: m15_h = h
            if l < m15_l: m15_l = l
            m15_c = c
        if ((t // 60) % 15) == 14:
            m15_end[i] = True
            # RSI(2)
            if not np.isnan(m15_lc):
                dc15 = m15_c - m15_lc
                g2 = dc15 if dc15 > 0.0 else 0.0; l2 = -dc15 if dc15 < 0.0 else 0.0
                if not m15_r2init:
                    m15_r2g = g2; m15_r2l = l2; m15_r2init = True
                else:
                    m15_r2g = 0.5 * g2 + 0.5 * m15_r2g
                    m15_r2l = 0.5 * l2 + 0.5 * m15_r2l
                m15_r2 = 100.0 if m15_r2l <= 1e-12 else 100.0 - 100.0 / (1.0 + m15_r2g / m15_r2l)
                m15_rsi2[i] = m15_r2

            # BB(20, 2.5) fade using STRICTLY PRIOR 20 bars
            if bb_cnt >= 20:
                s1 = 0.0; s2 = 0.0
                for k in range(20):
                    v = bb_ring[k]; s1 += v; s2 += v * v
                mu = s1 / 20.0; var = s2 / 20.0 - mu * mu
                sd = math.sqrt(var) if var > 1e-12 else 0.0
                if sd > 1e-9:
                    up_out = m15_c > mu + 2.5 * sd
                    dn_out = m15_c < mu - 2.5 * sd
                    if bb_prev_up and (m15_c < mu + 2.5 * sd):
                        m15_bb_fade[i] = -1
                    elif bb_prev_dn and (m15_c > mu - 2.5 * sd):
                        m15_bb_fade[i] = 1
                    bb_prev_up = up_out; bb_prev_dn = dn_out
            bb_ring[bb_cnt % 20] = m15_c; bb_cnt += 1

            # M15 Impulse (range > 2.0 * prior 96-bar avg & close in top/bottom 25%)
            r15 = m15_h - m15_l
            if rng96_cnt >= 20 and r15 > 1e-9:
                avg_r = rng96_sum / float(96 if rng96_cnt >= 96 else rng96_cnt)
                if r15 > 2.0 * avg_r:
                    posn = (m15_c - m15_l) / r15
                    if posn >= 0.75: m15_imp_side[i] = 1
                    elif posn <= 0.25: m15_imp_side[i] = -1
            p96 = rng96_cnt % 96
            if rng96_cnt >= 96: rng96_sum -= rng96[p96]
            rng96[p96] = r15; rng96_sum += r15; rng96_cnt += 1

            # Supertrend(10,3) + ADX(14)
            tr15 = r15
            if not np.isnan(m15_lc):
                hc15 = abs(m15_h - m15_lc); lc15 = abs(m15_l - m15_lc)
                if hc15 > tr15: tr15 = hc15
                if lc15 > tr15: tr15 = lc15
                st_atr = st_atr + (tr15 - st_atr) / 10.0 if not np.isnan(st_atr) else tr15
                adx_a14 = adx_a14 + (tr15 - adx_a14) / 14.0 if not np.isnan(adx_a14) else tr15
                upm = m15_h - st_ph; dnm = st_pl - m15_l
                pdm = upm if (upm > dnm and upm > 0.0) else 0.0
                ndm = dnm if (dnm > upm and dnm > 0.0) else 0.0
                adx_pdm = adx_pdm + (pdm - adx_pdm) / 14.0
                adx_ndm = adx_ndm + (ndm - adx_ndm) / 14.0
                if adx_a14 > 1e-9:
                    pdi = 100.0 * adx_pdm / adx_a14; ndi = 100.0 * adx_ndm / adx_a14
                    dx = 100.0 * abs(pdi - ndi) / (pdi + ndi) if (pdi + ndi) > 1e-9 else 0.0
                    adx_v = adx_v + (dx - adx_v) / 14.0
                mid = 0.5 * (m15_h + m15_l)
                ub = mid + 3.0 * st_atr; lb = mid - 3.0 * st_atr
                if np.isnan(st_fu):
                    st_fu = ub; st_fl = lb
                else:
                    n_fu = ub if (ub < st_fu or m15_lc > st_fu) else st_fu
                    n_fl = lb if (lb > st_fl or m15_lc < st_fl) else st_fl
                    st_prev_dir = st_dir
                    if m15_c > st_fu: st_dir = 1
                    elif m15_c < st_fl: st_dir = -1
                    st_fu = n_fu; st_fl = n_fl
                    if adx_cnt >= 28 and st_dir != st_prev_dir and adx_v >= 20.0:
                        m15_st_flip[i] = st_dir
                adx_cnt += 1
            else:
                st_atr = tr15; adx_a14 = tr15
            st_ph = m15_h; st_pl = m15_l; m15_lc = m15_c; m15_has = False

    return (
        m5_end, m5_rsi14, m5_streak, m5_imp_side,
        m15_end, m15_rsi2, m15_bb_fade, m15_st_flip, m15_imp_side,
        h1_e20_arr, h1_e50_arr, h1_e50_slp, prev_h1_h, prev_h1_l,
        h4_e50_tr, d10_h, d10_l, d20_h, d20_l, med20_rng,
    )


@njit(cache=True)
def _causal_range_break(high_p, low_p, close_p, ny_day_id, ny_mod, r0: int, r1: int, until: int, wrap: bool):
    """Strictly causal session range breakout (one per side per NY day)."""
    n = len(close_p)
    out_b = np.empty(n // 50 + 512, dtype=np.int64)
    out_s = np.empty(n // 50 + 512, dtype=np.int8)
    cnt = 0
    cur_d = -1; rh = -1e18; rl = 1e18; r_has = False; done_u = False; done_d = False
    for i in range(n):
        d = int(ny_day_id[i]); m = int(ny_mod[i])
        if d != cur_d:
            cur_d = d; rh = -1e18; rl = 1e18; r_has = False; done_u = False; done_d = False
        in_r = ((m >= r0) or (m < r1)) if wrap else ((m >= r0) and (m < r1))
        if in_r:
            if high_p[i] > rh: rh = high_p[i]
            if low_p[i] < rl: rl = low_p[i]
            r_has = True
        elif r_has and m >= r1 and m < until:
            if (not done_u) and close_p[i] > rh:
                out_b[cnt] = i; out_s[cnt] = 1; cnt += 1; done_u = True
            if (not done_d) and close_p[i] < rl:
                out_b[cnt] = i; out_s[cnt] = -1; cnt += 1; done_d = True
    return out_b[:cnt], out_s[:cnt]


@njit(cache=True)
def _causal_pd_sweep(high_p, low_p, close_p, pdh, pdl, ny_day_id, ny_mins):
    """Price sweeps PDH/PDL and closes back inside within 15m -> fade (1/side/day)."""
    n = len(close_p)
    out_b = np.empty(n // 50 + 512, dtype=np.int64)
    out_s = np.empty(n // 50 + 512, dtype=np.int8)
    cnt = 0
    cur_d = -1; sw_hi = -1; sw_lo = -1; done_hi = False; done_lo = False
    for i in range(n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; sw_hi = -1; sw_lo = -1; done_hi = False; done_lo = False
        nm = int(ny_mins[i])
        if nm < 30 or nm >= 1260:
            continue
        ph = pdh[i]; pl = pdl[i]
        if np.isnan(ph) or np.isnan(pl):
            continue
        if (not done_hi):
            if sw_hi < 0 and high_p[i] > ph:
                sw_hi = i
            if sw_hi >= 0:
                if i - sw_hi <= 15 and close_p[i] < ph:
                    out_b[cnt] = i; out_s[cnt] = -1; cnt += 1; done_hi = True
                elif i - sw_hi > 15:
                    done_hi = True
        if (not done_lo):
            if sw_lo < 0 and low_p[i] < pl:
                sw_lo = i
            if sw_lo >= 0:
                if i - sw_lo <= 15 and close_p[i] > pl:
                    out_b[cnt] = i; out_s[cnt] = 1; cnt += 1; done_lo = True
                elif i - sw_lo > 15:
                    done_lo = True
    return out_b[:cnt], out_s[:cnt]


@njit(cache=True)
def _causal_killzone_sweep(high_p, low_p, close_p, ny_day_id, ny_mod):
    """London (02:00-05:00 NY) sweeps Asia (19:00-02:00) & closes back in <=30m; NY (07:00-10:00) sweeps London."""
    n = len(close_p)
    out_b = np.empty(n // 40 + 512, dtype=np.int64)
    out_s = np.empty(n // 40 + 512, dtype=np.int8)
    cnt = 0
    cur_d = -1
    ah = -1e18; al = 1e18; a_ok = False
    lh = -1e18; ll = 1e18; l_ok = False
    l_swh = -1; l_swl = -1; l_dh = False; l_dl = False
    n_swh = -1; n_swl = -1; n_dh = False; n_dl = False
    for i in range(n):
        d = int(ny_day_id[i]); m = int(ny_mod[i])
        if d != cur_d:
            cur_d = d
            ah = -1e18; al = 1e18; a_ok = False; lh = -1e18; ll = 1e18; l_ok = False
            l_swh = -1; l_swl = -1; l_dh = False; l_dl = False
            n_swh = -1; n_swl = -1; n_dh = False; n_dl = False
        if m >= 1140 or m < 120:
            if high_p[i] > ah: ah = high_p[i]
            if low_p[i] < al: al = low_p[i]
            a_ok = True
        elif m >= 120 and m < 300:
            if high_p[i] > lh: lh = high_p[i]
            if low_p[i] < ll: ll = low_p[i]
            l_ok = True
            if a_ok:
                if (not l_dh):
                    if l_swh < 0 and high_p[i] > ah: l_swh = i
                    if l_swh >= 0 and i > l_swh and i - l_swh <= 30 and close_p[i] < ah:
                        out_b[cnt] = i; out_s[cnt] = -1; cnt += 1; l_dh = True
                if (not l_dl):
                    if l_swl < 0 and low_p[i] < al: l_swl = i
                    if l_swl >= 0 and i > l_swl and i - l_swl <= 30 and close_p[i] > al:
                        out_b[cnt] = i; out_s[cnt] = 1; cnt += 1; l_dl = True
        elif m >= 420 and m < 600 and l_ok:
            if (not n_dh):
                if n_swh < 0 and high_p[i] > lh: n_swh = i
                if n_swh >= 0 and i > n_swh and i - n_swh <= 30 and close_p[i] < lh:
                    out_b[cnt] = i; out_s[cnt] = -1; cnt += 1; n_dh = True
            if (not n_dl):
                if n_swl < 0 and low_p[i] < ll: n_swl = i
                if n_swl >= 0 and i > n_swl and i - n_swl <= 30 and close_p[i] > ll:
                    out_b[cnt] = i; out_s[cnt] = 1; cnt += 1; n_dl = True
    return out_b[:cnt], out_s[:cnt]


@njit(cache=True)
def _causal_odd25_retouch(high_p, low_p, close_p, h1_atr, ny_day_id, ny_mins, retouch_atr: float = 1.0):
    """Odd $25 multiples ($25, $75, $125... strictly disjoint from $50!) with 1.0*H1_ATR re-arm."""
    n = len(close_p)
    out_b = np.empty(n // 20 + 1024, dtype=np.int64)
    out_s = np.empty(n // 20 + 1024, dtype=np.int8)
    cnt = 0
    lv_val = np.zeros(32, dtype=np.float64); lv_arm = np.zeros(32, dtype=np.int8); lv_n = 0
    cur_d = -1
    for i in range(1, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; lv_n = 0
        a = h1_atr[i]; c = close_p[i]
        if np.isnan(a) or a <= 0.0:
            continue
        for k in range(lv_n):
            if lv_arm[k] == 0 and abs(c - lv_val[k]) >= retouch_atr * a:
                lv_arm[k] = 1
        nm = int(ny_mins[i])
        if nm < 30 or nm >= 1260:
            continue
        pc = close_p[i - 1]
        lu = math.floor((pc - 25.0) / 50.0) * 50.0 + 75.0
        ld = math.ceil((pc - 25.0) / 50.0) * 50.0 - 25.0
        up = (high_p[i] >= lu)
        dn = (low_p[i] <= ld) and (not up)
        if not (up or dn):
            continue
        L = lu if up else ld
        sd = 1 if up else -1
        found = -1
        for k in range(lv_n):
            if abs(lv_val[k] - L) < 1e-4:
                found = k; break
        fire = False
        if found < 0:
            if lv_n < 32:
                lv_val[lv_n] = L; lv_arm[lv_n] = 0; lv_n += 1; fire = True
        elif lv_arm[found] == 1:
            lv_arm[found] = 0; fire = True
        if fire and cnt < len(out_b):
            out_b[cnt] = i; out_s[cnt] = sd; cnt += 1
    return out_b[:cnt], out_s[:cnt]


def generate_all_v3_families(data: ApexMarketData, feats: dict[str, np.ndarray]) -> tuple[dict[str, tuple[np.ndarray, np.ndarray]], dict[str, np.ndarray]]:
    """Generate all 24 strictly causal orthogonal candidate families + auxiliary arrays."""
    o = feats["open"]; h = feats["high"]; l = feats["low"]; c = feats["close"]
    a = feats["h1_atr24"]; vw = feats["ny_day_vwap"]
    ny_d = feats["ny_day_id"]; ny_mod = feats["ny_mod"]; ny_mins = feats["ny_mins"]
    utc_s = data.utc_s
    ok_win = (ny_mins >= 30) & (ny_mins < 21 * 60) & np.isfinite(a) & (a > 1e-9)

    (
        m5_end, m5_rsi14, m5_streak, m5_imp_side,
        m15_end, m15_rsi2, m15_bb_fade, m15_st_flip, m15_imp_side,
        h1_e20, h1_e50, h1_e50_slp, prev_h1_h, prev_h1_l,
        h4_e50_tr, d10_h, d10_l, d20_h, d20_l, med20_rng,
    ) = _build_v3_aux_indicators(o, h, l, c, utc_s, ny_d, ny_mod, ny_mins, a)

    aux = {"med20_rng": med20_rng, "h4_e50_tr": h4_e50_tr, "h1_e20": h1_e20, "h1_e50": h1_e50}
    fams: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    def pack(buy_mask: np.ndarray, sell_mask: np.ndarray, gap: int = 60):
        ib = np.flatnonzero(buy_mask & ok_win).astype(np.int64)
        is_ = np.flatnonzero(sell_mask & ok_win).astype(np.int64)
        bi = np.r_[ib, is_]
        sd = np.r_[np.ones(len(ib), dtype=np.int8), -np.ones(len(is_), dtype=np.int8)]
        ord_ = np.argsort(bi, kind="stable")
        bi, sd = bi[ord_], sd[ord_]
        return _causal_dedup_per_side(bi, sd, utc_s, gap) if gap > 0 else (bi, sd)

    # --- GROUP A: Trend Pullbacks (Low correlation ~0.10 with breakouts!) ---
    # F01: VWAP Pullback (60m strictly on one side -> dips to VWAP & closes back)
    dev = pd.Series(c - vw)
    above60 = dev.rolling(60, min_periods=60).min().shift(1).to_numpy() > 0.0
    below60 = dev.rolling(60, min_periods=60).max().shift(1).to_numpy() < 0.0
    fams["F01_VWAP_Pullback"] = pack((ny_mins >= 90) & above60 & (l <= vw) & (c > vw),
                                     (ny_mins >= 90) & below60 & (h >= vw) & (c < vw), gap=60)

    # F02: H1 EMA20 Trend Pullback
    with np.errstate(invalid="ignore"):
        fams["F02_H1_EMA20_PB"] = pack((h1_e20 > h1_e50) & (h1_e50_slp > 0.0) & (l <= h1_e20) & (c > h1_e20),
                                       (h1_e20 < h1_e50) & (h1_e50_slp < 0.0) & (h >= h1_e20) & (c < h1_e20), gap=60)

    # F03: VWAP Dip in H4 Trend
    with np.errstate(invalid="ignore"):
        vd = (c - vw) / a
        fams["F03_VWAP_Dip_H4"] = pack((vd <= -1.0) & (h4_e50_tr > 0), (vd >= 1.0) & (h4_e50_tr < 0), gap=60)

    # F04: M5 RSI(14) Dip in H4 Trend
    with np.errstate(invalid="ignore"):
        fams["F04_RSI_M5_H4"] = pack(m5_end & (m5_rsi14 < 25.0) & (h4_e50_tr > 0),
                                     m5_end & (m5_rsi14 > 75.0) & (h4_e50_tr < 0), gap=60)

    # F05: M15 RSI(2) Dip in H4 Trend
    with np.errstate(invalid="ignore"):
        fams["F05_RSI2_M15_H4"] = pack(m15_end & (m15_rsi2 < 10.0) & (h4_e50_tr > 0),
                                       m15_end & (m15_rsi2 > 90.0) & (h4_e50_tr < 0), gap=60)

    # F06: Failed Breakdown/Breakout (120m sweep) in H4 Trend
    pl120 = pd.Series(l).rolling(120, min_periods=120).min().shift(1).to_numpy()
    ph120 = pd.Series(h).rolling(120, min_periods=120).max().shift(1).to_numpy()
    with np.errstate(invalid="ignore"):
        fams["F06_FailBreak_H4"] = pack((l < pl120) & (c > pl120) & (h4_e50_tr > 0),
                                        (h > ph120) & (c < ph120) & (h4_e50_tr < 0), gap=60)

    # F07: Drop From NY High/Low (>= 1.5*H1_ATR) in H4 Trend
    with np.errstate(invalid="ignore"):
        fams["F07_DropHi_H4"] = pack(((feats["ny_day_high"] - c) >= 1.5 * a) & (h4_e50_tr > 0),
                                     ((c - feats["ny_day_low"]) >= 1.5 * a) & (h4_e50_tr < 0), gap=60)

    # F08: 4-bar M5 Down/Up Streak in H4 Trend
    fams["F08_Streak_M5_H4"] = pack(m5_end & (m5_streak == -4) & (h4_e50_tr > 0),
                                    m5_end & (m5_streak == 4) & (h4_e50_tr < 0), gap=60)

    # --- GROUP B: Session Ranges & Institutional Clock Momentum ---
    fams["F09_ORB_London"] = _causal_range_break(h, l, c, ny_d, ny_mod, 180, 210, 480, False)
    fams["F10_ORB_NY"] = _causal_range_break(h, l, c, ny_d, ny_mod, 570, 600, 720, False)
    fams["F11_Asia_Break"] = _causal_range_break(h, l, c, ny_d, ny_mod, 1080, 180, 660, True)

    # F12: TSMOM at fixed NY clocks (03:00, 08:00, 09:30, 13:00 NY)
    ts_b, ts_s = [], []
    for T in (180, 480, 570, 780):
        idx = np.flatnonzero(ny_mod == (T - 1))
        if len(idx) < 40:
            continue
        ser = pd.Series(c[idx], index=ny_d[idx])
        ser = ser[~ser.index.duplicated(keep="first")]
        pos = pd.Series(idx, index=ny_d[idx])
        pos = pos[~pos.index.duplicated(keep="first")]
        ret = ser.diff()
        z = ret / ret.rolling(60, min_periods=30).std().shift(1)
        ok_z = (z.abs() >= 0.5).to_numpy()
        ts_b.append(pos.to_numpy()[ok_z])
        ts_s.append(np.sign(z.to_numpy()[ok_z]).astype(np.int8))
    if ts_b:
        bi = np.concatenate(ts_b); sd = np.concatenate(ts_s)
        ord_ = np.argsort(bi, kind="stable")
        fams["F12_TSMOM_Clock"] = (bi[ord_].astype(np.int64), sd[ord_].astype(np.int8))
    else:
        fams["F12_TSMOM_Clock"] = (np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int8))

    # F13: NY Intraday Momentum (18:00 -> 10:00 NY move z >= 0.5, enter 14:30 NY)
    i10 = np.flatnonzero(ny_mod == 599)
    s10 = pd.Series(c[i10] - feats["ny_day_open"][i10], index=ny_d[i10])
    s10 = s10[~s10.index.duplicated(keep="first")]
    z10 = s10 / s10.rolling(60, min_periods=30).std().shift(1)
    ie = np.flatnonzero(ny_mod == 869)  # 14:29 close -> 14:30 NY open
    pe = pd.Series(ie, index=ny_d[ie])
    pe = pe[~pe.index.duplicated(keep="first")]
    z10_a = z10.reindex(pe.index)
    sel13 = (z10_a.abs() >= 0.5).to_numpy()
    fams["F13_NY_IntradayMom"] = (pe.to_numpy()[sel13].astype(np.int64), np.sign(z10_a.to_numpy()[sel13]).astype(np.int8))

    # F14: London PM Fix (15:00 London ≈ 10:00 NY = ny_mod 599; 60m move >= 0.5*H1_ATR follow)
    with np.errstate(invalid="ignore"):
        mv60 = (c - feats["c_lag60"]) / a
        fams["F14_FixPM_Follow"] = pack((ny_mod == 599) & (mv60 >= 0.5), (ny_mod == 599) & (mv60 <= -0.5), gap=180)

    # --- GROUP C: Compression, SMC Sweeps, BB Fade, Supertrend, Disjoint Odd $25 ---
    # F15: Compress BO (60m tight range <= 0.6*H1_ATR breakout)
    hi60 = pd.Series(h).shift(1).rolling(60, min_periods=60).max().to_numpy()
    lo60 = pd.Series(l).shift(1).rolling(60, min_periods=60).min().to_numpy()
    with np.errstate(invalid="ignore"):
        tight = (hi60 - lo60) <= 0.6 * a
        fams["F15_Compress_BO"] = pack(tight & (c > hi60), tight & (c < lo60), gap=60)

    # F16: M15 Supertrend(10,3) + ADX>=20 + H4 Trend
    fams["F16_Supertrend_ADX"] = pack(m15_end & (m15_st_flip == 1) & (h4_e50_tr > 0),
                                      m15_end & (m15_st_flip == -1) & (h4_e50_tr < 0), gap=30)

    # F17: M15 Impulse Follow
    fams["F17_M15_Impulse"] = pack(m15_end & (m15_imp_side == 1), m15_end & (m15_imp_side == -1), gap=30)

    # F18: Previous Day H/L Liquidity Sweep Fade
    fams["F18_PD_Sweep_Fade"] = _causal_pd_sweep(h, l, c, feats["pdh"], feats["pdl"], ny_d, ny_mins)

    # F19: ICT Killzone Sweep (London sweeps Asia, NY sweeps London)
    fams["F19_Killzone_Sweep"] = _causal_killzone_sweep(h, l, c, ny_d, ny_mod)

    # F20: M15 Bollinger 2.5 SD Fade (true mean reversion!)
    fams["F20_BB_Fade_M15"] = pack(m15_end & (m15_bb_fade == 1), m15_end & (m15_bb_fade == -1), gap=30)

    # F21: Odd $25 Multiples Retouch ($25, $75, $125... strictly disjoint from P5 $50!)
    fams["F21_Odd25_Retouch"] = _causal_odd25_retouch(h, l, c, a, ny_d, ny_mins, retouch_atr=1.0)

    # --- GROUP D: High-Cadence Pullback & Multi-Day/H1 Breakouts ---
    # F22: INTRA-5 Pullback (60m >= 0.3*H1_ATR, 15m same way, 5m pullback against)
    c_lag5 = pd.Series(c).shift(5).to_numpy()
    with np.errstate(invalid="ignore"):
        m60 = c - feats["c_lag60"]; m15 = c - feats["c_lag15"]; m5 = c - c_lag5
        fams["F22_INTRA5_PB"] = pack((m60 >= 0.3 * a) & (m15 > 0.0) & (m5 < 0.0),
                                     (m60 <= -0.3 * a) & (m15 < 0.0) & (m5 > 0.0), gap=30)

    # F23: Multi-Day 10d Extreme Breakout (first cross per day)
    pc = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        bu23 = ok_win & (pc < d10_h) & (c > d10_h)
        bd23 = ok_win & (pc > d10_l) & (c < d10_l)
    # 1 per side per NY day
    b23_u = pd.Series(np.flatnonzero(bu23)).groupby(ny_d[np.flatnonzero(bu23)]).first().to_numpy(dtype=np.int64) if bu23.any() else np.empty(0, dtype=np.int64)
    b23_d = pd.Series(np.flatnonzero(bd23)).groupby(ny_d[np.flatnonzero(bd23)]).first().to_numpy(dtype=np.int64) if bd23.any() else np.empty(0, dtype=np.int64)
    bi23 = np.r_[b23_u, b23_d]; sd23 = np.r_[np.ones(len(b23_u), dtype=np.int8), -np.ones(len(b23_d), dtype=np.int8)]
    ord23 = np.argsort(bi23, kind="stable")
    fams["F23_Extreme10d_BO"] = (bi23[ord23], sd23[ord23])

    # F24: Previous Completed H1 High/Low Breakout (PREVBAR, 60m cooldown)
    with np.errstate(invalid="ignore"):
        fams["F24_PrevH1_BO"] = pack((pc <= prev_h1_h) & (c > prev_h1_h),
                                     (pc >= prev_h1_l) & (c < prev_h1_l), gap=60)

    return fams, aux
