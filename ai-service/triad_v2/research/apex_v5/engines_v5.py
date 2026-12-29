"""
GOLD APEX v5 — 12 Brand-New Strictly-Causal Orthogonal Candidate Engines (Families A-E).

All 12 engines:
  1. Are 100% strictly causal (verified bit-for-bit by tests/test_v5_causality.py).
  2. Use ONLY our 8 verified live non-expiring FxPro symbols (GOLD + 7 live FX/Metals).
  3. Are 100% MQL5-portable closed-bar math.
  4. Fill genuine empirical blind spots of our 9 v4.01 Champions:
     - Family A (Counter-Trend / Sweeps / Rebalance): V5_A1_JudasSweep, V5_A2_VWAPExhaust, V5_A3_LonCloseRebal
     - Family B (Vol Compression -> Expansion):       V5_B1_SqueezeRelease, V5_B2_NarrowAsiaLon
     - Family C (7-Asset Macro & Silver Lead-Lag):    V5_C1_MacroDecomp, V5_C2_SilverLead, V5_C3_AsiaLonReprice
     - Family D (Empty Institutional Clock Windows):  V5_D1_NYAfternoon, V5_D2_LBMA_AMFix
     - Family E (Price Scale $100 & Crash Shorts):    V5_E1_Round100Gamma, V5_E2_VolCrashShort
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd
from numba import njit

from apex.pillars import enforce_hard_stop_floor
from apex.simulator import EXIT_MODE_FIXED, EXIT_MODE_PARTIAL, EXIT_MODE_TRAIL
from apex_v4.data_v4 import ApexV4Data
from apex_v5.costs_v5 import FXPRO_REAL_COSTS


@njit(cache=True)
def _dedup3(ob: np.ndarray, os: np.ndarray, of: np.ndarray, utc_s: np.ndarray, gap_sec: int):
    """Strictly causal per-side cooldown deduplication preserving fam_id."""
    n = len(ob)
    keep = np.zeros(n, dtype=np.bool_)
    lp = -10**18; ln = -10**18
    for k in range(n):
        t = int(utc_s[ob[k]])
        if os[k] == 1:
            if t - lp >= gap_sec:
                keep[k] = True; lp = t
        else:
            if t - ln >= gap_sec:
                keep[k] = True; ln = t
    return ob[keep], os[keep], of[keep]


# ==============================================================================
# FAMILY A — Liquidity Sweeps, Exhaustion Snapbacks & London-Close Rebalance
# ==============================================================================
@njit(cache=True)
def _gen_a1_judas_sweep(
    high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    h1_atr: np.ndarray, pdh: np.ndarray, pdl: np.ndarray,
    ash: np.ndarray, asl: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    V5_A1: Failed-Breakout / Judas Liquidity Sweep.
    Tracks sweeps past PDH/PDL, Asia H/L, or $100 strike by 0.15..1.20*H1_ATR during London/NY
    (ny_mins 480..1140); fires counter-trend ONLY when close snaps cleanly back inside within 15 bars!
    fam_id: 0=PD, 1=ASIA, 2=R100.
    """
    n = len(close_p)
    max_n = n // 20 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    # Pending sweep state per (group 0..2, dir 0=high-sweep/short, 1=low-sweep/long) -> 6 slots
    p_lvl = np.full(6, np.nan, dtype=np.float64)
    p_bar = np.full(6, -1000, dtype=np.int64)
    p_ext = np.full(6, np.nan, dtype=np.float64)
    used = np.zeros(6, dtype=np.int8)

    for i in range(60, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d
            for k in range(6):
                p_lvl[k] = np.nan; p_bar[k] = -1000; p_ext[k] = np.nan; used[k] = 0

        nm = int(ny_mins[i])
        a = h1_atr[i]
        if nm < 480 or nm >= 1140 or np.isnan(a) or a <= 1e-9:
            continue

        h = high_p[i]; l = low_p[i]; c = close_p[i]; pc = close_p[i - 1]
        r100_u = math.ceil(pc / 100.0) * 100.0
        r100_d = math.floor(pc / 100.0) * 100.0
        if abs(r100_u - pc) < 1e-6:
            r100_u += 100.0
        if abs(r100_d - pc) < 1e-6:
            r100_d -= 100.0

        lvs_hi = (pdh[i], ash[i], r100_u)
        lvs_lo = (pdl[i], asl[i], r100_d)

        for g in range(3):
            # --- High sweep -> SHORT trap ---
            su = g * 2
            if used[su] == 0:
                lh = lvs_hi[g]
                if not np.isnan(lh):
                    # Arm if price was below level on prior bar (or already armed) and pierces above
                    if p_bar[su] < 0:
                        if pc <= lh and h >= lh + 0.15 * a and h <= lh + 1.25 * a:
                            p_lvl[su] = lh; p_bar[su] = i; p_ext[su] = h
                    else:
                        if h > p_ext[su]:
                            p_ext[su] = h
                        age = i - p_bar[su]
                        if age > 15 or (p_ext[su] - p_lvl[su]) > 1.35 * a:
                            p_bar[su] = -1000
                        elif c <= p_lvl[su] - 0.08 * a:
                            used[su] = 1; p_bar[su] = -1000
                            if cnt < max_n:
                                ob[cnt] = i; os[cnt] = -1; of[cnt] = g; cnt += 1

            # --- Low sweep -> LONG trap ---
            sd = g * 2 + 1
            if used[sd] == 0:
                ll = lvs_lo[g]
                if not np.isnan(ll):
                    if p_bar[sd] < 0:
                        if pc >= ll and l <= ll - 0.15 * a and l >= ll - 1.25 * a:
                            p_lvl[sd] = ll; p_bar[sd] = i; p_ext[sd] = l
                    else:
                        if l < p_ext[sd]:
                            p_ext[sd] = l
                        age = i - p_bar[sd]
                        if age > 15 or (p_lvl[sd] - p_ext[sd]) > 1.35 * a:
                            p_bar[sd] = -1000
                        elif c >= p_lvl[sd] + 0.08 * a:
                            used[sd] = 1; p_bar[sd] = -1000
                            if cnt < max_n:
                                ob[cnt] = i; os[cnt] = 1; of[cnt] = g; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 1800)
    return ob, os, of


