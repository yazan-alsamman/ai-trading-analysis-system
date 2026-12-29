"""
GOLD APEX v5 — Strictly-Causal Extended Feature Library for Families A-E.

Wraps `apex_v4.features_v4.build_v4_features` and adds ONLY 100% causal, MQL5-portable,
closed-bar arrays required by the 12 new v5 candidate engines:
  1. M15 Bollinger-inside-Keltner Squeeze (`m15_sqz_len`), 4h M15 Range Box (`m15_box_hi/lo`, `m15_box_rel`),
     and M15 bar geometry (`m15_open`, `m15_high`, `m15_low`, `m15_close`)
  2. Morning Session State (`asia_rng_ratio`, `morn_above_vwap_frac`, `morn_eff`,
     `mins_since_dhi`, `mins_since_dlo`, `m5_wick_up`, `m5_wick_dn`, `m5_body`)
  3. Asymmetric Realized Downside/Upside Volatility Ratio (`down_up_vol_ratio`) & Trailing 4h Support/Res
  4. Orthogonal Cross-Asset Macro Decomposition:
     - `ca_rates_15`, `ca_rates_60`, `ca_rates_breadth_60` (Broad USD / US Real-Rates Shock Factor)
     - `ca_safehaven_15`, `ca_safehaven_60` (Pure JPY+CHF vs Risk-FX Safe-Haven Factor)
     - `gold_r15`, `gold_r60`, `gold_dvol` (Vol-normalized Gold returns for Silver Lead-Lag & Asia-London Gap)
     - `asia_macro_gap` (Asia-session Gold vs Macro-Implied repricing dislocation)
"""
from __future__ import annotations

import math
import numpy as np
from numba import njit

from apex_v4.data_v4 import ApexV4Data
from apex_v4.features_v4 import build_v4_features
from src.cross_data import _causal_vol_norm_returns


