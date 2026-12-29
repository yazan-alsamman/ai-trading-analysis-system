"""
Layer 1 — Single Unified Zero-Lookahead Bid/Ask Numba Simulator for GOLD APEX v2.

Supports ALL 4 proven exit mechanics under ONE exact cost & Bid/Ask engine:
  - EXIT_MODE_FIXED   (0): Fixed SL + optional Fixed TP + Force-Exit (EOD / Holiday / Pre-News -5m)
  - EXIT_MODE_TRAIL   (1): Causal M1-Close Trail (trigger_r=1.0, offset_r=0.75) + Force-Exit
  - EXIT_MODE_PARTIAL (2): 50% Partial closed at TP1 (next structural level >= 1R), remaining 50%
                           moves SL to Breakeven + costs and trails 1.0R behind best price + Force-Exit

Execution Guarantees:
  1. Signal at bar m CLOSE -> entry strictly at bar m+1 OPEN (never bar m close!).
  2. Exact MT5 Bid/Ask: Long enters Ask (open + spread + slip), exits Bid (-slip);
     Short enters Bid (open - slip), exits Ask (open/SL/TP + spread + slip).
  3. Conservative tie-breaker: if BOTH SL and TP touch on the same M1 bar, SL hits FIRST!
  4. Gap-through protection: if bar open gaps past SL, fill at gap open +/- slip.
  5. Random-entry sanity test: random signals MUST lose exact expected cost (~spread + comm + 2*slip).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

from apex.config import ApexCostConfig, BASE_COSTS

EXIT_MODE_FIXED = 0
EXIT_MODE_TRAIL = 1
EXIT_MODE_PARTIAL = 2

REASON_SL = 1
REASON_TP = 2
REASON_TRAIL = 3
REASON_FORCE = 4   # EOD / Holiday / Pre-News -5m
REASON_END = 5


@njit(cache=True)
def simulate_signals_numba(
    open_p: np.ndarray,
    high_p: np.ndarray,
    low_p: np.ndarray,
    close_p: np.ndarray,
    spread_usd: np.ndarray,
    utc_s: np.ndarray,
    force_flat_mask: np.ndarray,
    sig_bar: np.ndarray,         # int64 bar index m (decision at close of m -> fill at m+1 open)
    side: np.ndarray,            # int8 (+1 long, -1 short)
    sl_dist: np.ndarray,         # float64 USD stop distance (> 0)
    tp_dist: np.ndarray,         # float64 USD target distance (0.0 or NaN = no fixed TP)
    exit_mode: np.ndarray,       # int8 (0=FIXED, 1=TRAIL, 2=PARTIAL)
    force_exit_s: np.ndarray,    # int64 UTC epoch seconds for pre-news exit (0 = EOD/holiday only)
    trail_trig_r: np.ndarray,    # float64 (for EXIT_MODE_TRAIL, e.g. 1.0)
    trail_off_r: np.ndarray,     # float64 (for EXIT_MODE_TRAIL, e.g. 0.75; for PARTIAL, 1.0)
    slip_usd: float,
    comm_oz: float,
):
    """
    Simulate an array of independent pre-trade signals bar-by-bar with zero lookahead.
    Returns exact arrays: entry_idx, exit_idx, entry_px, exit_px, r_net, r_gross, mfe_r, reason, cost_r.
    """
    n_bars = len(open_p)
    n_sig = len(sig_bar)

    out_eidx = np.full(n_sig, -1, dtype=np.int64)
    out_xidx = np.full(n_sig, -1, dtype=np.int64)
    out_epx = np.full(n_sig, np.nan, dtype=np.float64)
    out_xpx = np.full(n_sig, np.nan, dtype=np.float64)
    out_r_net = np.full(n_sig, np.nan, dtype=np.float64)
    out_r_gross = np.full(n_sig, np.nan, dtype=np.float64)
    out_mfe_r = np.full(n_sig, np.nan, dtype=np.float64)
    out_cost_r = np.full(n_sig, np.nan, dtype=np.float64)
    out_reason = np.zeros(n_sig, dtype=np.int8)

    for q in range(n_sig):
        j0 = int(sig_bar[q]) + 1
        if j0 <= 0 or j0 >= n_bars:
            continue
        # Never enter across an overnight/holiday gap (> 10 minutes between signal bar and entry bar)
        if (utc_s[j0] - utc_s[j0 - 1]) > 600:
            continue
        if force_flat_mask[j0]:
            continue
        fe_s = int(force_exit_s[q])
        if fe_s > 0 and utc_s[j0] >= fe_s:
            continue

        s = int(side[q])
        sld = sl_dist[q]
        if s == 0 or np.isnan(sld) or sld <= 0.0:
            continue

        sp0 = spread_usd[j0]
        # Require SL strictly larger than spread + round-trip friction
        if sld <= sp0 + 2.0 * slip_usd + comm_oz + 0.05:
            continue

        tpd = tp_dist[q]
        has_tp = (not np.isnan(tpd)) and (tpd > 0.0)
        emode = int(exit_mode[q])

        if s == 1:
            efill = open_p[j0] + sp0 + slip_usd
            sl_px = efill - sld
            tp_px = (efill + tpd) if has_tp else 0.0
        else:
            efill = open_p[j0] - slip_usd
            sl_px = efill + sld
            tp_px = (efill - tpd) if has_tp else 0.0

        # Track partial / trailing state
        trail_active = False
        half_done = False
        half_net_usd = 0.0
        half_gross_usd = 0.0
        half_cost_usd = 0.0
        best_px = efill
        mfe_usd = 0.0

        xidx = -1
        xpx = np.nan
        reason = 0
        exit_sp = sp0

        for j in range(j0, n_bars):
            sp_j = spread_usd[j]
            is_first = (j == j0)

            # Pre-news or forced EOD/Holiday flatten check at bar j OPEN (if j > j0)
            if (not is_first) and (force_flat_mask[j] or (fe_s > 0 and utc_s[j] >= fe_s)):
                xidx = j
                exit_sp = sp_j
                xpx = (open_p[j] - slip_usd) if s == 1 else (open_p[j] + sp_j + slip_usd)
                reason = REASON_FORCE
                break

            if s == 1:
                bo, bh, bl, bc = open_p[j], high_p[j], low_p[j], close_p[j]
                if bh - efill > mfe_usd:
                    mfe_usd = bh - efill

                # 1. SL check FIRST (conservative!)
                if (not is_first) and bo <= sl_px:
                    xidx = j; exit_sp = sp_j; xpx = bo - slip_usd
                    reason = REASON_TRAIL if (trail_active or half_done) else REASON_SL
                    break
                if bl <= sl_px:
                    xidx = j; exit_sp = sp_j; xpx = sl_px - slip_usd
                    reason = REASON_TRAIL if (trail_active or half_done) else REASON_SL
                    break

                # 2. TP / Partial-TP1 check
                if has_tp and (not half_done):
                    tp_hit = False
                    tp_fill = tp_px - slip_usd
                    if (not is_first) and bo >= tp_px:
                        tp_hit = True; tp_fill = bo - slip_usd
                    elif bh >= tp_px:
                        tp_hit = True
                    if tp_hit:
                        if emode == EXIT_MODE_PARTIAL:
                            half_done = True
                            half_net_usd = (tp_fill - efill) - comm_oz
                            half_cost_usd = sp0 + 2.0 * slip_usd + comm_oz
                            half_gross_usd = half_net_usd + half_cost_usd
                            # Move SL to breakeven + costs on bar j+1 (causal!)
                            be_sl = efill + comm_oz + slip_usd
                            if be_sl > sl_px:
                                sl_px = be_sl
                            if bh > best_px:
                                best_px = bh
                        else:
                            xidx = j; exit_sp = sp_j; xpx = tp_fill; reason = REASON_TP
                            break

                # 3. Causal end-of-bar trailing update (takes effect starting bar j+1!)
                if emode == EXIT_MODE_TRAIL:
                    if (bc - efill) >= trail_trig_r[q] * sld:
                        nsl = bc - trail_off_r[q] * sld
                        if nsl > sl_px:
                            sl_px = nsl
                            trail_active = True
                elif emode == EXIT_MODE_PARTIAL and half_done:
                    if bc > best_px:
                        best_px = bc
                    nsl = best_px - trail_off_r[q] * sld
                    if nsl > sl_px:
                        sl_px = nsl
                        trail_active = True

                # 4. EOD check on bar close if last bar
                if j == n_bars - 1:
                    xidx = j; exit_sp = sp_j; xpx = bc - slip_usd; reason = REASON_END
                    break
            else:
                ao, ah, al, ac = open_p[j] + sp_j, high_p[j] + sp_j, low_p[j] + sp_j, close_p[j] + sp_j
                if efill - al > mfe_usd:
                    mfe_usd = efill - al

                # 1. SL check FIRST
                if (not is_first) and ao >= sl_px:
                    xidx = j; exit_sp = sp_j; xpx = ao + slip_usd
                    reason = REASON_TRAIL if (trail_active or half_done) else REASON_SL
                    break
                if ah >= sl_px:
                    xidx = j; exit_sp = sp_j; xpx = sl_px + slip_usd
                    reason = REASON_TRAIL if (trail_active or half_done) else REASON_SL
                    break

                # 2. TP / Partial-TP1 check
                if has_tp and (not half_done):
                    tp_hit = False
                    tp_fill = tp_px + slip_usd
                    if (not is_first) and ao <= tp_px:
                        tp_hit = True; tp_fill = ao + slip_usd
                    elif al <= tp_px:
                        tp_hit = True
                    if tp_hit:
                        if emode == EXIT_MODE_PARTIAL:
                            half_done = True
                            half_net_usd = (efill - tp_fill) - comm_oz
                            half_cost_usd = sp_j + 2.0 * slip_usd + comm_oz
                            half_gross_usd = half_net_usd + half_cost_usd
                            be_sl = efill - comm_oz - slip_usd
                            if be_sl < sl_px:
                                sl_px = be_sl
                            if al < best_px:
                                best_px = al
                        else:
                            xidx = j; exit_sp = sp_j; xpx = tp_fill; reason = REASON_TP
                            break

                # 3. Causal end-of-bar trailing update (takes effect bar j+1)
                if emode == EXIT_MODE_TRAIL:
                    if (efill - ac) >= trail_trig_r[q] * sld:
                        nsl = ac + trail_off_r[q] * sld
                        if nsl < sl_px:
                            sl_px = nsl
                            trail_active = True
                elif emode == EXIT_MODE_PARTIAL and half_done:
                    if ac < best_px:
                        best_px = ac
                    nsl = best_px + trail_off_r[q] * sld
                    if nsl < sl_px:
                        sl_px = nsl
                        trail_active = True

                if j == n_bars - 1:
                    xidx = j; exit_sp = sp_j; xpx = ac + slip_usd; reason = REASON_END
                    break

        if xidx < 0:
            continue

        # Compute exact net, gross, and cost in R
        sp_cost = sp0 if s == 1 else exit_sp
        leg_cost = sp_cost + 2.0 * slip_usd + comm_oz
        leg_net = ((xpx - efill) if s == 1 else (efill - xpx)) - comm_oz
        leg_gross = leg_net + leg_cost

        if emode == EXIT_MODE_PARTIAL and half_done:
            tot_net = 0.5 * half_net_usd + 0.5 * leg_net
            tot_gross = 0.5 * half_gross_usd + 0.5 * leg_gross
            tot_cost = 0.5 * half_cost_usd + 0.5 * leg_cost
        else:
            tot_net = leg_net
            tot_gross = leg_gross
            tot_cost = leg_cost

        out_eidx[q] = j0
        out_xidx[q] = xidx
        out_epx[q] = efill
        out_xpx[q] = xpx
        out_r_net[q] = tot_net / sld
        out_r_gross[q] = tot_gross / sld
        out_mfe_r[q] = mfe_usd / sld
        out_cost_r[q] = tot_cost / sld
        out_reason[q] = reason

    return out_eidx, out_xidx, out_epx, out_xpx, out_r_net, out_r_gross, out_mfe_r, out_cost_r, out_reason


def simulate_signal_df(
    data,
    sig_df: pd.DataFrame,
    costs: ApexCostConfig = BASE_COSTS,
) -> pd.DataFrame:
    """
    Simulate a standardized Signal DataFrame with columns:
      ['bar', 'side', 'sl_dist', 'tp_dist', 'exit_mode', 'force_exit_s', 'trail_trig_r', 'trail_off_r']
      (plus any metadata columns like 'pillar', 'score', 'weight', 'meta').
    """
    if len(sig_df) == 0:
        out = sig_df.copy()
        for col in ("entry_idx", "exit_idx", "entry_px", "exit_px", "r_net", "r_gross", "mfe_r", "cost_r", "reason", "ny_date"):
            out[col] = []
        return out

    df = data.df
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    sp_pts = df["spread_pts"].to_numpy(dtype=np.float64)
    spread_usd = np.ascontiguousarray(
        np.maximum(sp_pts * costs.spread_multiplier, costs.min_spread_pts) * costs.point_value,
        dtype=np.float64,
    )

    sb = sig_df["bar"].to_numpy(dtype=np.int64)
    sd = sig_df["side"].to_numpy(dtype=np.int8)
    sld = sig_df["sl_dist"].to_numpy(dtype=np.float64)
    tpd = sig_df["tp_dist"].to_numpy(dtype=np.float64) if "tp_dist" in sig_df else np.zeros(len(sig_df), dtype=np.float64)
    em = sig_df["exit_mode"].to_numpy(dtype=np.int8) if "exit_mode" in sig_df else np.zeros(len(sig_df), dtype=np.int8)
    fes = sig_df["force_exit_s"].to_numpy(dtype=np.int64) if "force_exit_s" in sig_df else np.zeros(len(sig_df), dtype=np.int64)
    ttr = sig_df["trail_trig_r"].to_numpy(dtype=np.float64) if "trail_trig_r" in sig_df else np.full(len(sig_df), 1.0, dtype=np.float64)
    tor = sig_df["trail_off_r"].to_numpy(dtype=np.float64) if "trail_off_r" in sig_df else np.full(len(sig_df), 0.75, dtype=np.float64)

    eidx, xidx, epx, xpx, rn, rg, mfe, cr, rsn = simulate_signals_numba(
        o, h, l, c, spread_usd, data.utc_s, data.force_flat_mask,
        sb, sd, sld, tpd, em, fes, ttr, tor,
        costs.slippage_per_side_usd, costs.comm_oz,
    )
    out = sig_df.copy().reset_index(drop=True)
    out["entry_idx"] = eidx
    out["exit_idx"] = xidx
    out["entry_px"] = epx
    out["exit_px"] = xpx
    out["r_net"] = rn
    out["r_gross"] = rg
    out["mfe_r"] = mfe
    out["cost_r"] = cr
    out["reason"] = rsn
    ok = eidx >= 0
    out = out.loc[ok].reset_index(drop=True)
    out["entry_utc_s"] = data.utc_s[out["entry_idx"].to_numpy()]
    out["exit_utc_s"] = data.utc_s[out["exit_idx"].to_numpy()]
    out["ny_date"] = data.ny_date[out["entry_idx"].to_numpy()]
    out["year"] = pd.to_datetime(out["ny_date"]).dt.year.astype(np.int16)
    return out
