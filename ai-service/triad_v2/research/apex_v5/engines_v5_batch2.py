"""
GOLD APEX v5 (Batch 2) — Rescued `SilverLead_Fast` + 5 Brand-New Institutional Candidate Champions.

All 6 engines:
  1. 100% strictly causal closed-bar Numba math (verified bit-for-bit by test_v5_batch2_causality.py).
  2. Use ONLY our 8 verified live non-expiring FxPro symbols.
  3. Evaluated strictly under FXPRO_REAL_COSTS (32-pt spread) AND max_concurrent=1 from Step 1!

Roster:
  - V5_F1_SilverLead_Fast : Rescued Silver-Leads-Gold with FAST exits (TP 0.8-1.5R + 60m/90m Time-Exit!)
  - V5_F2_InsideNR4_BO    : Multi-Day Inside-Day (ID) / NR4 Narrow-Range Compression Breakout of PDH/PDL
  - V5_F3_LonNY_ORB30     : Clean Post-Open 30m Opening Range Breakout (London 03:00-03:30 NY & COMEX 08:00-08:30 NY)
  - V5_F4_H1_Keltner_Ign  : Slower H1 Keltner Volatility-Channel Breakout Ignition (brother to P6_MACD!)
  - V5_F5_VWAP_Reclaim    : Institutional NY-VWAP Bounce / Reclaim WITH H1 & Daily Trend
  - V5_F6_Turtle5d20d_BO  : Classic Sovereign Multi-Day (5d / 20d) Donchian Trend Breakout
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
from apex_v5.engines_v5 import _dedup3


# ==============================================================================
# F1 — Rescued SilverLead_Fast (Strong Silver 15m Impulse + Fast Time/TP Exit!)
# ==============================================================================
@njit(cache=True)
def _gen_f1_silver_lead_fast(
    xag_r15: np.ndarray, gold_r15: np.ndarray, usd6_r15: np.ndarray,
    ny_mins: np.ndarray, utc_s: np.ndarray,
    xag_thr: float = 0.20,
):
    """
    Evaluated EVERY M1 bar (not only every 5m!) to catch Silver's 2-15m lead BEFORE Gold catches up!
    Fires when Silver surges >= xag_thr, USD6 confirms, and Gold is lagging (< 60% of Silver move).
    """
    n = len(xag_r15)
    max_n = n // 15 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(60, n):
        nm = int(ny_mins[i])
        if nm < 60 or nm >= 20 * 60 + 30:
            continue
        rx = xag_r15[i]; rg = gold_r15[i]; ru = usd6_r15[i]
        if np.isnan(rx) or np.isnan(rg) or np.isnan(ru):
            continue
        if rx >= xag_thr and ru <= -0.04 and rg >= -0.08 and rg <= 0.60 * rx:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 1 if rx >= 0.30 else 0; cnt += 1
        elif rx <= -xag_thr and ru >= 0.04 and rg <= 0.08 and rg >= 0.60 * rx:
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 1 if rx <= -0.30 else 0; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 1800)
    return ob, os, of


# ==============================================================================
# F2 — Multi-Day Inside-Day (ID) / NR4 Compression Breakout of PDH/PDL
# ==============================================================================
@njit(cache=True)
def _gen_f2_inside_nr4_bo(
    high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    h1_atr: np.ndarray, ny_day_id: np.ndarray, ny_mins: np.ndarray,
):
    """
    Strictly causal Daily Inside-Bar (prev_H < prev2_H & prev_L > prev2_L) OR NR4
    (prev day had narrowest range of prior 4 completed NY days!).
    Enters first clean M1 breakout beyond PDH or PDL on the following day (1x/side/day!).
    fam_id: 0=NR4 only, 1=Inside Day (or both).
    """
    n = len(close_p)
    max_n = n // 200 + 256
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    dh = -1e18; dl = 1e18
    h_ring = np.zeros(4, dtype=np.float64)
    l_ring = np.zeros(4, dtype=np.float64)
    r_ring = np.zeros(4, dtype=np.float64)
    d_cnt = 0

    is_armed = False
    arm_fid = 0
    pdh_v = np.nan; pdl_v = np.nan
    u_done = False; d_done = False

    for i in range(1, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            if cur_d >= 0 and dh > dl:
                h_ring[d_cnt % 4] = dh
                l_ring[d_cnt % 4] = dl
                r_ring[d_cnt % 4] = dh - dl
                d_cnt += 1
                is_armed = False
                if d_cnt >= 4:
                    idx1 = (d_cnt - 1) % 4
                    idx2 = (d_cnt - 2) % 4
                    pdh_v = h_ring[idx1]; pdl_v = l_ring[idx1]
                    r1 = r_ring[idx1]
                    is_id = (h_ring[idx1] < h_ring[idx2]) and (l_ring[idx1] > l_ring[idx2])
                    is_nr4 = True
                    for k in range(4):
                        if k != idx1 and r1 >= r_ring[k]:
                            is_nr4 = False
                    if is_id or is_nr4:
                        is_armed = True
                        arm_fid = 1 if is_id else 0
            cur_d = d
            dh = high_p[i]; dl = low_p[i]
            u_done = False; d_done = False
        else:
            if high_p[i] > dh: dh = high_p[i]
            if low_p[i] < dl: dl = low_p[i]

        if not is_armed:
            continue
        nm = int(ny_mins[i])
        a = h1_atr[i]
        if nm < 30 or nm >= 20 * 60 + 30 or np.isnan(a) or a <= 1e-9:
            continue
        c = close_p[i]; pc = close_p[i - 1]
        if (not u_done) and pc <= pdh_v and c > pdh_v + 0.05 * a:
            u_done = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = arm_fid; cnt += 1
        elif (not d_done) and pc >= pdl_v and c < pdl_v - 0.05 * a:
            d_done = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = arm_fid; cnt += 1

    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# F3 — Post-Open 30m Opening Range Breakout (London 03:00-03:30 NY & COMEX 08:00-08:30 NY)
# ==============================================================================
@njit(cache=True)
def _gen_f3_lon_ny_orb30(
    high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    m5_end: np.ndarray, h1_atr: np.ndarray,
    ny_day_id: np.ndarray, ny_mod: np.ndarray,
):
    """
    Waits 30m AFTER London (03:00-03:30 NY) and COMEX (08:00-08:30 NY) open so open spread spikes settle!
    Fires on first clean M5 close beyond the 30m ORB (1x/side/session!).
    fam_id: 0=London ORB (03:30-07:30 NY), 1=COMEX ORB (08:30-13:00 NY).
    """
    n = len(close_p)
    max_n = n // 100 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    lh = -1e18; ll = 1e18; l_ok = False; l_u = False; l_d = False
    nh = -1e18; nl = 1e18; n_ok = False; n_u = False; n_d = False

    for i in range(60, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d
            lh = -1e18; ll = 1e18; l_ok = False; l_u = False; l_d = False
            nh = -1e18; nl = 1e18; n_ok = False; n_u = False; n_d = False

        nm = int(ny_mod[i])
        # Build London 30m ORB: 03:00..03:29 NY (180..209)
        if 180 <= nm < 210:
            if high_p[i] > lh: lh = high_p[i]
            if low_p[i] < ll: ll = low_p[i]
            l_ok = True
        # Build COMEX 30m ORB: 08:00..08:29 NY (480..509)
        if 480 <= nm < 510:
            if high_p[i] > nh: nh = high_p[i]
            if low_p[i] < nl: nl = low_p[i]
            n_ok = True

        if m5_end[i] == 0:
            continue
        a = h1_atr[i]
        if np.isnan(a) or a <= 1e-9:
            continue
        c = close_p[i]

        # London ORB trade window: 03:30..07:30 NY (210..450)
        if l_ok and 210 <= nm < 450 and (lh - ll) >= 0.20 * a and (lh - ll) <= 2.20 * a:
            if (not l_u) and c > lh + 0.05 * a:
                l_u = True
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
            elif (not l_d) and c < ll - 0.05 * a:
                l_d = True
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1

        # COMEX ORB trade window: 08:30..13:00 NY (510..780)
        if n_ok and 510 <= nm < 780 and (nh - nl) >= 0.25 * a and (nh - nl) <= 2.50 * a:
            if (not n_u) and c > nh + 0.05 * a:
                n_u = True
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 1; cnt += 1
            elif (not n_d) and c < nl - 0.05 * a:
                n_d = True
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 1; cnt += 1

    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# F4 — H1 Keltner Volatility-Channel Breakout Ignition (Slower Brother to P6_MACD!)
# ==============================================================================
@njit(cache=True)
def _gen_f4_h1_keltner_ign(
    close_p: np.ndarray, h1_e20: np.ndarray, h1_atr: np.ndarray,
    h4_e20: np.ndarray, h4_prev3: np.ndarray, gold_int_1d: np.ndarray,
    ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    On completed H1 bars (min % 60 == 59): price cleanly ignites OUTSIDE H1 Keltner Channel
    (H1_EMA20 +/- 1.25 * H1_ATR24) from inside on the prior H1 close, aligned with H4 slope!
    """
    n = len(close_p)
    max_n = n // 60 + 512
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    prev_state = 0  # -1 below lower KC, 0 inside, +1 above upper KC
    for i in range(240, n):
        t = int(utc_s[i])
        if ((t // 60) % 60) != 59:
            continue
        c = close_p[i]; e1 = h1_e20[i]; a = h1_atr[i]; e4 = h4_e20[i]; e4p = h4_prev3[i]
        if np.isnan(e1) or np.isnan(a) or a <= 1e-9 or np.isnan(e4) or np.isnan(e4p):
            prev_state = 0
            continue
        up_b = e1 + 1.25 * a
        dn_b = e1 - 1.25 * a
        st = 1 if c > up_b else (-1 if c < dn_b else 0)

        nm = int(ny_mins[i])
        if 30 <= nm < 20 * 60 + 30:
            gi = gold_int_1d[i] if not np.isnan(gold_int_1d[i]) else 0.0
            if st == 1 and prev_state <= 0 and c > e4 and e4 > e4p:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 1 if gi > 0.0 else 0; cnt += 1
            elif st == -1 and prev_state >= 0 and c < e4 and e4 < e4p:
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 1 if gi < 0.0 else 0; cnt += 1
        prev_state = st

    return ob[:cnt], os[:cnt], of[:cnt]


# ==============================================================================
# F5 — Institutional NY-VWAP Bounce / Reclaim WITH Dominant Trend
# ==============================================================================
@njit(cache=True)
def _gen_f5_vwap_reclaim(
    m5_end: np.ndarray, m5_o: np.ndarray, m5_h: np.ndarray, m5_l: np.ndarray, m5_c: np.ndarray,
    vwap: np.ndarray, h1_e50: np.ndarray, h4_e20: np.ndarray, h4_prev3: np.ndarray,
    h1_atr: np.ndarray, tv_rel: np.ndarray, ny_mins: np.ndarray, utc_s: np.ndarray,
):
    """
    Trend is clearly UP (c > H1_EMA50 & H4_EMA20 rising) or DOWN (c < H1_EMA50 & H4_EMA20 falling):
    On completed M5 bar, bar touches/dips through NY VWAP (l <= vwap + 0.12*a) and closes back
    decisively on the trend side of VWAP (c > vwap + 0.05*a and bullish bar c > o)!
    """
    n = len(m5_c)
    max_n = n // 25 + 1024
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    for i in range(240, n):
        if m5_end[i] == 0:
            continue
        nm = int(ny_mins[i])
        if nm < 120 or nm >= 20 * 60:
            continue
        o = m5_o[i]; h = m5_h[i]; l = m5_l[i]; c = m5_c[i]
        vw = vwap[i]; e1 = h1_e50[i]; e4 = h4_e20[i]; e4p = h4_prev3[i]; a = h1_atr[i]
        if np.isnan(o) or np.isnan(vw) or np.isnan(e1) or np.isnan(e4) or np.isnan(e4p) or np.isnan(a) or a <= 1e-9:
            continue
        if (h - l) < 0.12 * a:
            continue

        # Bullish VWAP bounce/reclaim in uptrend
        if c > e1 and c > e4 and e4 > e4p:
            if l <= vw + 0.12 * a and c >= vw + 0.06 * a and c > o and (c - o) >= 0.35 * (h - l):
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = 1; of[cnt] = 1 if l < vw else 0; cnt += 1
        # Bearish VWAP bounce/reclaim in downtrend
        elif c < e1 and c < e4 and e4 < e4p:
            if h >= vw - 0.12 * a and c <= vw - 0.06 * a and c < o and (o - c) >= 0.35 * (h - l):
                if cnt < max_n:
                    ob[cnt] = i; os[cnt] = -1; of[cnt] = 1 if h > vw else 0; cnt += 1

    ob, os, of = _dedup3(ob[:cnt], os[:cnt], of[:cnt], utc_s, 2700)
    return ob, os, of


# ==============================================================================
# F6 — Sovereign Multi-Day Donchian Trend Breakout (5-Day & 20-Day Turtle!)
# ==============================================================================
@njit(cache=True)
def _gen_f6_turtle_nd_bo(
    high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    ny_day_id: np.ndarray, ny_mins: np.ndarray,
    lookback_days: int = 20,
):
    """
    Strictly causal N-day (5d or 20d) structural High/Low breakout (1x/side/day!).
    Brother to MT5-verified P9_Ext10d (10-day, PF 1.354 / WR 69.5%!).
    """
    n = len(close_p)
    max_n = n // 200 + 256
    ob = np.empty(max_n, dtype=np.int64)
    os = np.empty(max_n, dtype=np.int8)
    of = np.empty(max_n, dtype=np.int8)
    cnt = 0

    cur_d = -1
    dh = -1e18; dl = 1e18
    h_ring = np.zeros(lookback_days, dtype=np.float64)
    l_ring = np.zeros(lookback_days, dtype=np.float64)
    d_cnt = 0
    nh = np.nan; nl = np.nan
    u_done = False; d_done = False

    for i in range(1, n):
        d = int(ny_day_id[i])
        if d != cur_d:
            if cur_d >= 0 and dh > dl:
                h_ring[d_cnt % lookback_days] = dh
                l_ring[d_cnt % lookback_days] = dl
                d_cnt += 1
                if d_cnt >= lookback_days:
                    mh = -1e18; ml = 1e18
                    for k in range(lookback_days):
                        if h_ring[k] > mh: mh = h_ring[k]
                        if l_ring[k] < ml: ml = l_ring[k]
                    nh = mh; nl = ml
            cur_d = d
            dh = high_p[i]; dl = low_p[i]
            u_done = False; d_done = False
        else:
            if high_p[i] > dh: dh = high_p[i]
            if low_p[i] < dl: dl = low_p[i]

        if np.isnan(nh) or np.isnan(nl):
            continue
        nm = int(ny_mins[i])
        if nm < 30 or nm >= 21 * 60:
            continue
        c = close_p[i]; pc = close_p[i - 1]
        if (not u_done) and pc < nh and c > nh:
            u_done = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = 1; of[cnt] = 0; cnt += 1
        elif (not d_done) and pc > nl and c < nl:
            d_done = True
            if cnt < max_n:
                ob[cnt] = i; os[cnt] = -1; of[cnt] = 0; cnt += 1

    return ob[:cnt], os[:cnt], of[:cnt]


def generate_v5_batch2_candidates(data: ApexV4Data, feats: dict[str, np.ndarray]) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Generate all 7 strictly-causal Batch-2 candidate streams."""
    out: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    out["V5_F1_SilverLead_M1"] = _gen_f1_silver_lead_fast(
        feats["xagusd_r15"], feats["gold_r15"], feats["usd6_r15"],
        data.ny_mins, data.utc_s, xag_thr=0.20,
    )
    out["V5_F2_InsideNR4_BO"] = _gen_f2_inside_nr4_bo(
        feats["high"], feats["low"], feats["close"],
        feats["h1_atr24"], data.ny_day_id, data.ny_mins,
    )
    out["V5_F3_LonNY_ORB30"] = _gen_f3_lon_ny_orb30(
        feats["high"], feats["low"], feats["close"],
        feats["v5_m5_end"], feats["h1_atr24"], data.ny_day_id, data.ny_mod,
    )
    out["V5_F4_H1_Keltner"] = _gen_f4_h1_keltner_ign(
        feats["close"], feats["h1_e20"], feats["h1_atr24"],
        feats["h4_ema20"], feats["h4_ema20_prev3"], feats["gold_intrinsic_r1d"],
        data.ny_mins, data.utc_s,
    )
    out["V5_F5_VWAP_Reclaim"] = _gen_f5_vwap_reclaim(
        feats["v5_m5_end"], feats["v5_m5_o"], feats["v5_m5_h"], feats["v5_m5_l"], feats["v5_m5_c"],
        feats["ny_day_vwap"], feats["h1_ema50"], feats["h4_ema20"], feats["h4_ema20_prev3"],
        feats["h1_atr24"], feats["tickvol_rel60"], data.ny_mins, data.utc_s,
    )
    out["V5_F6a_Turtle5d_BO"] = _gen_f6_turtle_nd_bo(
        feats["high"], feats["low"], feats["close"],
        data.ny_day_id, data.ny_mins, lookback_days=5,
    )
    out["V5_F6b_Turtle20d_BO"] = _gen_f6_turtle_nd_bo(
        feats["high"], feats["low"], feats["close"],
        data.ny_day_id, data.ny_mins, lookback_days=20,
    )
    return out


def build_batch2_signal_df(
    data: ApexV4Data,
    feats: dict[str, np.ndarray],
    bi: np.ndarray,
    sd: np.ndarray,
    pillar_name: str,
    sl_h1_mult: float = 1.25,
    sl_datr_floor: float = 0.35,
    exit_kind: str = "TP_16R",
    max_hold_min: int = 0,         # Fast Time-Exit! e.g. 60 or 90 min (0 = EOD only!)
    fam_id: np.ndarray | None = None,
    pre_news_exit: bool = True,
) -> pd.DataFrame:
    """Build standardized Signal DataFrame with optional fast Time-Exit (`max_hold_min`)!"""
    n = len(bi)
    if n == 0:
        return pd.DataFrame()
    ah1 = feats["h1_atr24"][bi]
    datr = feats["daily_atr14"][bi]
    datr_eff = np.where(np.isfinite(datr) & (datr > 0), datr, feats["ny_d1_atr14"][bi])
    sp_pts = np.maximum(feats["spread_pts"][bi], 32.0)
    sl_dist = enforce_hard_stop_floor(
        sl_h1_mult * ah1, datr_eff, ah1, sp_pts,
        costs=FXPRO_REAL_COSTS, min_datr_mult=sl_datr_floor, min_h1_mult=sl_h1_mult,
    )

    ttr = np.full(n, 1.0, dtype=np.float64)
    tor = np.full(n, 0.75, dtype=np.float64)
    if exit_kind == "EOD":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8); tp = np.zeros(n, dtype=np.float64)
    elif exit_kind == "TP_10R":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8); tp = sl_dist * 1.00
    elif exit_kind == "TP_12R":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8); tp = sl_dist * 1.20
    elif exit_kind == "TP_16R":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8); tp = sl_dist * 1.60
    elif exit_kind == "TP_20R":
        em = np.full(n, EXIT_MODE_FIXED, dtype=np.int8); tp = sl_dist * 2.00
    elif exit_kind == "PARTIAL_1R":
        em = np.full(n, EXIT_MODE_PARTIAL, dtype=np.int8); tp = sl_dist * 1.00; tor = np.full(n, 1.00, dtype=np.float64)
    elif exit_kind == "TRAIL_1R_075":
        em = np.full(n, EXIT_MODE_TRAIL, dtype=np.int8); tp = np.zeros(n, dtype=np.float64)
    else:
        raise ValueError(exit_kind)

    fe_s = np.zeros(n, dtype=np.int64)
    if pre_news_exit:
        nxt_n = feats["next_news_s"][bi]
        fe_s = np.where(nxt_n > 0, nxt_n - 300, 0).astype(np.int64)
    if max_hold_min > 0:
        entry_s = data.utc_s[np.minimum(bi + 1, len(data.utc_s) - 1)]
        time_cap = entry_s + int(max_hold_min) * 60
        fe_s = np.where((fe_s > 0) & (fe_s < time_cap), fe_s, time_cap).astype(np.int64)

    return pd.DataFrame({
        "_rid": np.arange(n, dtype=np.int64),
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
