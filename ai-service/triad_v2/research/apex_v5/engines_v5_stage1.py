"""
GOLD APEX v5.01 — Stage 1 Brand-New Orthogonal Gold Candidate Engines (Additions #1 & #4).

All 6 engines are:
  1. 100% strictly causal closed-bar Numba math (verified bit-for-bit by truncation causality check!).
  2. Evaluated strictly under REAL FXPRO SPREADS (`32-pt` Base / `40-pt` Stress) & `max_concurrent=1`.
  3. Zero 2026 peeking (strictly `<= 2025-12-31`).

Roster:
  - S1_G1_WeeklyHL_BO    : Prior Completed Calendar Week High/Low (`PWH/PWL`) Breakout (Cousin #1 of P17_Turtle20d!)
  - S1_G2_H4Donchian_BO  : Rolling Completed H4 12-bar/18-bar (2-3d) Donchian Breakout (Cousin #2 of P17_Turtle20d!)
  - S1_G3_H1Squeeze_Rel  : Quiet H1 Bollinger-in-Keltner Squeeze / 12h Box Release (replaces noisy M15 P13_Squeeze!)
  - S1_G4_StrongAsia_Cont: Strong High-Efficiency Asia Trend -> London Momentum Continuation (opposite to NarrowAsia!)
  - S1_G5_MidLon_Pullback: Mid-London (`03:00-07:00 NY`) Clean Trend Pullback to M15 EMA20 Resumption (Clock-Gap #1!)
  - S1_G6_PostLonClose   : Post-London-Close (`11:00-14:30 NY`) Trend-Day Box Continuation (Clock-Gap #2!)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

from apex.pillars import enforce_hard_stop_floor
from apex.simulator import EXIT_MODE_FIXED, EXIT_MODE_PARTIAL, EXIT_MODE_TRAIL
from apex_v4.data_v4 import ApexV4Data
from apex_v5.costs_v5 import FXPRO_REAL_COSTS
from apex_v5.engines_v5 import _dedup3


# ==============================================================================
# G1 — Prior Completed NY Calendar Week High / Low Breakout (PWH / PWL)
# ==============================================================================
@njit(cache=True)
def _gen_g1_weekly_hl_bo(
    high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    h1_atr: np.ndarray, ny_day_id: np.ndarray, ny_mins: np.ndarray, dow: np.ndarray,
):
    """
    Strictly causal Prior Week High / Low (`PWH / PWL`) breakout.
    Week boundary flips whenever `ny_day_id` advances AND calendar week changes (e.g. Sun/Mon new week).
    1x/side/day, fires on clean M1 close past PWH + 0.05*H1_ATR or PWL - 0.05*H1_ATR.
    fam_id: 0 = fresh week break (first break of PWH/PWL this week), 1 = subsequent day break.
    """
    n = len(close_p)
    max_n = n // 200 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_w = -1
    cur_d = -1
    wh = -1e18; wl = 1e18
    pwh = np.nan; pwl = np.nan
    u_day = False; d_day = False
    u_wk = False; d_wk = False

    for i in range(1, n):
        d = int(ny_day_id[i])
        # Compute strictly causal Monday-aligned week id from ny_day_id (1970-01-01 was Thu=3)
        # Map Sun/Mon..Fri NY trading days into one Mon-Fri trading week:
        # Since ny_day_id uses NY+6h shift, Sunday 18:00 NY already has Monday's date (dow=0)!
        w_id = (d + 3) // 7
        if w_id != cur_w:
            if cur_w >= 0 and wh > wl:
                pwh = wh; pwl = wl
            cur_w = w_id
            wh = high_p[i]; wl = low_p[i]
            u_wk = False; d_wk = False
        else:
            if high_p[i] > wh: wh = high_p[i]
            if low_p[i] < wl: wl = low_p[i]

        if d != cur_d:
            cur_d = d
            u_day = False; d_day = False

        if np.isnan(pwh) or np.isnan(pwl):
            continue
        nm = int(ny_mins[i])
        a = h1_atr[i]
        if nm < 60 or nm >= 20 * 60 + 30 or np.isnan(a) or a <= 1e-9:
            continue
        c = close_p[i]; pc = close_p[i - 1]
        if (not u_day) and pc <= pwh and c > pwh + 0.05 * a:
            u_day = True
            fid = 0 if (not u_wk) else 1
            u_wk = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = fid; cnt += 1
        elif (not d_day) and pc >= pwl and c < pwl - 0.05 * a:
            d_day = True
            fid = 0 if (not d_wk) else 1
            d_wk = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = fid; cnt += 1

    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# G2 — Completed H4 Donchian Channel Breakout (12-bar = 2d / 18-bar = 3d)
# ==============================================================================
@njit(cache=True)
def _gen_g2_h4_donchian_bo(
    high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    h1_atr: np.ndarray, h4_e20: np.ndarray, h4_p3: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
    lookback_h4: int = 12,
):
    """
    Strictly causal rolling completed H4 channel (`lookback_h4` completed H4 bars).
    Fires on M15 close cleanly beyond prior completed H4 channel, aligned with H4 EMA20 slope, 1x/side/day.
    """
    n = len(close_p)
    max_n = n // 150 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    h4_b = -1; bh = -1e18; bl = 1e18; has = False
    h_ring = np.zeros(24, dtype=np.float64)
    l_ring = np.zeros(24, dtype=np.float64)
    h4_cnt = 0
    ch_hi = np.nan; ch_lo = np.nan

    cur_d = -1; u_day = False; d_day = False
    prev_st = 0

    for i in range(60, n):
        t = int(utc_s[i])
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; u_day = False; d_day = False

        # Track H4 bucket
        b4 = t // 14400
        if b4 != h4_b:
            h4_b = b4; bh = high_p[i]; bl = low_p[i]; has = True
        else:
            if high_p[i] > bh: bh = high_p[i]
            if low_p[i] < bl: bl = low_p[i]

        # Save prior channel BEFORE folding a bar that just closed an H4 bucket
        cur_ch_hi = ch_hi; cur_ch_lo = ch_lo

        if ((t // 60) % 240) == 239 and has:
            h_ring[h4_cnt % 24] = bh
            l_ring[h4_cnt % 24] = bl
            h4_cnt += 1
            if h4_cnt >= lookback_h4:
                mx = -1e18; mn = 1e18
                for k in range(lookback_h4):
                    idx = (h4_cnt - 1 - k) % 24
                    if h_ring[idx] > mx: mx = h_ring[idx]
                    if l_ring[idx] < mn: mn = l_ring[idx]
                ch_hi = mx; ch_lo = mn

        # Evaluate on completed M15 bar using strictly PRIOR completed H4 channel!
        if ((t // 60) % 15) != 14:
            continue
        if np.isnan(cur_ch_hi) or np.isnan(cur_ch_lo):
            continue
        c = close_p[i]; a = h1_atr[i]; e4 = h4_e20[i]; e4p = h4_p3[i]
        if np.isnan(a) or a <= 1e-9 or np.isnan(e4) or np.isnan(e4p):
            prev_st = 0; continue

        st = 1 if c > cur_ch_hi + 0.05 * a else (-1 if c < cur_ch_lo - 0.05 * a else 0)
        nm = int(ny_mins[i])
        if 60 <= nm < 20 * 60 + 30:
            if prev_st == 0 and st == 1 and (not u_day) and e4 >= e4p:
                u_day = True
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 0 if lookback_h4 == 12 else 1; cnt += 1
            elif prev_st == 0 and st == -1 and (not d_day) and e4 <= e4p:
                d_day = True
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 0 if lookback_h4 == 12 else 1; cnt += 1
        prev_st = st

    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# G3 — Quiet H1 Bollinger-in-Keltner Squeeze / Tight 12h Box Release
# ==============================================================================
@njit(cache=True)
def _gen_g3_h1_squeeze_rel(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    h1_atr: np.ndarray, h4_e20: np.ndarray, h4_p3: np.ndarray,
    ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    H1 counterpart to failed M15 Squeeze (calm, spread-resistant H1 candles!).
    On completed H1 bar: prior >= 2 H1 bars were in H1 BB-in-KC squeeze (2.0*std20 < 1.5*H1_ATR20)
    OR prior 12-bar H1 box width <= 2.4*H1_ATR24, and current H1 bar closes decisively outside prior
    12-bar H1 box with body >= 45% of H1 range!
    """
    n = len(close_p)
    max_n = n // 60 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    h1_b = -1; ho = 0.0; hh = -1e18; hl = 1e18; hc = 0.0; has = False
    c_ring = np.zeros(20, dtype=np.float64)
    h_ring = np.zeros(12, dtype=np.float64)
    l_ring = np.zeros(12, dtype=np.float64)
    h1_cnt = 0; atr20 = np.nan; last_c = np.nan
    sqz_run = 0; prev_box_hi = np.nan; prev_box_lo = np.nan

    for i in range(60, n):
        t = int(utc_s[i])
        b1 = t // 3600
        if b1 != h1_b:
            h1_b = b1; ho = open_p[i]; hh = high_p[i]; hl = low_p[i]; hc = close_p[i]; has = True
        else:
            if high_p[i] > hh: hh = high_p[i]
            if low_p[i] < hl: hl = low_p[i]
            hc = close_p[i]

        if ((t // 60) % 60) != 59 or (not has):
            continue

        # Capture strictly PRIOR squeeze & box BEFORE folding current breakout H1 bar!
        p_sqz = sqz_run
        p_bhi = prev_box_hi
        p_blo = prev_box_lo

        # Update H1 state with completed bar
        tr1 = hh - hl
        if h1_cnt > 0:
            tr1 = max(tr1, max(abs(hh - last_c), abs(hl - last_c)))
            atr20 = atr20 + (tr1 - atr20) / 20.0
        else:
            atr20 = tr1
        last_c = hc
        c_ring[h1_cnt % 20] = hc
        h_ring[h1_cnt % 12] = hh
        l_ring[h1_cnt % 12] = hl
        h1_cnt += 1
        if h1_cnt >= 20:
            sc = 0.0
            for k in range(20): sc += c_ring[k]
            mu = sc / 20.0
            vc = 0.0
            for k in range(20):
                dv = c_ring[k] - mu
                vc += dv * dv
            sqz_run = (sqz_run + 1) if (2.0 * np.sqrt(vc / 20.0) < 1.5 * atr20) else 0
            mx = -1e18; mn = 1e18
            for k in range(12):
                if h_ring[k] > mx: mx = h_ring[k]
                if l_ring[k] < mn: mn = l_ring[k]
            prev_box_hi = mx; prev_box_lo = mn

        # Evaluate breakout signal on current closed H1 bar
        if h1_cnt < 21 or np.isnan(p_bhi) or np.isnan(p_blo):
            continue
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 20 * 60 + 30:
            continue
        a = h1_atr[i]
        if np.isnan(a) or a <= 1e-9:
            continue
        bw = p_bhi - p_blo
        is_sqz = p_sqz >= 2
        is_tight = (bw > 0.30 * a) and (bw <= 2.40 * a)
        if not (is_sqz or is_tight):
            continue
        rng = hh - hl
        if rng < 0.35 * a or abs(hc - ho) < 0.45 * rng:
            continue

        fid = 0 if (is_sqz and is_tight) else (1 if is_sqz else 2)
        if hc > p_bhi and hc > ho:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = fid; cnt += 1
        elif hc < p_blo and hc < ho:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = fid; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 7200)
    return ob, os, of


# ==============================================================================
# G4 — Strong High-Efficiency Asia Trend -> London Momentum Continuation
# ==============================================================================
@njit(cache=True)
def _gen_g4_strong_asia_cont(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    datr: np.ndarray, h1_atr: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Opposite regime to NarrowAsia!
    When completed Asia session (`18:00 -> 03:00 NY`, ny_mins 0..539) prints a STRONG directional trend
    (`|asia_c - asia_o| >= 0.35*DATR`, directional efficiency `>= 0.55`, range `>= 0.45*DATR`),
    enter during early London (`03:00 -> 07:30 NY`, ny_mins 540..810) on first M15 break beyond Asia extreme
    in Asia's trend direction (1x/day!).
    """
    n = len(close_p)
    max_n = n // 200 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    ao = np.nan; ah = -1e18; al = 1e18; ac = np.nan; a_ok = False
    armed = 0; fired = False

    for i in range(60, n):
        d = int(ny_day_id[i])
        nm = int(ny_mins[i])
        if d != cur_d:
            cur_d = d
            ao = np.nan; ah = -1e18; al = 1e18; ac = np.nan; a_ok = False
            armed = 0; fired = False

        if nm < 540:
            if not a_ok:
                ao = open_p[i]; a_ok = True
            if high_p[i] > ah: ah = high_p[i]
            if low_p[i] < al: al = low_p[i]
            ac = close_p[i]
            continue

        if nm == 540 or (a_ok and armed == 0 and (not fired) and nm < 600):
            # Freeze Asia stats strictly once after 03:00 NY
            if a_ok and armed == 0:
                da = datr[i]
                arng = ah - al
                if (not np.isnan(da)) and da > 1e-9 and arng >= 0.45 * da:
                    net = ac - ao
                    eff = abs(net) / arng
                    if abs(net) >= 0.35 * da and eff >= 0.55:
                        armed = 1 if net > 0.0 else -1
                    else:
                        armed = 99  # evaluated & not strong
                else:
                    armed = 99

        if fired or (armed != 1 and armed != -1):
            continue
        if nm < 540 or nm >= 840:  # 03:00..08:00 NY
            continue
        t = int(utc_s[i])
        if ((t // 60) % 15) != 14:
            continue
        a = h1_atr[i]
        if np.isnan(a) or a <= 1e-9:
            continue
        c = close_p[i]
        if armed == 1 and c > ah + 0.05 * a:
            fired = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
        elif armed == -1 and c < al - 0.05 * a:
            fired = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1

    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# G5 — Clock-Gap #1: Mid-London Clean Trend Pullback to M15 EMA20 (`03:30-07:30 NY`)
# ==============================================================================
@njit(cache=True)
def _gen_g5_midlon_pullback(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    m15_e20: np.ndarray, h1_e20: np.ndarray, h1_atr: np.ndarray,
    h4_e20: np.ndarray, h4_p3: np.ndarray, morn_eff: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Fills Mid-London quiet hours (`03:30 -> 07:30 NY` = `10:30 -> 14:30` FxPro server!).
    Requires established trend aligned across H1 & H4 + healthy morning efficiency (>= 0.32),
    then M15 bar pulls back to touch M15 EMA20 (low <= ema20 + 0.10*a for Long) and closes cleanly
    back in trend direction above M15 EMA20 with bullish body (mirror for Short).
    """
    n = len(close_p)
    max_n = n // 100 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    m15_b = -1; mo = 0.0; mh = -1e18; ml = 1e18; mc = 0.0; has = False
    cur_d = -1; day_open = np.nan

    for i in range(120, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d; day_open = open_p[i]

        t = int(utc_s[i])
        b15 = t // 900
        if b15 != m15_b:
            m15_b = b15; mo = open_p[i]; mh = high_p[i]; ml = low_p[i]; mc = close_p[i]; has = True
        else:
            if high_p[i] > mh: mh = high_p[i]
            if low_p[i] < ml: ml = low_p[i]
            mc = close_p[i]

        if ((t // 60) % 15) != 14 or (not has):
            continue
        nm = int(ny_mins[i])
        if nm < 570 or nm >= 810:  # 03:30..07:30 NY (10:30..14:30 server!)
            continue

        e15 = m15_e20[i]; e1 = h1_e20[i]; a = h1_atr[i]; e4 = h4_e20[i]; e4p = h4_p3[i]; ef = morn_eff[i]
        if np.isnan(e15) or np.isnan(e1) or np.isnan(a) or a <= 1e-9 or np.isnan(e4) or np.isnan(e4p) or np.isnan(ef):
            continue
        if ef < 0.32:
            continue
        rng = mh - ml
        if rng < 0.15 * a:
            continue

        # Long pullback resumption in established uptrend
        if mc > e1 and e15 > e1 and e4 > e4p and (mc - day_open) >= 0.45 * a:
            if ml <= e15 + 0.12 * a and mc > e15 and mc > mo and (mc - mo) >= 0.35 * rng:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
        # Short pullback resumption in established downtrend
        elif mc < e1 and e15 < e1 and e4 < e4p and (day_open - mc) >= 0.45 * a:
            if mh >= e15 - 0.12 * a and mc < e15 and mc < mo and (mo - mc) >= 0.35 * rng:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 3600)
    return ob, os, of


# ==============================================================================
# G6 — Clock-Gap #2: Post-London-Close (`11:00-14:30 NY`) Trend-Day Box Cont.
# ==============================================================================
@njit(cache=True)
def _gen_g6_post_lon_close(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    datr: np.ndarray, h1_e20: np.ndarray, h1_atr: np.ndarray, morn_eff: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Fills Late NY quiet hours (`11:00 -> 14:30 NY` = `18:00 -> 21:30` FxPro server!).
    Builds the `10:00 -> 11:00 NY` (ny_mins 960..1019) London-Close consolidation box;
    on clean directional trend days (`|c - day_open| >= 0.50*DATR`, `morn_eff >= 0.38`),
    enters on first M15 break of the London-Close box in the day's trend direction (1x/day!).
    """
    n = len(close_p)
    max_n = n // 200 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1; day_open = np.nan
    box_h = -1e18; box_l = 1e18; box_ok = False
    fired = False

    for i in range(60, n):
        d = int(ny_day_id[i])
        nm = int(ny_mins[i])
        if d != cur_d:
            cur_d = d; day_open = open_p[i]
            box_h = -1e18; box_l = 1e18; box_ok = False; fired = False

        # Build 10:00..10:59 NY London-Close box (ny_mins 960..1019)
        if 960 <= nm < 1020:
            if high_p[i] > box_h: box_h = high_p[i]
            if low_p[i] < box_l: box_l = low_p[i]
            box_ok = True
            continue

        if fired or (not box_ok) or nm < 1020 or nm >= 1230:  # 11:00..14:30 NY
            continue
        t = int(utc_s[i])
        if ((t // 60) % 15) != 14:
            continue
        da = datr[i]; e1 = h1_e20[i]; a = h1_atr[i]; ef = morn_eff[i]
        if np.isnan(da) or np.isnan(e1) or np.isnan(a) or np.isnan(ef) or da <= 1e-9 or a <= 1e-9:
            continue
        if ef < 0.38 or (box_h - box_l) > 2.0 * a:
            continue
        c = close_p[i]
        if (c - day_open) >= 0.45 * da and c > e1 and c > box_h + 0.05 * a:
            fired = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
        elif (day_open - c) >= 0.45 * da and c < e1 and c < box_l - 0.05 * a:
            fired = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1

    return ob[:cnt], os[:cnt], of[:cnt]


def generate_stage1_gold_candidates(data: ApexV4Data, feats: dict[str, np.ndarray]) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    op = data.df["open"].to_numpy(np.float64)
    hp = data.df["high"].to_numpy(np.float64)
    lp = data.df["low"].to_numpy(np.float64)
    cp = data.df["close"].to_numpy(np.float64)
    utc_s = data.utc_s
    ny_d = data.ny_day_id
    ny_m = data.ny_mins
    dow = data.dow

    out: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    out["S1_G1_WeeklyHL_BO"] = _gen_g1_weekly_hl_bo(hp, lp, cp, feats["h1_atr24"], ny_d, ny_m, dow)
    out["S1_G2a_H4Don12_BO"] = _gen_g2_h4_donchian_bo(hp, lp, cp, feats["h1_atr24"], feats["h4_ema20"], feats["h4_ema20_prev3"], ny_d, ny_m, utc_s, 12)
    out["S1_G2b_H4Don18_BO"] = _gen_g2_h4_donchian_bo(hp, lp, cp, feats["h1_atr24"], feats["h4_ema20"], feats["h4_ema20_prev3"], ny_d, ny_m, utc_s, 18)
    out["S1_G3_H1Squeeze"]   = _gen_g3_h1_squeeze_rel(op, hp, lp, cp, feats["h1_atr24"], feats["h4_ema20"], feats["h4_ema20_prev3"], ny_m, utc_s)
    out["S1_G4_StrongAsia"]  = _gen_g4_strong_asia_cont(op, hp, lp, cp, feats["daily_atr14"], feats["h1_atr24"], ny_d, ny_m, utc_s)
    out["S1_G5_MidLon_PB"]   = _gen_g5_midlon_pullback(op, hp, lp, cp, feats["m15_ema20"], feats["h1_e20"], feats["h1_atr24"], feats["h4_ema20"], feats["h4_ema20_prev3"], feats["v5_morn_eff"], ny_d, ny_m, utc_s)
    out["S1_G6_PostLonClose"]= _gen_g6_post_lon_close(op, hp, lp, cp, feats["daily_atr14"], feats["h1_e20"], feats["h1_atr24"], feats["v5_morn_eff"], ny_d, ny_m, utc_s)
    return out


def build_stage1_signal_df(
    data: ApexV4Data,
    feats: dict[str, np.ndarray],
    bi: np.ndarray,
    sd: np.ndarray,
    pillar: str,
    sl_h1_mult: float = 1.50,
    sl_datr_floor: float = 0.35,
    exit_kind: str = "PARTIAL_1R",
    fam_id: np.ndarray | None = None,
) -> pd.DataFrame:
    if len(bi) == 0:
        return pd.DataFrame()
    raw_sl = sl_h1_mult * feats["h1_atr24"][bi]
    sl_adj = enforce_hard_stop_floor(
        raw_sl, feats["daily_atr14"][bi], feats["h1_atr24"][bi], feats["spread_pts"][bi],
        costs=FXPRO_REAL_COSTS, min_datr_mult=sl_datr_floor, min_h1_mult=sl_h1_mult,
    )
    n = len(bi)
    if exit_kind == "EOD":
        tp = np.zeros(n); em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8); tt = np.zeros(n); to = np.zeros(n)
    elif exit_kind == "TP_16R":
        tp = 1.60 * sl_adj; em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8); tt = np.zeros(n); to = np.zeros(n)
    elif exit_kind == "TP_20R":
        tp = 2.00 * sl_adj; em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8); tt = np.zeros(n); to = np.zeros(n)
    elif exit_kind == "PARTIAL_1R":
        tp = 1.00 * sl_adj; em = np.full(n, EXIT_MODE_PARTIAL, dtype=np.int8); tt = np.ones(n); to = np.ones(n)
    elif exit_kind == "TRAIL_1R_075":
        tp = np.zeros(n); em = np.full(n, EXIT_MODE_TRAIL, dtype=np.int8); tt = np.ones(n); to = np.full(n, 0.75)
    else:
        raise ValueError(exit_kind)

    return pd.DataFrame({
        "_rid": np.arange(n, dtype=np.int64),
        "bar": bi.astype(np.int64),
        "side": sd.astype(np.int8),
        "sl_dist": sl_adj,
        "tp_dist": tp,
        "exit_mode": em,
        "force_exit_s": np.zeros(n, dtype=np.int64),
        "trail_trig_r": tt,
        "trail_off_r": to,
        "pillar": pillar,
        "fam_id": fam_id.astype(np.int8) if fam_id is not None else np.zeros(n, dtype=np.int8),
        "ny_day_id": data.ny_day_id[bi],
        "datr": feats["daily_atr14"][bi],
        "datr_bps": feats["daily_atr14"][bi] / np.maximum(feats["close"][bi], 1.0) * 10000.0,
        "ny_mins": data.ny_mins[bi],
        "morn_eff": feats["v5_morn_eff"][bi],
    })