@njit(cache=True)
def _build_v5_micro_and_coil_arrays(
    open_p: np.ndarray,
    high_p: np.ndarray,
    low_p: np.ndarray,
    close_p: np.ndarray,
    utc_s: np.ndarray,
    ny_day_id: np.ndarray,
    ny_mins: np.ndarray,
    ny_vwap: np.ndarray,
    h1_atr24: np.ndarray,
    ash: np.ndarray,
    asl: np.ndarray,
    med20_rng: np.ndarray,
):
    """Strictly causal closed-bar M15 Squeeze/Box, M5 rejection geometry, Morning VWAP/Eff & Down/Up Vol."""
    n = len(close_p)

    m15_end = np.zeros(n, dtype=np.int8)
    m15_o_out = np.full(n, np.nan, dtype=np.float64)
    m15_h_out = np.full(n, np.nan, dtype=np.float64)
    m15_l_out = np.full(n, np.nan, dtype=np.float64)
    m15_c_out = np.full(n, np.nan, dtype=np.float64)
    m15_sqz_len = np.zeros(n, dtype=np.int32)
    m15_prev_sqz = np.zeros(n, dtype=np.int32)
    m15_box_hi = np.full(n, np.nan, dtype=np.float64)
    m15_box_lo = np.full(n, np.nan, dtype=np.float64)
    m15_prev_box_hi = np.full(n, np.nan, dtype=np.float64)
    m15_prev_box_lo = np.full(n, np.nan, dtype=np.float64)

    m5_end_v5 = np.zeros(n, dtype=np.int8)
    m5_o_out = np.full(n, np.nan, dtype=np.float64)
    m5_h_out = np.full(n, np.nan, dtype=np.float64)
    m5_l_out = np.full(n, np.nan, dtype=np.float64)
    m5_c_out = np.full(n, np.nan, dtype=np.float64)

    asia_rng_ratio = np.full(n, np.nan, dtype=np.float64)
    morn_vwap_frac = np.full(n, np.nan, dtype=np.float64)
    morn_eff = np.full(n, np.nan, dtype=np.float64)
    mins_since_dhi = np.zeros(n, dtype=np.int32)
    mins_since_dlo = np.zeros(n, dtype=np.int32)
    down_up_vol = np.full(n, 1.0, dtype=np.float64)

    # M15 state (20-bar rolling close/high/low rings + ATR20)
    cur_m15 = -1
    m15_has = False
    mo = 0.0; mh = -1e18; ml = 1e18; mc = 0.0
    c_ring = np.zeros(20, dtype=np.float64)
    h_ring = np.zeros(16, dtype=np.float64)
    l_ring = np.zeros(16, dtype=np.float64)
    m15_cnt = 0
    m15_atr20 = np.nan
    m15_last_c = np.nan
    sqz_run = 0
    prev_sqz_run = 0
    last_box_hi = np.nan
    last_box_lo = np.nan

    # M5 state
    cur_m5 = -1
    m5_has = False
    o5 = 0.0; h5 = -1e18; l5 = 1e18; c5 = 0.0

    # NY Day morning / extreme timers
    cur_d = -1
    d_hi = -1e18; d_lo = 1e18
    last_hi_i = 0; last_lo_i = 0
    morn_bars = 0; morn_above = 0
    morn_start_c = np.nan; morn_path = 0.0
    prev_c_morn = np.nan

    # Asymmetric M1 downside vs upside realized volatility (EMA 60)
    down_var = 0.0; up_var = 0.0
    var_init = False
    alpha_v = 2.0 / 61.0

    for i in range(n):
        t = int(utc_s[i])
        o = open_p[i]; h = high_p[i]; l = low_p[i]; c = close_p[i]
        d = int(ny_day_id[i])
        nm = int(ny_mins[i])

        # 1. Asymmetric Down/Up Volatility Ratio (causal M1 close-to-close)
        if i > 0 and close_p[i - 1] > 0.0 and (t - int(utc_s[i - 1])) <= 600:
            r1 = (c - close_p[i - 1]) / close_p[i - 1]
            r2 = r1 * r1
            if not var_init:
                down_var = r2 if r1 < 0.0 else 1e-10
                up_var = r2 if r1 > 0.0 else 1e-10
                var_init = True
            else:
                if r1 < 0.0:
                    down_var = alpha_v * r2 + (1.0 - alpha_v) * down_var
                    up_var = (1.0 - alpha_v) * up_var
                elif r1 > 0.0:
                    up_var = alpha_v * r2 + (1.0 - alpha_v) * up_var
                    down_var = (1.0 - alpha_v) * down_var
            ratio = math.sqrt((down_var + 1e-12) / (up_var + 1e-12))
            if ratio < 0.25:
                ratio = 0.25
            elif ratio > 4.0:
                ratio = 4.0
            down_up_vol[i] = ratio

        # 2. NY Day state (Morning VWAP fraction, Morning Efficiency, Minutes since DHi/DLo)
        if d != cur_d:
            cur_d = d
            d_hi = h; d_lo = l
            last_hi_i = i; last_lo_i = i
            morn_bars = 0; morn_above = 0
            morn_start_c = np.nan; morn_path = 0.0; prev_c_morn = np.nan
        else:
            if h > d_hi:
                d_hi = h; last_hi_i = i
            if l < d_lo:
                d_lo = l; last_lo_i = i

        mins_since_dhi[i] = i - last_hi_i
        mins_since_dlo[i] = i - last_lo_i

        # Completed Asia Range Ratio (valid once ny_mins >= 480)
        if nm >= 480 and (not np.isnan(ash[i])) and (not np.isnan(asl[i])) and (not np.isnan(med20_rng[i])) and med20_rng[i] > 1e-9:
            asia_rng_ratio[i] = (ash[i] - asl[i]) / med20_rng[i]

        # Morning tracker (London + NY morning: ny_mins 480..1080)
        if nm >= 480:
            if np.isnan(morn_start_c):
                morn_start_c = c
            morn_bars += 1
            if (not np.isnan(ny_vwap[i])) and c > ny_vwap[i]:
                morn_above += 1
            if morn_bars >= 30:
                morn_vwap_frac[i] = float(morn_above) / float(morn_bars)
                if d_hi > d_lo + 1e-9:
                    morn_eff[i] = abs(c - morn_start_c) / (d_hi - d_lo)

        # 3. Completed M5 bar (utc_s // 300, closes on min % 5 == 4)
        b5 = t // 300
        if m5_has and b5 != cur_m5:
            m5_has = False
        if not m5_has:
            cur_m5 = b5; o5 = o; h5 = h; l5 = l; c5 = c; m5_has = True
        else:
            if h > h5: h5 = h
            if l < l5: l5 = l
            c5 = c
        if ((t // 60) % 5) == 4:
            m5_end_v5[i] = 1
            m5_o_out[i] = o5; m5_h_out[i] = h5; m5_l_out[i] = l5; m5_c_out[i] = c5
            m5_has = False

        # 4. Completed M15 bar (utc_s // 900, closes on min % 15 == 14)
        b15 = t // 900
        if m15_has and b15 != cur_m15:
            # Finalize missed bucket boundary before starting new bar
            tr15 = mh - ml
            if m15_cnt > 0 and not np.isnan(m15_last_c):
                tr15 = max(tr15, max(abs(mh - m15_last_c), abs(ml - m15_last_c)))
                m15_atr20 = m15_atr20 + (tr15 - m15_atr20) / 20.0
            else:
                m15_atr20 = tr15
            c_ring[m15_cnt % 20] = mc
            h_ring[m15_cnt % 16] = mh
            l_ring[m15_cnt % 16] = ml
            m15_last_c = mc
            m15_cnt += 1
            if m15_cnt >= 20:
                s_c = 0.0
                for k in range(20):
                    s_c += c_ring[k]
                mu = s_c / 20.0
                v_c = 0.0
                for k in range(20):
                    dv = c_ring[k] - mu
                    v_c += dv * dv
                sd = math.sqrt(v_c / 20.0)
                prev_sqz_run = sqz_run
                if 2.0 * sd < 1.5 * m15_atr20:
                    sqz_run += 1
                else:
                    sqz_run = 0
                bh = -1e18; bl = 1e18
                for k in range(16):
                    if h_ring[k] > bh: bh = h_ring[k]
                    if l_ring[k] < bl: bl = l_ring[k]
                last_box_hi = bh; last_box_lo = bl
            m15_has = False

        if not m15_has:
            cur_m15 = b15; mo = o; mh = h; ml = l; mc = c; m15_has = True
        else:
            if h > mh: mh = h
            if l < ml: ml = l
            mc = c

        # Emit strictly-prior box/squeeze before current M15 closes
        if m15_cnt >= 20:
            m15_prev_sqz[i] = sqz_run
            m15_prev_box_hi[i] = last_box_hi
            m15_prev_box_lo[i] = last_box_lo

        if ((t // 60) % 15) == 14:
            m15_end[i] = 1
            m15_o_out[i] = mo; m15_h_out[i] = mh; m15_l_out[i] = ml; m15_c_out[i] = mc
            # Capture prior 16-bar box & prior sqz BEFORE adding current breakout bar!
            if m15_cnt >= 20:
                m15_prev_sqz[i] = sqz_run
                m15_prev_box_hi[i] = last_box_hi
                m15_prev_box_lo[i] = last_box_lo

            tr15 = mh - ml
            if m15_cnt > 0 and not np.isnan(m15_last_c):
                tr15 = max(tr15, max(abs(mh - m15_last_c), abs(ml - m15_last_c)))
                m15_atr20 = m15_atr20 + (tr15 - m15_atr20) / 20.0
            else:
                m15_atr20 = tr15
            c_ring[m15_cnt % 20] = mc
            h_ring[m15_cnt % 16] = mh
            l_ring[m15_cnt % 16] = ml
            m15_last_c = mc
            m15_cnt += 1
            if m15_cnt >= 20:
                s_c = 0.0
                for k in range(20):
                    s_c += c_ring[k]
                mu = s_c / 20.0
                v_c = 0.0
                for k in range(20):
                    dv = c_ring[k] - mu
                    v_c += dv * dv
                sd = math.sqrt(v_c / 20.0)
                prev_sqz_run = sqz_run
                if 2.0 * sd < 1.5 * m15_atr20:
                    sqz_run += 1
                else:
                    sqz_run = 0
                bh = -1e18; bl = 1e18
                for k in range(16):
                    if h_ring[k] > bh: bh = h_ring[k]
                    if l_ring[k] < bl: bl = l_ring[k]
                last_box_hi = bh; last_box_lo = bl
            m15_has = False

        if m15_cnt >= 20:
            m15_sqz_len[i] = sqz_run
            m15_box_hi[i] = last_box_hi
            m15_box_lo[i] = last_box_lo

    return (
        m15_end, m15_o_out, m15_h_out, m15_l_out, m15_c_out,
        m15_sqz_len, m15_prev_sqz, m15_box_hi, m15_box_lo, m15_prev_box_hi, m15_prev_box_lo,
        m5_end_v5, m5_o_out, m5_h_out, m5_l_out, m5_c_out,
        asia_rng_ratio, morn_vwap_frac, morn_eff, mins_since_dhi, mins_since_dlo, down_up_vol,
    )


@njit(cache=True)
def _build_asia_macro_gap(
    gold_c: np.ndarray,
    gold_dvol: np.ndarray,
    xag_c: np.ndarray,
    xag_dvol: np.ndarray,
    eur_c: np.ndarray,
    eur_dvol: np.ndarray,
    jpy_c: np.ndarray,
    jpy_dvol: np.ndarray,
    cad_c: np.ndarray,
    cad_dvol: np.ndarray,
    chf_c: np.ndarray,
    chf_dvol: np.ndarray,
    aud_c: np.ndarray,
    aud_dvol: np.ndarray,
    gbp_c: np.ndarray,
    gbp_dvol: np.ndarray,
    ny_day_id: np.ndarray,
    ny_mins: np.ndarray,
):
    """
    Strictly causal Asia-session (NY day start -> current bar) Gold vs Macro-Implied return gap!
    At London Open (ny_mins ~ 525 = 02:45 NY), positive gap means FX+Silver rallied for Gold
    more than Gold moved in Asia -> bullish repricing expected!
    """
    n = len(gold_c)
    gap = np.full(n, np.nan, dtype=np.float64)
    cur_d = -1
    go = np.nan; xo = np.nan; eo = np.nan; jo = np.nan; co = np.nan; fo = np.nan; ao = np.nan; po = np.nan

    for i in range(n):
        d = int(ny_day_id[i])
        if d != cur_d:
            cur_d = d
            go = gold_c[i]; xo = xag_c[i]; eo = eur_c[i]; jo = jpy_c[i]
            co = cad_c[i]; fo = chf_c[i]; ao = aud_c[i]; po = gbp_c[i]

        nm = int(ny_mins[i])
        if nm < 120 or nm > 600:
            continue
        if np.isnan(go) or go <= 0.0 or np.isnan(gold_dvol[i]) or gold_dvol[i] <= 1e-6:
            continue
        if np.isnan(xo) or xo <= 0.0 or np.isnan(xag_c[i]) or np.isnan(xag_dvol[i]) or xag_dvol[i] <= 1e-6:
            continue

        rg = ((gold_c[i] / go) - 1.0) / gold_dvol[i]
        rx = ((xag_c[i] / xo) - 1.0) / xag_dvol[i]

        num = 0.0; den = 0.0
        if (not np.isnan(eo)) and eo > 0.0 and (not np.isnan(eur_c[i])) and (not np.isnan(eur_dvol[i])) and eur_dvol[i] > 1e-6:
            num += -0.52 * (((eur_c[i] / eo) - 1.0) / eur_dvol[i]); den += 0.52
        if (not np.isnan(jo)) and jo > 0.0 and (not np.isnan(jpy_c[i])) and (not np.isnan(jpy_dvol[i])) and jpy_dvol[i] > 1e-6:
            num += 0.14 * (((jpy_c[i] / jo) - 1.0) / jpy_dvol[i]); den += 0.14
        if (not np.isnan(po)) and po > 0.0 and (not np.isnan(gbp_c[i])) and (not np.isnan(gbp_dvol[i])) and gbp_dvol[i] > 1e-6:
            num += -0.12 * (((gbp_c[i] / po) - 1.0) / gbp_dvol[i]); den += 0.12
        if (not np.isnan(co)) and co > 0.0 and (not np.isnan(cad_c[i])) and (not np.isnan(cad_dvol[i])) and cad_dvol[i] > 1e-6:
            num += 0.09 * (((cad_c[i] / co) - 1.0) / cad_dvol[i]); den += 0.09
        if (not np.isnan(ao)) and ao > 0.0 and (not np.isnan(aud_c[i])) and (not np.isnan(aud_dvol[i])) and aud_dvol[i] > 1e-6:
            num += -0.08 * (((aud_c[i] / ao) - 1.0) / aud_dvol[i]); den += 0.08
        if (not np.isnan(fo)) and fo > 0.0 and (not np.isnan(chf_c[i])) and (not np.isnan(chf_dvol[i])) and chf_dvol[i] > 1e-6:
            num += 0.05 * (((chf_c[i] / fo) - 1.0) / chf_dvol[i]); den += 0.05

        if den >= 0.50:
            usd_asia = num / den
            implied = -0.60 * usd_asia + 0.50 * rx
            gap[i] = implied - rg

    return gap


def build_v5_features(data: ApexV4Data) -> dict[str, np.ndarray]:
    """Build complete v4 + v5 strictly-causal feature dictionary."""
    feats = build_v4_features(data)

    (
        m15_end, m15_o, m15_h, m15_l, m15_c,
        m15_sqz_len, m15_prev_sqz, m15_box_hi, m15_box_lo, m15_prev_box_hi, m15_prev_box_lo,
        m5_end_v5, m5_o, m5_h, m5_l, m5_c,
        asia_rng_ratio, morn_vwap_frac, morn_eff, mins_since_dhi, mins_since_dlo, down_up_vol,
    ) = _build_v5_micro_and_coil_arrays(
        feats["open"], feats["high"], feats["low"], feats["close"],
        data.utc_s, data.ny_day_id, data.ny_mins, feats["ny_day_vwap"],
        feats["h1_atr24"], feats["ash"], feats["asl"], feats["med20_rng"],
    )

    feats.update({
        "v5_m15_end": m15_end, "v5_m15_o": m15_o, "v5_m15_h": m15_h, "v5_m15_l": m15_l, "v5_m15_c": m15_c,
        "v5_m15_sqz_len": m15_sqz_len, "v5_m15_prev_sqz": m15_prev_sqz,
        "v5_m15_box_hi": m15_box_hi, "v5_m15_box_lo": m15_box_lo,
        "v5_m15_prev_box_hi": m15_prev_box_hi, "v5_m15_prev_box_lo": m15_prev_box_lo,
        "v5_m5_end": m5_end_v5, "v5_m5_o": m5_o, "v5_m5_h": m5_h, "v5_m5_l": m5_l, "v5_m5_c": m5_c,
        "v5_asia_rng_ratio": asia_rng_ratio,
        "v5_morn_vwap_frac": morn_vwap_frac,
        "v5_morn_eff": morn_eff,
        "v5_mins_since_dhi": mins_since_dhi,
        "v5_mins_since_dlo": mins_since_dlo,
        "v5_down_up_vol": down_up_vol,
    })

    # Causal Gold & FX daily vol + Gold vol-norm 15m/60m returns
    did = feats["srv_day_id"]
    dvols: dict[str, np.ndarray] = {}
    _, g_r15, _, g_r60, _, _, _, g_dv = _causal_vol_norm_returns(feats["close"], did)
    feats["gold_r15"] = g_r15
    feats["gold_r60"] = g_r60
    dvols["GOLD"] = g_dv
    for sym in ("XAGUSD", "EURUSD", "USDJPY", "USDCAD", "USDCHF", "AUDUSD", "GBPUSD"):
        _, _, _, _, _, _, _, dv = _causal_vol_norm_returns(data.cross_px[sym], did)
        dvols[sym] = dv

    # Factor 1: Broad USD / Real-Rates Shock + Cross-Pair Breadth (how many of 6 pairs agree on USD direction!)
    fx_usd_sign = [
        ("eurusd", -1.0), ("gbpusd", -1.0), ("audusd", -1.0),
        ("usdjpy", +1.0), ("usdcad", +1.0), ("usdchf", +1.0),
    ]
    for suf in ("r15", "r60"):
        s_val = np.zeros(len(did), dtype=np.float64)
        s_cnt = np.zeros(len(did), dtype=np.float64)
        n_pos = np.zeros(len(did), dtype=np.float64)
        n_neg = np.zeros(len(did), dtype=np.float64)
        for k, sgn in fx_usd_sign:
            arr = feats[f"{k}_{suf}"] * sgn
            ok = np.isfinite(arr)
            s_val = np.where(ok, s_val + arr, s_val)
            s_cnt = np.where(ok, s_cnt + 1.0, s_cnt)
            n_pos = np.where(ok & (arr > 0.03), n_pos + 1.0, n_pos)
            n_neg = np.where(ok & (arr < -0.03), n_neg + 1.0, n_neg)
        with np.errstate(divide="ignore", invalid="ignore"):
            feats[f"v5_rates_{suf}"] = np.where(s_cnt >= 4.0, s_val / s_cnt, np.nan)
            feats[f"v5_rates_breadth_{suf}"] = np.where(s_cnt >= 4.0, (n_pos - n_neg) / s_cnt, np.nan)

    # Factor 2: Pure Safe-Haven / Risk-Off Factor (JPY + CHF rally while AUD + Carry FX plunge!)
    for suf in ("r15", "r60"):
        jpy = feats[f"usdjpy_{suf}"]
        chf = feats[f"usdchf_{suf}"]
        aud = feats[f"audusd_{suf}"]
        car = feats[f"carry_{suf}"]
        # Positive = Risk-Off Flight-to-Safety (USDJPY down, USDCHF down, AUD down, Carry down)
        num = np.zeros(len(did), dtype=np.float64)
        den = np.zeros(len(did), dtype=np.float64)
        for arr, w in ((jpy, -0.35), (chf, -0.20), (aud, -0.20), (car, -0.25)):
            ok = np.isfinite(arr)
            num = np.where(ok, num + w * arr, num)
            den = np.where(ok, den + abs(w), den)
        with np.errstate(divide="ignore", invalid="ignore"):
            feats[f"v5_safehaven_{suf}"] = np.where(den >= 0.55, num / den, np.nan)

    # Asia-to-London Macro Repricing Gap
    feats["v5_asia_macro_gap"] = _build_asia_macro_gap(
        feats["close"], dvols["GOLD"],
        data.cross_px["XAGUSD"], dvols["XAGUSD"],
        data.cross_px["EURUSD"], dvols["EURUSD"],
        data.cross_px["USDJPY"], dvols["USDJPY"],
        data.cross_px["USDCAD"], dvols["USDCAD"],
        data.cross_px["USDCHF"], dvols["USDCHF"],
        data.cross_px["AUDUSD"], dvols["AUDUSD"],
        data.cross_px["GBPUSD"], dvols["GBPUSD"],
        data.ny_day_id, data.ny_mins,
    )
    return feats
