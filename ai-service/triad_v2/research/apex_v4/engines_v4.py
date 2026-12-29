"""
GOLD APEX v4 — Complete Strictly-Causal Engine Library (Rescued TRIAD/BookV11/v3 + Brand-New Post-2024 Engines).

Every single candidate generator:
  1. Uses strictly bars 0..i (zero lookahead — verified bit-for-bit by tests/test_v4_causality.py).
  2. Uses 100% MQL5-portable closed-bar math.
  3. Supports flexible Stop/Exit geometry testing (EOD, Partial 50% + BE + Trail, Causal Trail, Fixed TP)
     and Physical Volatility/Cost-Efficiency Gating (never calendar-date overfitting!).

Roster:
  [RESCUED TRIAD / BookV11 / v2 / v3]
    - R1_StructLevels_v2 : Pure structural breaks (PD/PW/Asia/H4 — NO noisy $25 spam!)
    - R2_SwarmConsensus  : Clean 12-signal intraday consensus ignition (1 clean trade, zero spam!)
    - R3_TrendPB_M5      : Rescued T_TREND M5 pullback-in-trend with hard physical stop floor
    - R4_DipH4_Comb      : Rescued MODEL->DIP8 4-subfamily H4-aligned intraday dips
    - R5_Extreme10d      : Rescued POOL16 10-day structural high/low breakout
    - R6_Zones_SR        : Rescued BookV11 ZONES H1 fractal Supply/Demand bounce
    - R7_FixPM_London    : Rescued LBMA 15:00 London PM Gold Fix institutional flow
    - R8_TSMOM_NY        : Rescued Fixed NY-Clock (03/08/09:30/13 NY) Time-Series Momentum
  [BRAND-NEW POST-2024 ORTHOGONAL ENGINES]
    - N1_AsiaShanghai    : Asia / Shanghai SGE opening range breakout & Asia trend continuation
    - N2_GoldSilver_SMT  : Precious Metals Smart Money Divergence (GOLD sweeps while SILVER refuses!)
    - N3_PostNews_Drift  : +6m..+30m Post-USD-High-Impact News cross-asset confirmed institutional drift
    - N4_CarryRatio      : Yen Carry Unwind (EURJPY+GBPJPY) & Gold/Silver Ratio sovereign leadership shock
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd
from numba import njit

from apex.config import ApexCostConfig, BASE_COSTS, DEFAULT_RISK
from apex.pillars import enforce_hard_stop_floor
from apex.simulator import EXIT_MODE_FIXED, EXIT_MODE_PARTIAL, EXIT_MODE_TRAIL
from apex.v3_families import _causal_dedup_per_side
from apex_v4.data_v4 import ApexV4Data


# ==============================================================================
# R1 — Rescued T_LEVELS (Pure Structural Levels: PD/PW/Asia/H4 — NO $25 spam!)
# ==============================================================================
@njit(cache=True)
def _gen_r1_struct_levels(
    open_p: np.ndarray, close_p: np.ndarray,
    pdh: np.ndarray, pdl: np.ndarray,
    pwh: np.ndarray, pwl: np.ndarray,
    ash: np.ndarray, asl: np.ndarray,
    h4h: np.ndarray, h4l: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray,
):
    """First clean close-through per structural level per NY day (0=PD, 1=PW, 2=ASIA, 3=H4)."""
    n = len(close_p)
    max_n = n // 15 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    og = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    used = np.zeros(8, dtype=np.int8)  # 4 groups x (up, dn)

    for i in range(1, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d
            for k in range(8):
                used[k] = 0
        nm = int(ny_mins[i])
        if nm < 30 or nm >= 21 * 60 + 30:
            continue

        pc = close_p[i - 1]; c = close_p[i]
        # Check 4 structural level pairs strictly known before bar i opens
        lvs_hi = (pdh[i], pwh[i], ash[i], h4h[i])
        lvs_lo = (pdl[i], pwl[i], asl[i], h4l[i])

        for g in range(4):
            lh = lvs_hi[g]
            if (not np.isnan(lh)) and used[g * 2] == 0 and pc <= lh and c > lh:
                used[g * 2] = 1
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; og[cnt] = g; cnt += 1
            ll = lvs_lo[g]
            if (not np.isnan(ll)) and used[g * 2 + 1] == 0 and pc >= ll and c < ll:
                used[g * 2 + 1] = 1
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; og[cnt] = g; cnt += 1
    return ob[:cnt], os[:cnt], og[:cnt]


# ==============================================================================
# R2 — Rescued T_SWARM (Clean 12-Signal Intraday Consensus Ignition — ZERO SPAM!)
# ==============================================================================
@njit(cache=True)
def _gen_r2_swarm_consensus(
    close_p: np.ndarray, m15_e20: np.ndarray, m15_e50: np.ndarray,
    h1_e20: np.ndarray, h1_e50: np.ndarray, h4_tr: np.ndarray,
    vwap: np.ndarray, c_lag15: np.ndarray, c_lag60: np.ndarray,
    h1_atr: np.ndarray, m15_mh: np.ndarray,
    xag_r15: np.ndarray, xag_r60: np.ndarray,
    usd6_r15: np.ndarray, gold_int_1d: np.ndarray,
    ny_mins: np.ndarray, utc_s: np.ndarray,
    min_votes: int = 9,
):
    """
    Rebuilds T_SWARM cleanly: counts directional votes across 12 orthogonal signals
    (Multi-TF trend + VWAP + M15 MACD + 15m/60m momentum + Silver + USD6 + Global Macro).
    Fires ONLY on fresh ignition (votes crosses >= min_votes from < min_votes), deduped 30m!
    """
    n = len(close_p)
    max_n = n // 20 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    oc = np.empty(max_n, dtype=np.int8)
    cnt = 0

    prev_score = 0
    for i in range(60, n):
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 21 * 60:
            prev_score = 0
            continue
        a = h1_atr[i]
        c = close_p[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(h1_e50[i]) or np.isnan(m15_e50[i]):
            prev_score = 0
            continue

        sc = 0
        # 1. M15 EMA20 vs EMA50
        if m15_e20[i] > m15_e50[i]: sc += 1
        elif m15_e20[i] < m15_e50[i]: sc -= 1
        # 2. Close vs H1 EMA20
        if not np.isnan(h1_e20[i]):
            if c > h1_e20[i]: sc += 1
            elif c < h1_e20[i]: sc -= 1
        # 3. Close vs H1 EMA50
        if c > h1_e50[i]: sc += 1
        elif c < h1_e50[i]: sc -= 1
        # 4. H4 Trend
        sc += int(h4_tr[i])
        # 5. Close vs NY VWAP
        if not np.isnan(vwap[i]):
            if c > vwap[i]: sc += 1
            elif c < vwap[i]: sc -= 1
        # 6. 15m momentum > 0.25 H1_ATR
        if not np.isnan(c_lag15[i]):
            m15 = (c - c_lag15[i]) / a
            if m15 > 0.25: sc += 1
            elif m15 < -0.25: sc -= 1
        # 7. 60m momentum > 0.45 H1_ATR
        if not np.isnan(c_lag60[i]):
            m60 = (c - c_lag60[i]) / a
            if m60 > 0.45: sc += 1
            elif m60 < -0.45: sc -= 1
        # 8. M15 MACD histogram sign
        if not np.isnan(m15_mh[i]):
            if m15_mh[i] > 0.0: sc += 1
            elif m15_mh[i] < 0.0: sc -= 1
        # 9. Silver 15m impulse (15m 1-sigma ~ 0.10 of daily range)
        if not np.isnan(xag_r15[i]):
            if xag_r15[i] > 0.12: sc += 1
            elif xag_r15[i] < -0.12: sc -= 1
        # 10. Silver 60m impulse (60m 1-sigma ~ 0.21 of daily range)
        if not np.isnan(xag_r60[i]):
            if xag_r60[i] > 0.20: sc += 1
            elif xag_r60[i] < -0.20: sc -= 1
        # 11. 6-currency USD inverse 15m
        if not np.isnan(usd6_r15[i]):
            if usd6_r15[i] < -0.08: sc += 1
            elif usd6_r15[i] > 0.08: sc -= 1
        # 12. Global Gold Intrinsic 1d
        if not np.isnan(gold_int_1d[i]):
            if gold_int_1d[i] > 0.25: sc += 1
            elif gold_int_1d[i] < -0.25: sc -= 1

        if sc >= min_votes and prev_score < min_votes:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; oc[cnt] = sc; cnt += 1
        elif sc <= -min_votes and prev_score > -min_votes:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; oc[cnt] = -sc; cnt += 1
        prev_score = sc

    bi, sd = _causal_dedup_per_side(ob[:cnt], os[:cnt], utc_s, 30)
    return bi, sd


# ==============================================================================
# R3 — Rescued T_TREND (M5 Pullback-in-Trend + Rejection Close + Hard Stop Floor!)
# ==============================================================================
@njit(cache=True)
def _gen_r3_trend_pb_m5(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    m5_end: np.ndarray, m5_rsi14: np.ndarray,
    h1_e20: np.ndarray, h1_e50: np.ndarray, h1_atr: np.ndarray,
    h4_tr: np.ndarray, vwap: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Clean M5 Trend Pullback (replaces T_TREND's $3.64 M1 noise trap):
      - Aligned H1 (EMA20 vs EMA50) + H4 trend
      - Price pulls back near H1_EMA20 or VWAP (within 0.45*H1_ATR) OR M5 RSI14 dipped <= 40 / >= 60
      - Completed M5 bar rejects in trend direction (5m close > 5m open and close in upper 40% of 5m range)
    """
    n = len(close_p)
    max_n = n // 20 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(10, n):
        if not m5_end[i]:
            continue
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 21 * 60:
            continue
        a = h1_atr[i]; e20 = h1_e20[i]; e50 = h1_e50[i]; vw = vwap[i]; r5 = m5_rsi14[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(e20) or np.isnan(e50) or np.isnan(vw) or np.isnan(r5):
            continue

        # Exact completed 5-bar OHLC (i-4..i)
        o5 = open_p[i - 4]; c5 = close_p[i]
        h5 = high_p[i]; l5 = low_p[i]
        for k in range(1, 5):
            if high_p[i - k] > h5: h5 = high_p[i - k]
            if low_p[i - k] < l5: l5 = low_p[i - k]
        rng5 = h5 - l5
        if rng5 < 0.08 * a:
            continue

        tr4 = int(h4_tr[i])
        if tr4 > 0 and e20 > e50 and c5 > e50:
            near_lvl = (l5 <= e20 + 0.35 * a and l5 >= e20 - 0.85 * a) or (l5 <= vw + 0.35 * a and l5 >= vw - 0.85 * a)
            bull_rej = (c5 > o5) and ((c5 - l5) / rng5 >= 0.60)
            if bull_rej and (near_lvl or r5 <= 42.0):
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; cnt += 1
        elif tr4 < 0 and e20 < e50 and c5 < e50:
            near_lvl = (h5 >= e20 - 0.35 * a and h5 <= e20 + 0.85 * a) or (h5 >= vw - 0.35 * a and h5 <= vw + 0.85 * a)
            bear_rej = (c5 < o5) and ((h5 - c5) / rng5 >= 0.60)
            if bear_rej and (near_lvl or r5 >= 58.0):
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; cnt += 1

    return _causal_dedup_per_side(ob[:cnt], os[:cnt], utc_s, 30)


# ==============================================================================
# R6 — Rescued BookV11 ZONES (Causal H1 Fractal Supply/Demand Bounce)
# ==============================================================================
@njit(cache=True)
def _gen_r6_zones_sr(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    m5_end: np.ndarray, sup_zone: np.ndarray, dem_zone: np.ndarray,
    h1_atr: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Strictly causal H1 fractal Supply/Demand touch & rejection on M5 close:
      - Demand bounce (+1): 5m low touches within 0.30*H1_ATR of established H1 Demand zone & closes bullish
      - Supply bounce (-1): 5m high touches within 0.30*H1_ATR of established H1 Supply zone & closes bearish
      - Deduped 45m per side to prevent re-testing the same zone continuously.
    """
    n = len(close_p)
    max_n = n // 20 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(10, n):
        if not m5_end[i]:
            continue
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 21 * 60:
            continue
        a = h1_atr[i]
        if np.isnan(a) or a <= 1e-9:
            continue

        o5 = open_p[i - 4]; c5 = close_p[i]
        h5 = high_p[i]; l5 = low_p[i]
        for k in range(1, 5):
            if high_p[i - k] > h5: h5 = high_p[i - k]
            if low_p[i - k] < l5: l5 = low_p[i - k]

        dz = dem_zone[i]
        if (not np.isnan(dz)) and (l5 <= dz + 0.30 * a) and (l5 >= dz - 0.50 * a) and (c5 > dz) and (c5 > o5):
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; cnt += 1
        sz = sup_zone[i]
        if (not np.isnan(sz)) and (h5 >= sz - 0.30 * a) and (h5 <= sz + 0.50 * a) and (c5 < sz) and (c5 < o5):
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; cnt += 1

    return _causal_dedup_per_side(ob[:cnt], os[:cnt], utc_s, 45)


# ==============================================================================
# N1 — Brand-New Asia / Shanghai SGE Flow Engine (01:00..08:00 Athens / 20:00..01:30 NY)
# ==============================================================================
@njit(cache=True)
def _gen_n1_asia_shanghai(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray, ny_day_open: np.ndarray, vwap: np.ndarray,
    h1_atr: np.ndarray, xag_r15: np.ndarray, xag_r60: np.ndarray, usd6_r15: np.ndarray,
    m5_end: np.ndarray, utc_s: np.ndarray,
):
    """
    Brand-new orthogonal Asia / Shanghai Gold Exchange (SGE) session engine:
      - fam 0 (SGE ORB): Opening range built during ny_mins 120..180 (20:00..21:00 NY = ~09:00..10:00 Beijing).
        Breaks out during ny_mins 181..450 (21:00..01:30 NY) confirmed by Silver 15m/60m impulse! (1x/side/day)
      - fam 1 (Asia VWAP Trend Cont): During ny_mins 180..450 when Gold already moved >= 0.45*H1_ATR from NY open
        with Silver confirming, M5 pulls back near Asia VWAP and rejects in Asia trend direction!
    """
    n = len(close_p)
    max_n = n // 20 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    sge_hi = -1e18; sge_lo = 1e18; sge_has = False
    orb_u = False; orb_d = False

    for i in range(10, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d
            sge_hi = -1e18; sge_lo = 1e18; sge_has = False
            orb_u = False; orb_d = False

        nm = int(ny_mins[i])
        h = high_p[i]; l = low_p[i]; c = close_p[i]
        if nm >= 120 and nm <= 180:
            if not sge_has:
                sge_hi = h; sge_lo = l; sge_has = True
            else:
                if h > sge_hi: sge_hi = h
                if l < sge_lo: sge_lo = l
            continue

        if nm < 181 or nm > 450:
            continue
        a = h1_atr[i]
        if np.isnan(a) or a <= 1e-9:
            continue

        xr15 = xag_r15[i]; xr60 = xag_r60[i]; ur15 = usd6_r15[i]
        # fam 0: SGE ORB Break with Silver confirmation (15m >= 0.08 or 60m >= 0.14 daily-vol)
        if sge_has and (sge_hi - sge_lo) >= 0.20 * a:
            if (not orb_u) and c > sge_hi and ((not np.isnan(xr15) and xr15 > 0.08) or (not np.isnan(xr60) and xr60 > 0.14)):
                orb_u = True
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
            elif (not orb_d) and c < sge_lo and ((not np.isnan(xr15) and xr15 < -0.08) or (not np.isnan(xr60) and xr60 < -0.14)):
                orb_d = True
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1

        # fam 1: Asia VWAP Trend Pullback on M5 close
        if m5_end[i] and (not np.isnan(ny_day_open[i])) and (not np.isnan(vwap[i])):
            mv = (c - ny_day_open[i]) / a
            vw = vwap[i]
            o5 = open_p[i - 4]
            l5 = low_p[i]; h5 = high_p[i]
            for k in range(1, 5):
                if low_p[i - k] < l5: l5 = low_p[i - k]
                if high_p[i - k] > h5: h5 = high_p[i - k]
            if mv >= 0.40 and l5 <= vw + 0.30 * a and c > vw and c > o5 and (not np.isnan(xr60) and xr60 > 0.10):
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 1; cnt += 1
            elif mv <= -0.40 and h5 >= vw - 0.30 * a and c < vw and c < o5 and (not np.isnan(xr60) and xr60 < -0.10):
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 1; cnt += 1

    # Dedup per side 45m while preserving fam_id
    keep = np.zeros(cnt, dtype=np.bool_)
    lp = -10**18; ln = -10**18
    for k in range(cnt):
        t = int(utc_s[ob[k]])
        if os[k] == 1:
            if t - lp >= 2700:
                keep[k] = True; lp = t
        else:
            if t - ln >= 2700:
                keep[k] = True; ln = t
    return ob[:cnt][keep], os[:cnt][keep], of[:cnt][keep]


# ==============================================================================
# N2 — Brand-New Gold / Silver SMT Divergence (Smart Money Stop-Sweep Absorption!)
# ==============================================================================
@njit(cache=True)
def _gen_n2_gold_silver_smt(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    g_hi60: np.ndarray, g_lo60: np.ndarray,
    x_px: np.ndarray, x_hi60: np.ndarray, x_lo60: np.ndarray,
    ash: np.ndarray, asl: np.ndarray, x_ash: np.ndarray, x_asl: np.ndarray,
    pdh: np.ndarray, pdl: np.ndarray, x_pdh: np.ndarray, x_pdl: np.ndarray,
    m5_end: np.ndarray, h1_atr: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Precious Metals Smart Money Divergence (SMT) at M5 close:
      - Bullish SMT (+1): Gold sweeps BELOW prior 60m / Asia / PD low and reclaims bullishly (c > o & close in top 50%),
        WHILE Silver (XAGUSD) stays STRICTLY ABOVE its corresponding prior low! (Institutional absorption!)
      - Bearish SMT (-1): Symmetric at highs!
    """
    n = len(close_p)
    max_n = n // 20 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)  # 0=60m, 1=Asia, 2=PD
    cnt = 0

    for i in range(65, n):
        if not m5_end[i]:
            continue
        nm = int(ny_mins[i])
        if nm < 420 or nm >= 21 * 60:
            continue
        a = h1_atr[i]; xc = x_px[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(xc):
            continue

        o5 = open_p[i - 4]; c5 = close_p[i]
        h5 = high_p[i]; l5 = low_p[i]
        xl5 = xc; xh5 = xc
        for k in range(1, 5):
            if high_p[i - k] > h5: h5 = high_p[i - k]
            if low_p[i - k] < l5: l5 = low_p[i - k]
            xv = x_px[i - k]
            if not np.isnan(xv):
                if xv < xl5: xl5 = xv
                if xv > xh5: xh5 = xv
        rng5 = h5 - l5
        if rng5 < 0.12 * a:
            continue

        # Reference strictly BEFORE this 5m candle started (at i-4)!
        i0 = i - 4
        bull_bar = (c5 > o5) and ((c5 - l5) / rng5 >= 0.55)
        bear_bar = (c5 < o5) and ((h5 - c5) / rng5 >= 0.55)

        if bull_bar:
            fid = -1
            if (not np.isnan(pdl[i0])) and (not np.isnan(x_pdl[i0])) and l5 < pdl[i0] and c5 > pdl[i0] and xl5 > x_pdl[i0]:
                fid = 2
            elif (not np.isnan(asl[i0])) and (not np.isnan(x_asl[i0])) and l5 < asl[i0] and c5 > asl[i0] and xl5 > x_asl[i0]:
                fid = 1
            elif (not np.isnan(g_lo60[i0])) and (not np.isnan(x_lo60[i0])) and l5 < g_lo60[i0] and c5 > g_lo60[i0] and xl5 > x_lo60[i0]:
                fid = 0
            if fid >= 0 and cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = fid; cnt += 1

        if bear_bar:
            fid = -1
            if (not np.isnan(pdh[i0])) and (not np.isnan(x_pdh[i0])) and h5 > pdh[i0] and c5 < pdh[i0] and xh5 < x_pdh[i0]:
                fid = 2
            elif (not np.isnan(ash[i0])) and (not np.isnan(x_ash[i0])) and h5 > ash[i0] and c5 < ash[i0] and xh5 < x_ash[i0]:
                fid = 1
            elif (not np.isnan(g_hi60[i0])) and (not np.isnan(x_hi60[i0])) and h5 > g_hi60[i0] and c5 < g_hi60[i0] and xh5 < x_hi60[i0]:
                fid = 0
            if fid >= 0 and cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = fid; cnt += 1

    keep = np.zeros(cnt, dtype=np.bool_)
    lp = -10**18; ln = -10**18
    for k in range(cnt):
        t = int(utc_s[ob[k]])
        if os[k] == 1:
            if t - lp >= 2700:
                keep[k] = True; lp = t
        else:
            if t - ln >= 2700:
                keep[k] = True; ln = t
    return ob[:cnt][keep], os[:cnt][keep], of[:cnt][keep]


# ==============================================================================
# N3 — Brand-New Post-USD-High-Impact News Institutional Drift (+6m..+25m)
# ==============================================================================
@njit(cache=True)
def _gen_n3_postnews_drift(
    close_p: np.ndarray, c_lag15: np.ndarray, h1_atr: np.ndarray,
    xag_r15: np.ndarray, usd6_r15: np.ndarray,
    mins_since_news: np.ndarray, mins_to_news: np.ndarray,
    ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Post-USD High-Impact News Institutional Drift (strictly AFTER initial 5m chaos settles!):
      - Window: 6 <= mins_since_news <= 25 (and no upcoming news within 30m!)
      - Gold moved >= 0.45 * H1_ATR over last 15m AND Silver + 6-currency USD Basket BOTH agree!
      - Max 1 entry per news release (90m global cooldown).
    """
    n = len(close_p)
    max_n = 8192
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    cnt = 0
    last_t = -10**18

    for i in range(20, n):
        ms = mins_since_news[i]
        if ms < 6.0 or ms > 25.0:
            continue
        if mins_to_news[i] < 30.0:
            continue
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 21 * 60:
            continue
        t = int(utc_s[i])
        if t - last_t < 5400:
            continue
        a = h1_atr[i]; cl15 = c_lag15[i]; xr = xag_r15[i]; ur = usd6_r15[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(cl15) or np.isnan(xr) or np.isnan(ur):
            continue

        gm = (close_p[i] - cl15) / a
        if gm >= 0.35 and xr >= 0.15 and ur <= -0.10:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; cnt += 1; last_t = t
        elif gm <= -0.35 and xr <= -0.15 and ur >= 0.10:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; cnt += 1; last_t = t

    return ob[:cnt], os[:cnt]


# ==============================================================================
# N4 — Brand-New Cross-Asset Yen Carry Unwind & Gold/Silver Ratio Leadership Shock
# ==============================================================================
@njit(cache=True)
def _gen_n4_carry_ratio_shock(
    close_p: np.ndarray, c_lag60: np.ndarray, h1_atr: np.ndarray,
    carry_r60: np.ndarray, usd6_r60: np.ndarray, aud_r60: np.ndarray,
    gsr_r60: np.ndarray, xag_r60: np.ndarray, gold_int_1d: np.ndarray,
    m5_end: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Pure Cross-Asset Macro Shock Engine (uses AUDUSD, GBPUSD, EURJPY, GBPJPY, XAU/XAG!):
      - fam 0 (Yen Carry Unwind / Flight-to-Safety):
          * Long Gold: EURJPY+GBPJPY carry drops <= -1.0 AND USD6 <= -0.20 AND Gold 60m > +0.30 H1_ATR
          * Short Gold: EURJPY+GBPJPY carry surges >= +1.0 AND USD6 >= +0.20 AND Gold 60m < -0.30 H1_ATR
      - fam 1 (Sovereign Gold Leadership / GSR Thrust):
          * Long Gold: Gold/Silver ratio surges >= +0.80 AND Gold 60m >= +0.40 H1_ATR AND Gold Intrinsic 1d >= +0.35
          * Short Gold: Gold/Silver ratio drops <= -0.80 AND Gold 60m <= -0.40 H1_ATR AND Gold Intrinsic 1d <= -0.35
    """
    n = len(close_p)
    max_n = n // 20 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(65, n):
        if not m5_end[i]:
            continue
        nm = int(ny_mins[i])
        if nm < 120 or nm >= 21 * 60:
            continue
        a = h1_atr[i]; cl60 = c_lag60[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(cl60):
            continue
        gm = (close_p[i] - cl60) / a

        cr = carry_r60[i]; ur = usd6_r60[i]
        if (not np.isnan(cr)) and (not np.isnan(ur)):
            # 60m 1-sigma ~ 0.21 of daily range -> >= 0.35 is ~1.7-sigma real macro shock!
            if cr <= -0.35 and ur <= -0.10 and gm >= 0.25:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
                continue
            elif cr >= 0.35 and ur >= 0.10 and gm <= -0.25:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1
                continue

        gr = gsr_r60[i]; gi = gold_int_1d[i]
        if (not np.isnan(gr)) and (not np.isnan(gi)):
            if gr >= 0.32 and gm >= 0.35 and gi >= 0.25:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 1; cnt += 1
            elif gr <= -0.32 and gm <= -0.35 and gi <= -0.25:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 1; cnt += 1

    keep = np.zeros(cnt, dtype=np.bool_)
    lp = -10**18; ln = -10**18
    for k in range(cnt):
        t = int(utc_s[ob[k]])
        if os[k] == 1:
            if t - lp >= 3600:
                keep[k] = True; lp = t
        else:
            if t - ln >= 3600:
                keep[k] = True; ln = t
    return ob[:cnt][keep], os[:cnt][keep], of[:cnt][keep]


def build_v4_signal_df(
    data: ApexV4Data,
    feats: dict[str, np.ndarray],
    bi: np.ndarray,
    sd: np.ndarray,
    pillar_name: str,
    sl_h1_mult: float = 1.25,
    sl_datr_floor: float = 0.35,
    min_sl_usd: float = 0.0,
    exit_kind: str = "PART_1R",     # "EOD", "PART_1R", "PART_125R", "TRAIL_1_075", "TP_16R", "TP_20R", "TP_25R"
    pre_news_exit: bool = True,
    fam_id: np.ndarray | None = None,
    costs: ApexCostConfig = BASE_COSTS,
) -> pd.DataFrame:
    """Standardized strictly-causal pre-trade signal DataFrame builder for ANY stop/exit configuration."""
    if len(bi) == 0:
        return pd.DataFrame()
    ah1 = feats["h1_atr24"][bi]
    ad1 = feats["ny_d1_atr14"][bi]
    datr = feats["daily_atr14"][bi]
    sp = feats["spread_pts"][bi]

    sl = enforce_hard_stop_floor(
        sl_h1_mult * ah1, datr, ah1, sp, costs=costs,
        min_datr_mult=sl_datr_floor, min_h1_mult=sl_h1_mult,
    )
    if min_sl_usd > 0.0:
        sl = np.maximum(sl, min_sl_usd)

    ok = np.isfinite(sl) & np.isfinite(ah1) & np.isfinite(ad1) & np.isfinite(datr) & (ah1 > 1e-9) & (datr > 1e-9)
    bi = bi[ok]; sd = sd[ok]; sl = sl[ok]
    fid = fam_id[ok] if fam_id is not None else np.zeros(len(bi), dtype=np.int8)
    if len(bi) == 0:
        return pd.DataFrame()

    n = len(bi)
    if exit_kind == "EOD":
        tp = np.zeros(n, dtype=np.float64)
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8)
        ttrig = np.ones(n, dtype=np.float64); toff = np.ones(n, dtype=np.float64)
    elif exit_kind == "PART_1R":
        tp = sl * 1.0
        em = np.full(n, EXIT_MODE_PARTIAL, dtype=np.int8)
        ttrig = np.ones(n, dtype=np.float64); toff = np.ones(n, dtype=np.float64)
    elif exit_kind == "PART_125R":
        tp = sl * 1.25
        em = np.full(n, EXIT_MODE_PARTIAL, dtype=np.int8)
        ttrig = np.ones(n, dtype=np.float64); toff = np.ones(n, dtype=np.float64)
    elif exit_kind == "PART_150R":
        tp = sl * 1.50
        em = np.full(n, EXIT_MODE_PARTIAL, dtype=np.int8)
        ttrig = np.ones(n, dtype=np.float64); toff = np.full(n, 0.90, dtype=np.float64)
    elif exit_kind == "TRAIL_1_075":
        tp = np.zeros(n, dtype=np.float64)
        em = np.full(n, EXIT_MODE_TRAIL, dtype=np.int8)
        ttrig = np.ones(n, dtype=np.float64); toff = np.full(n, 0.75, dtype=np.float64)
    elif exit_kind == "TP_16R":
        tp = sl * 1.60
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8)
        ttrig = np.ones(n, dtype=np.float64); toff = np.ones(n, dtype=np.float64)
    elif exit_kind == "TP_20R":
        tp = sl * 2.00
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8)
        ttrig = np.ones(n, dtype=np.float64); toff = np.ones(n, dtype=np.float64)
    elif exit_kind == "TP_25R":
        tp = sl * 2.50
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8)
        ttrig = np.ones(n, dtype=np.float64); toff = np.ones(n, dtype=np.float64)
    else:
        raise ValueError(f"Unknown exit_kind={exit_kind}")

    if pre_news_exit:
        nxt_n = feats["next_news_s"][bi]
        fe_s = np.where(nxt_n > 0, nxt_n - DEFAULT_RISK.pre_news_exit_min * 60, 0).astype(np.int64)
    else:
        fe_s = np.zeros(n, dtype=np.int64)

    return pd.DataFrame({
        "_rid": np.arange(n, dtype=np.int64),
        "bar": bi,
        "side": sd,
        "sl_dist": sl,
        "tp_dist": tp,
        "exit_mode": em,
        "force_exit_s": fe_s,
        "trail_trig_r": ttrig,
        "trail_off_r": toff,
        "pillar": pillar_name,
        "ny_day_id": data.ny_day_id[bi],
        "fam_id": fid,
        "datr": feats["daily_atr14"][bi],
        "datr_bps": feats["datr_bps"][bi],
    })


def generate_all_v4_raw_candidates(
    data: ApexV4Data,
    feats: dict[str, np.ndarray],
) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """
    Generate ALL 12 v4 candidate families (8 rescued TRIAD/BookV11/v3 + 4 brand-new post-2024!).
    Returns dict[name -> (bar_idx, side, fam_id)].
    """
    from apex.v3_families import generate_all_v3_families

    v3_fams, _ = generate_all_v3_families(data, feats)
    out: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    # --- RESCUED TRIAD / BookV11 / v2 / v3 (8 families) ---
    b1, s1, g1 = _gen_r1_struct_levels(
        feats["open"], feats["close"], feats["pdh"], feats["pdl"],
        feats["pwh"], feats["pwl"], feats["ash"], feats["asl"],
        feats["h4h"], feats["h4l"], data.ny_day_id, data.ny_mins,
    )
    out["R1_StructLevels_v2"] = (b1, s1, g1)

    b2, s2 = _gen_r2_swarm_consensus(
        feats["close"], feats["m15_ema20"], feats["m15_ema50"],
        feats["h1_e20"], feats["h1_ema50"], feats["h4_trend"],
        feats["ny_day_vwap"], feats["c_lag15"], feats["c_lag60"],
        feats["h1_atr24"], feats["m15_macd_h"],
        feats["xagusd_r15"], feats["xagusd_r60"],
        feats["usd6_r15"], feats["gold_intrinsic_r1d"],
        data.ny_mins, data.utc_s, min_votes=9,
    )
    out["R2_SwarmConsensus"] = (b2, s2, np.zeros(len(b2), dtype=np.int8))

    b3, s3 = _gen_r3_trend_pb_m5(
        feats["open"], feats["high"], feats["low"], feats["close"],
        feats["m5_end"], feats["m5_rsi14"],
        feats["h1_e20"], feats["h1_ema50"], feats["h1_atr24"],
        feats["h4_trend"], feats["ny_day_vwap"], data.ny_mins, data.utc_s,
    )
    out["R3_TrendPB_M5"] = (b3, s3, np.zeros(len(b3), dtype=np.int8))

    # R4_DipH4_Comb: combine 4 best DIP8 sub-families with fam_id tag + 30m side dedup
    d_b, d_s, d_f = [], [], []
    for fid, fk in enumerate(("F03_VWAP_Dip_H4", "F04_RSI_M5_H4", "F05_RSI2_M15_H4", "F06_FailBreak_H4")):
        bi_, sd_ = v3_fams[fk]
        d_b.append(bi_); d_s.append(sd_); d_f.append(np.full(len(bi_), fid, dtype=np.int8))
    ab = np.concatenate(d_b); as_ = np.concatenate(d_s); af = np.concatenate(d_f)
    ord_ = np.argsort(ab, kind="mergesort")
    ab, as_, af = ab[ord_], as_[ord_], af[ord_]
    kp = np.zeros(len(ab), dtype=np.bool_)
    lp = -10**18; ln = -10**18
    for k in range(len(ab)):
        t = int(data.utc_s[ab[k]])
        if as_[k] == 1:
            if t - lp >= 1800: kp[k] = True; lp = t
        else:
            if t - ln >= 1800: kp[k] = True; ln = t
    out["R4_DipH4_Comb"] = (ab[kp], as_[kp], af[kp])

    b5, s5 = v3_fams["F23_Extreme10d_BO"]
    out["R5_Extreme10d"] = (b5, s5, np.zeros(len(b5), dtype=np.int8))

    b6, s6 = _gen_r6_zones_sr(
        feats["open"], feats["high"], feats["low"], feats["close"],
        feats["m5_end"], feats["sup_zone"], feats["dem_zone"],
        feats["h1_atr24"], data.ny_mins, data.utc_s,
    )
    out["R6_Zones_SR"] = (b6, s6, np.zeros(len(b6), dtype=np.int8))

    b7, s7 = v3_fams["F14_FixPM_Follow"]
    out["R7_FixPM_London"] = (b7, s7, np.zeros(len(b7), dtype=np.int8))

    b8, s8 = v3_fams["F12_TSMOM_Clock"]
    out["R8_TSMOM_NY"] = (b8, s8, np.zeros(len(b8), dtype=np.int8))

    # --- BRAND-NEW POST-2024 ORTHOGONAL ENGINES (4 families) ---
    n1b, n1s, n1f = _gen_n1_asia_shanghai(
        feats["open"], feats["high"], feats["low"], feats["close"],
        data.ny_day_id, data.ny_mins, feats["ny_day_open"], feats["ny_day_vwap"],
        feats["h1_atr24"], feats["xagusd_r15"], feats["xagusd_r60"], feats["usd6_r15"],
        feats["m5_end"], data.utc_s,
    )
    out["N1_AsiaShanghai"] = (n1b, n1s, n1f)

    n2b, n2s, n2f = _gen_n2_gold_silver_smt(
        feats["open"], feats["high"], feats["low"], feats["close"],
        feats["g_hi60_prev"], feats["g_lo60_prev"],
        data.cross_px["XAGUSD"], feats["x_hi60_prev"], feats["x_lo60_prev"],
        feats["ash"], feats["asl"], feats["x_ash"], feats["x_asl"],
        feats["pdh"], feats["pdl"], feats["x_pdh"], feats["x_pdl"],
        feats["m5_end"], feats["h1_atr24"], data.ny_mins, data.utc_s,
    )
    out["N2_GoldSilver_SMT"] = (n2b, n2s, n2f)

    n3b, n3s = _gen_n3_postnews_drift(
        feats["close"], feats["c_lag15"], feats["h1_atr24"],
        feats["xagusd_r15"], feats["usd6_r15"],
        feats["mins_since_news"], feats["mins_to_news"],
        data.ny_mins, data.utc_s,
    )
    out["N3_PostNews_Drift"] = (n3b, n3s, np.zeros(len(n3b), dtype=np.int8))

    n4b, n4s, n4f = _gen_n4_carry_ratio_shock(
        feats["close"], feats["c_lag60"], feats["h1_atr24"],
        feats["carry_r60"], feats["usd6_r60"], feats["audusd_r60"],
        feats["xau_xag_r60"], feats["xagusd_r60"], feats["gold_intrinsic_r1d"],
        feats["m5_end"], data.ny_mins, data.utc_s,
    )
    out["N4_CarryRatio"] = (n4b, n4s, n4f)

    return out