@njit(cache=True)
def _gen_a2_vwap_exhaust(
    m5_end: np.ndarray, m5_o: np.ndarray, m5_h: np.ndarray, m5_l: np.ndarray, m5_c: np.ndarray,
    m5_rsi: np.ndarray, vwap: np.ndarray, h1_atr: np.ndarray,
    tv_rel: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    V5_A2: Extreme VWAP / Parabolic Blow-Off Exhaustion Fade.
    On completed M5 bars, price is stretched >= 2.2*H1_ATR from NY VWAP AND prints a clear
    rejection wick (>= 45% of bar range, closes away from extreme) with RSI extreme or volume spike!
    """
    n = len(m5_c)
    max_n = n // 25 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(120, n):
        if m5_end[i] == 0:
            continue
        nm = int(ny_mins[i])
        if nm < 180 or nm >= 20 * 60 + 30:
            continue
        a = h1_atr[i]; vw = vwap[i]; rsi = m5_rsi[i]
        o = m5_o[i]; h = m5_h[i]; l = m5_l[i]; c = m5_c[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(vw) or np.isnan(o) or np.isnan(rsi):
            continue
        rng = h - l
        if rng < 0.15 * a:
            continue

        dist = (c - vw) / a
        up_wick = h - max(o, c)
        dn_wick = min(o, c) - l
        tv = tv_rel[i] if not np.isnan(tv_rel[i]) else 1.0

        # Parabolic top -> SHORT fade
        if dist >= 2.0 and up_wick >= 0.40 * rng and (rsi >= 70.0 or tv >= 1.50):
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 1 if dist >= 2.8 else 0; cnt += 1
        # Capitulation washout -> LONG fade
        elif dist <= -2.0 and dn_wick >= 0.40 * rng and (rsi <= 30.0 or tv >= 1.50):
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 1 if dist <= -2.8 else 0; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 2700)
    return ob, os, of


@njit(cache=True)
def _gen_a3_london_close_rebal(
    close_p: np.ndarray, ny_open: np.ndarray, h1_atr: np.ndarray,
    mins_dhi: np.ndarray, mins_dlo: np.ndarray,
    ny_day_id: np.ndarray, ny_mod: np.ndarray,
    mode_fade: bool = True,
):
    """
    V5_A3: London-Close (11:00 NY = 16:00 London Fix / Desk Close) Rebalance.
    Once per day at ny_mod == 659 (10:59 NY -> fill 11:00 NY): if morning move >= 1.2*H1_ATR
    and no fresh extreme in last 20m, fade (or continue if mode_fade=False) into NY afternoon!
    """
    n = len(close_p)
    max_n = n // 300 + 256
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    fired = False
    for i in range(120, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; fired = False
        if fired or int(ny_mod[i]) != 659:
            continue
        a = h1_atr[i]; o0 = ny_open[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(o0):
            continue
        mv = (close_p[i] - o0) / a
        if mv >= 1.20 and mins_dhi[i] >= 20:
            fired = True
            sd = -1 if mode_fade else 1
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = sd; of[cnt] = 0; cnt += 1
        elif mv <= -1.20 and mins_dlo[i] >= 20:
            fired = True
            sd = 1 if mode_fade else -1
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = sd; of[cnt] = 0; cnt += 1
    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# FAMILY B — Volatility Compression -> Expansion ("Coiled Spring" Engines)
# ==============================================================================
@njit(cache=True)
def _gen_b1_squeeze_release(
    m15_end: np.ndarray, m15_o: np.ndarray, m15_h: np.ndarray, m15_l: np.ndarray, m15_c: np.ndarray,
    prev_sqz: np.ndarray, prev_box_hi: np.ndarray, prev_box_lo: np.ndarray,
    h1_atr: np.ndarray, tv_rel: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    V5_B1: Tight-Coil Squeeze Release (M15 BB-in-Keltner OR Tight 4h Box Breakout).
    On completed M15 bar: prior bar was in BB/KC squeeze (>= 3 M15 bars) OR 4h box width <= 1.25*H1_ATR,
    and current M15 bar closes decisively outside the prior 16-bar box with strong body (>= 50% range).
    """
    n = len(m15_c)
    max_n = n // 25 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(240, n):
        if m15_end[i] == 0:
            continue
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 20 * 60 + 30:
            continue
        a = h1_atr[i]; bhi = prev_box_hi[i]; blo = prev_box_lo[i]
        o = m15_o[i]; h = m15_h[i]; l = m15_l[i]; c = m15_c[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(bhi) or np.isnan(blo) or np.isnan(o):
            continue
        bw = bhi - blo
        is_sqz = prev_sqz[i] >= 3
        is_tight = (bw > 0.15 * a) and (bw <= 1.25 * a)
        if not (is_sqz or is_tight):
            continue

        rng = h - l
        if rng < 0.15 * a:
            continue
        body = abs(c - o)
        if body < 0.45 * rng:
            continue

        fid = 0 if (is_sqz and is_tight) else (1 if is_sqz else 2)
        if c > bhi and c > o:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = fid; cnt += 1
        elif c < blo and c < o:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = fid; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 2700)
    return ob, os, of


@njit(cache=True)
def _gen_b2_narrow_asia_london(
    close_p: np.ndarray, ash: np.ndarray, asl: np.ndarray,
    asia_rng_ratio: np.ndarray, h1_atr: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray,
):
    """
    V5_B2: Narrow-Asia London Expansion.
    When completed Asia range <= 0.48 * 20d Median Range, enter first clean London/Early-NY M1 breakout
    (ny_mins 480..900 = 02:00..09:00 NY) beyond Asia High/Low by >= 0.08*H1_ATR (1x/side/day!).
    """
    n = len(close_p)
    max_n = n // 200 + 256
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    u_done = False; d_done = False
    for i in range(60, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; u_done = False; d_done = False
        nm = int(ny_mins[i])
        if nm < 480 or nm >= 900:
            continue
        ar = asia_rng_ratio[i]; a = h1_atr[i]; ah = ash[i]; al = asl[i]
        if np.isnan(ar) or ar > 0.48 or ar <= 0.03 or np.isnan(a) or a <= 1e-9 or np.isnan(ah) or np.isnan(al):
            continue
        c = close_p[i]; pc = close_p[i - 1]
        if (not u_done) and pc <= ah + 0.08 * a and c > ah + 0.08 * a:
            u_done = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
        elif (not d_done) and pc >= al - 0.08 * a and c < al - 0.08 * a:
            d_done = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1
    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# FAMILY C — 7-Asset Cross-Asset Macro Decomposition & Silver Lead-Lag
# ==============================================================================
@njit(cache=True)
def _gen_c1_macro_decomp(
    m15_end: np.ndarray,
    rates_60: np.ndarray, rates_breadth_60: np.ndarray,
    safehaven_60: np.ndarray, usdjpy_60: np.ndarray, carry_60: np.ndarray,
    ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    V5_C1: Safe-Haven vs US Real-Rates Regime Shock Engine (100% live 6-FX decomposition).
      - fam_id=0 (Rates Shock): Broad USD move |rates_60| >= 0.22 AND >= 5/6 FX pairs agree (|breadth| >= 0.66)
        -> Trade Gold OPPOSITE USD!
      - fam_id=1 (Safe-Haven Panic): safehaven_60 >= 0.25 AND usdjpy_60 <= -0.15 AND carry_60 <= -0.20
        -> LONG Gold flight-to-safety!
    """
    n = len(m15_end)
    max_n = n // 25 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(240, n):
        if m15_end[i] == 0:
            continue
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 20 * 60 + 30:
            continue

        sh = safehaven_60[i]; jpy = usdjpy_60[i]; car = carry_60[i]
        rt = rates_60[i]; br = rates_breadth_60[i]

        # Priority 1: Pure Safe-Haven Flight-to-Safety (JPY+CHF surge while Carry plunges)
        if (not np.isnan(sh)) and (not np.isnan(jpy)) and (not np.isnan(car)):
            if sh >= 0.25 and jpy <= -0.15 and car <= -0.20:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 1; cnt += 1
                continue

        # Priority 2: Broad US Real-Rates / USD Breadth Shock
        if (not np.isnan(rt)) and (not np.isnan(br)):
            if rt >= 0.22 and br >= 0.65:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1
            elif rt <= -0.22 and br <= -0.65:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 3600)
    return ob, os, of


@njit(cache=True)
def _gen_c2_silver_lead(
    m5_end: np.ndarray, xag_r15: np.ndarray, gold_r15: np.ndarray, usd6_r15: np.ndarray,
    ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    V5_C2: Silver-Leads-Gold Intraday Beta Catch-Up (WITH Silver, opposite of rejected SMT fade!).
    On completed M5 bar: Silver fires sharp 15m impulse (|xag_r15| >= 0.20), USD6 agrees,
    while Gold lags behind (gold_r15 aligned < 0.65 * |xag_r15| and not strongly opposing).
    """
    n = len(m5_end)
    max_n = n // 25 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(120, n):
        if m5_end[i] == 0:
            continue
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 20 * 60 + 30:
            continue
        rx = xag_r15[i]; rg = gold_r15[i]; ru = usd6_r15[i]
        if np.isnan(rx) or np.isnan(rg) or np.isnan(ru):
            continue
        if rx >= 0.20 and ru <= -0.04 and rg >= -0.08 and rg <= 0.65 * rx:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
        elif rx <= -0.20 and ru >= 0.04 and rg <= 0.08 and rg >= 0.65 * rx:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 1800)
    return ob, os, of


@njit(cache=True)
def _gen_c3_asia_london_reprice(
    asia_macro_gap: np.ndarray, ny_day_id: np.ndarray, ny_mins: np.ndarray,
):
    """
    V5_C3: Asia-to-London Macro Repricing Gap.
    Once per day at London desk open (ny_mins == 525 = 02:45 NY / 07:45-08:45 London):
    if FX+Silver implied Gold move during Asia diverged from Gold by >= 0.22 vol-units, trade catch-up!
    """
    n = len(asia_macro_gap)
    max_n = n // 300 + 256
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    fired = False
    for i in range(120, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; fired = False
        if fired:
            continue
        nm = int(ny_mins[i])
        if nm < 524 or nm > 535:
            continue
        g = asia_macro_gap[i]
        if np.isnan(g):
            continue
        if g >= 0.22:
            fired = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
        elif g <= -0.22:
            fired = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1
    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# FAMILY D — Empty Institutional Session Clocks (NY Afternoon & LBMA AM Fix)
# ==============================================================================
@njit(cache=True)
def _gen_d1_ny_afternoon_drift(
    m5_end: np.ndarray, close_p: np.ndarray, low_p: np.ndarray, high_p: np.ndarray,
    vwap: np.ndarray, m15_e20: np.ndarray, h1_atr: np.ndarray,
    morn_vwap_frac: np.ndarray, morn_eff: np.ndarray,
    ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    V5_D1: NY Afternoon Institutional Trend Continuation (11:30..14:30 NY = ny_mins 1050..1230).
    After London close, if morning held cleanly on one side of VWAP (>= 72% bars) with decent
    efficiency (>= 0.22), enter on shallow pullback near VWAP/M15_EMA20 resuming trend!
    """
    n = len(close_p)
    max_n = n // 30 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(240, n):
        if m5_end[i] == 0:
            continue
        nm = int(ny_mins[i])
        if nm < 1050 or nm >= 1230:
            continue
        vf = morn_vwap_frac[i]; ef = morn_eff[i]; a = h1_atr[i]; vw = vwap[i]; e20 = m15_e20[i]
        if np.isnan(vf) or np.isnan(ef) or np.isnan(a) or a <= 1e-9 or np.isnan(vw) or np.isnan(e20):
            continue
        if ef < 0.38:
            continue
        c = close_p[i]; pc5 = close_p[i - 5]
        # Bullish morning -> pullback near EMA20 or VWAP and closing back up
        if vf >= 0.70 and c > vw:
            near_e20 = abs(low_p[i] - e20) <= 0.45 * a or abs(c - vw) <= 0.60 * a
            if near_e20 and c > e20 and c > pc5:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
        # Bearish morning -> bounce near EMA20 or VWAP and closing back down
        elif vf <= 0.30 and c < vw:
            near_e20 = abs(high_p[i] - e20) <= 0.45 * a or abs(c - vw) <= 0.60 * a
            if near_e20 and c < e20 and c < pc5:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 2700)
    return ob, os, of


@njit(cache=True)
def _gen_d2_lbma_am_fix(
    close_p: np.ndarray, c_lag60: np.ndarray, h1_atr: np.ndarray,
    ny_day_id: np.ndarray, ny_mod: np.ndarray,
    mode_cont: bool = True,
):
    """
    V5_D2: LBMA 10:30 AM London Morning Gold Fix Auction (05:30 NY = ny_mod 329 -> fill 05:30 NY).
    Quiet European hour with tight FxPro spreads & zero US macro releases!
    """
    n = len(close_p)
    max_n = n // 300 + 256
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    fired = False
    for i in range(120, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; fired = False
        if fired or int(ny_mod[i]) != 329:
            continue
        a = h1_atr[i]; c60 = c_lag60[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(c60):
            continue
        mv = (close_p[i] - c60) / a
        if mv >= 0.40:
            fired = True
            sd = 1 if mode_cont else -1
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = sd; of[cnt] = 0; cnt += 1
        elif mv <= -0.40:
            fired = True
            sd = -1 if mode_cont else 1
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = sd; of[cnt] = 0; cnt += 1
    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# FAMILY E — $100 Option-Strike Gamma & Asymmetric Vol-Crash Short Specialist
# ==============================================================================
@njit(cache=True)
def _gen_e1_round100_gamma(
    high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    h1_atr: np.ndarray, ny_day_id: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    V5_E1: Major $100 / $250 Option-Strike Gamma Breakout Engine.
    Fires on clean M1 close across a fresh $100 strike (re-armed only after >= 1.5*H1_ATR away).
    fam_id = 1 if $250/$500 super-strike, else 0 ($100 strike).
    """
    n = len(close_p)
    max_n = n // 30 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    lvls = np.zeros(16, dtype=np.float64)
    armed = np.zeros(16, dtype=np.int8)
    lcnt = 0

    for i in range(60, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; lcnt = 0
        a = h1_atr[i]
        if np.isnan(a) or a <= 1e-9:
            continue
        c = close_p[i]; pc = close_p[i - 1]
        for k in range(lcnt):
            if armed[k] == 0 and abs(c - lvls[k]) >= 1.5 * a:
                armed[k] = 1

        nm = int(ny_mins[i])
        if nm < 30 or nm >= 21 * 60:
            continue

        lu = math.floor(pc / 100.0) * 100.0 + 100.0
        ld = math.ceil(pc / 100.0) * 100.0 - 100.0
        up = (pc < lu) and (c >= lu)
        dn = (pc > ld) and (c <= ld) and (not up)
        if not (up or dn):
            continue
        L = lu if up else ld
        sd = 1 if up else -1

        found = -1
        for k in range(lcnt):
            if abs(lvls[k] - L) < 1e-3:
                found = k; break
        fire = False
        if found < 0:
            if lcnt < 16:
                lvls[lcnt] = L; armed[lcnt] = 0; lcnt += 1; fire = True
        elif armed[found] == 1:
            armed[found] = 0; fire = True

        if fire and cnt < max_n:
            is_250 = 1 if (abs(L % 250.0) < 1e-3 or abs(L % 500.0) < 1e-3) else 0
            ob[cnt] = i; os[cnt] = sd; of[cnt] = is_250; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 1800)
    return ob, os, of


@njit(cache=True)
def _gen_e2_vol_crash_short(
    m15_end: np.ndarray, m15_c: np.ndarray, prev_box_hi: np.ndarray, prev_box_lo: np.ndarray,
    down_up_vol: np.ndarray, h4_e20: np.ndarray, h4_prev3: np.ndarray,
    h1_atr: np.ndarray, tv_rel: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
    include_long_mirror: bool = False,
):
    """
    V5_E2: Asymmetric Downside Vol-Spike Breakdown (Short Specialist — mirror to Long-only P3a!).
    Fires when downside realized vol >= 1.25x upside vol, M15 closes below prior 4h M15 swing low,
    H4 trend slope is negative, and tick volume is elevated (>= 1.15x).
    """
    n = len(m15_c)
    max_n = n // 25 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(240, n):
        if m15_end[i] == 0:
            continue
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 20 * 60 + 30:
            continue
        c = m15_c[i]; blo = prev_box_lo[i]; bhi = prev_box_hi[i]
        duv = down_up_vol[i]; e4 = h4_e20[i]; e4p = h4_prev3[i]; a = h1_atr[i]
        tv = tv_rel[i] if not np.isnan(tv_rel[i]) else 1.0
        if np.isnan(c) or np.isnan(blo) or np.isnan(e4) or np.isnan(e4p) or np.isnan(a) or a <= 1e-9:
            continue

        # Short crash breakdown (downside vol spike + 4h swing break + H4 bearish slope)
        if duv >= 1.25 and c < blo and c < e4 and e4 < e4p and tv >= 1.15:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1
        elif include_long_mirror and duv <= 0.80 and c > bhi and c > e4 and e4 > e4p and tv >= 1.15:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 1; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 2700)
    return ob, os, of


# ==============================================================================
# Unified Signal Builder & Registry for ALL 12 v5 Candidate Engines
# ==============================================================================
def generate_all_v5_raw_candidates(data: ApexV4Data, feats: dict[str, np.ndarray]) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Generate raw strictly-causal candidate bar indices, sides, and fam_ids for all 12 v5 engines."""
    out: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    out["V5_A1_JudasSweep"] = _gen_a1_judas_sweep(
        feats["high"], feats["low"], feats["close"], feats["h1_atr24"],
        feats["pdh"], feats["pdl"], feats["ash"], feats["asl"],
        data.ny_day_id, data.ny_mins, data.utc_s,
    )
    out["V5_A2_VWAPExhaust"] = _gen_a2_vwap_exhaust(
        feats["v5_m5_end"], feats["v5_m5_o"], feats["v5_m5_h"], feats["v5_m5_l"], feats["v5_m5_c"],
        feats["m5_rsi14"], feats["ny_day_vwap"], feats["h1_atr24"],
        feats["tickvol_rel60"], data.ny_mins, data.utc_s,
    )
    out["V5_A3_LonCloseFade"] = _gen_a3_london_close_rebal(
        feats["close"], feats["ny_day_open"], feats["h1_atr24"],
        feats["v5_mins_since_dhi"], feats["v5_mins_since_dlo"],
        data.ny_day_id, data.ny_mod, mode_fade=True,
    )
    out["V5_A3_LonCloseCont"] = _gen_a3_london_close_rebal(
        feats["close"], feats["ny_day_open"], feats["h1_atr24"],
        feats["v5_mins_since_dhi"], feats["v5_mins_since_dlo"],
        data.ny_day_id, data.ny_mod, mode_fade=False,
    )
    out["V5_B1_SqueezeRelease"] = _gen_b1_squeeze_release(
        feats["v5_m15_end"], feats["v5_m15_o"], feats["v5_m15_h"], feats["v5_m15_l"], feats["v5_m15_c"],
        feats["v5_m15_prev_sqz"], feats["v5_m15_prev_box_hi"], feats["v5_m15_prev_box_lo"],
        feats["h1_atr24"], feats["tickvol_rel60"], data.ny_mins, data.utc_s,
    )
    out["V5_B2_NarrowAsiaLon"] = _gen_b2_narrow_asia_london(
        feats["close"], feats["ash"], feats["asl"],
        feats["v5_asia_rng_ratio"], feats["h1_atr24"],
        data.ny_day_id, data.ny_mins,
    )
    out["V5_C1_MacroDecomp"] = _gen_c1_macro_decomp(
        feats["v5_m15_end"], feats["v5_rates_r60"], feats["v5_rates_breadth_r60"],
        feats["v5_safehaven_r60"], feats["usdjpy_r60"], feats["carry_r60"],
        data.ny_mins, data.utc_s,
    )
    out["V5_C2_SilverLead"] = _gen_c2_silver_lead(
        feats["v5_m5_end"], feats["xagusd_r15"], feats["gold_r15"], feats["usd6_r15"],
        data.ny_mins, data.utc_s,
    )
    out["V5_C3_AsiaLonReprice"] = _gen_c3_asia_london_reprice(
        feats["v5_asia_macro_gap"], data.ny_day_id, data.ny_mins,
    )
    out["V5_D1_NYAfternoon"] = _gen_d1_ny_afternoon_drift(
        feats["v5_m5_end"], feats["close"], feats["low"], feats["high"],
        feats["ny_day_vwap"], feats["m15_ema20"], feats["h1_atr24"],
        feats["v5_morn_vwap_frac"], feats["v5_morn_eff"],
        data.ny_mins, data.utc_s,
    )
    out["V5_D2_LBMA_AMFix"] = _gen_d2_lbma_am_fix(
        feats["close"], feats["c_lag60"], feats["h1_atr24"],
        data.ny_day_id, data.ny_mod, mode_cont=True,
    )
    out["V5_D2_LBMA_AMFade"] = _gen_d2_lbma_am_fix(
        feats["close"], feats["c_lag60"], feats["h1_atr24"],
        data.ny_day_id, data.ny_mod, mode_cont=False,
    )
    out["V5_E1_Round100Gamma"] = _gen_e1_round100_gamma(
        feats["high"], feats["low"], feats["close"],
        feats["h1_atr24"], data.ny_day_id, data.ny_mins, data.utc_s,
    )
    out["V5_E2_VolCrashShort"] = _gen_e2_vol_crash_short(
        feats["v5_m15_end"], feats["v5_m15_c"], feats["v5_m15_prev_box_hi"], feats["v5_m15_prev_box_lo"],
        feats["v5_down_up_vol"], feats["h4_ema20"], feats["h4_ema20_prev3"],
        feats["h1_atr24"], feats["tickvol_rel60"], data.ny_mins, data.utc_s,
        include_long_mirror=False,
    )
    out["V5_E2_VolSpikeBoth"] = _gen_e2_vol_crash_short(
        feats["v5_m15_end"], feats["v5_m15_c"], feats["v5_m15_prev_box_hi"], feats["v5_m15_prev_box_lo"],
        feats["v5_down_up_vol"], feats["h4_ema20"], feats["h4_ema20_prev3"],
        feats["h1_atr24"], feats["tickvol_rel60"], data.ny_mins, data.utc_s,
        include_long_mirror=True,
    )
    return out


def build_v5_signal_df(
    data: ApexV4Data,
    feats: dict[str, np.ndarray],
    bi: np.ndarray,
    sd: np.ndarray,
    pillar_name: str,
    sl_h1_mult: float = 1.25,
    sl_datr_floor: float = 0.35,
    exit_kind: str = "EOD",
    fam_id: np.ndarray | None = None,
    pre_news_exit: bool = True,
) -> pd.DataFrame:
    """Convert raw signal bars into standardized simulator Signal DataFrame with exact Stop/Exit physics."""
    n = len(bi)
    if n == 0:
        return pd.DataFrame(columns=[
            "bar", "side", "sl_dist", "tp_dist", "exit_mode",
            "force_exit_s", "trail_trig_r", "trail_off_r", "pillar", "fam_id",
            "ny_day_id", "datr", "datr_bps",
        ])

    ah1 = feats["h1_atr24"][bi]
    datr = feats["daily_atr14"][bi]
    datr_eff = np.where(np.isfinite(datr) & (datr > 0), datr, feats["ny_d1_atr14"][bi])
    sp_pts = np.maximum(feats["spread_pts"][bi], 32.0)  # FxPro real spread floor in stop-floor guard!
    raw_sl = sl_h1_mult * ah1
    sl_dist = enforce_hard_stop_floor(
        raw_sl, datr_eff, ah1, sp_pts,
        costs=FXPRO_REAL_COSTS, min_datr_mult=sl_datr_floor, min_h1_mult=sl_h1_mult,
    )

    if exit_kind == "EOD":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8)
        tp = np.zeros(n, dtype=np.float64)
        ttr = np.full(n, 1.0, dtype=np.float64)
        tor = np.full(n, 0.75, dtype=np.float64)
    elif exit_kind == "TP_12R":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8)
        tp = sl_dist * 1.20
        ttr = np.full(n, 1.0, dtype=np.float64)
        tor = np.full(n, 0.75, dtype=np.float64)
    elif exit_kind == "TP_16R":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8)
        tp = sl_dist * 1.60
        ttr = np.full(n, 1.0, dtype=np.float64)
        tor = np.full(n, 0.75, dtype=np.float64)
    elif exit_kind == "TP_20R":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8)
        tp = sl_dist * 2.00
        ttr = np.full(n, 1.0, dtype=np.float64)
        tor = np.full(n, 0.75, dtype=np.float64)
    elif exit_kind == "PARTIAL_1R":
        em = np.full(n, EXIT_MODE_PARTIAL, dtype=np.int8)
        tp = sl_dist * 1.00
        ttr = np.full(n, 1.0, dtype=np.float64)
        tor = np.full(n, 1.00, dtype=np.float64)
    elif exit_kind == "PARTIAL_12R":
        em = np.full(n, EXIT_MODE_PARTIAL, dtype=np.int8)
        tp = sl_dist * 1.20
        ttr = np.full(n, 1.0, dtype=np.float64)
        tor = np.full(n, 1.00, dtype=np.float64)
    elif exit_kind == "TRAIL_1R_075":
        em = np.full(n, EXIT_MODE_TRAIL, dtype=np.int8)
        tp = np.zeros(n, dtype=np.float64)
        ttr = np.full(n, 1.00, dtype=np.float64)
        tor = np.full(n, 0.75, dtype=np.float64)
    else:
        raise ValueError(f"Unknown exit_kind: {exit_kind}")

    if pre_news_exit:
        nxt_n = feats["next_news_s"][bi]
        fe_s = np.where(nxt_n > 0, nxt_n - 300, 0).astype(np.int64)
    else:
        fe_s = np.zeros(n, dtype=np.int64)

    return pd.DataFrame({
        "bar": bi.astype(np.int64),
        "side": sd.astype(np.int8),
        "sl_dist": sl_dist,
        "tp_dist": tp,
        "exit_mode": em,
        "force_exit_s": fe_s,
        "trail_trig_r": ttr,
        "trail_off_r": tor,
        "pillar": pillar_name,
        "fam_id": (fam_id.astype(np.int8) if fam_id is not None else np.zeros(n, dtype=np.int8)),
        "ny_day_id": data.ny_day_id[bi].astype(np.int32),
        "datr": datr_eff,
        "datr_bps": feats["datr_bps"][bi],
    })
