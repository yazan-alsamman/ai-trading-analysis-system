"""Fast first-touch labeler for MARKET-entry candidates (controls prototype).

Same price rules as research/engine/sim.py, but every candidate is labeled
independently (overlapping candidates are allowed), which is what meta-labeling
needs. Only `entry_kind == "market"` is handled here; stop/limit entries belong
to the shared labeler (see DESIGN.md, "what we need from the other components").

Rules (identical to engine/sim.py):
- bars are BID; ask = bid + spread_px (Raw spread + 2 pts safety)
- long fills at ask open of bar pos+1, exits on bid; short fills at bid open, exits on ask
- R_px = |fill - sl| + commission; full stop = -1R
- stop and target inside the same bar -> stop (loss)
- gap through stop at a bar open (after the fill bar) fills at that open
- time exits at the bar close: session flat 23:45, Friday 23:30, next bar > 30 min away,
  held >= max_bars
- no fill if the entry bar is news-blocked, in 23:00-01:00, or spread > max
Geometry is given in ATR units relative to the FILL (sl = fill - side*sl_atr*atr_ref,
tp = fill + side*tp_atr*atr_ref), which is the geometry of the power proxy and of
matched random candidates with entry_kind == "market".
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FLAT_MIN = 23 * 60 + 45
FRI_FLAT_MIN = 23 * 60 + 30
GAP_MIN = 30


def label_market(arr, pos: np.ndarray, side: np.ndarray, atr_ref: np.ndarray, sl_atr: np.ndarray,
                 tp_atr: np.ndarray, max_bars: np.ndarray | int, comm: float = 0.07,
                 max_spread: float = 0.60, chunk: int = 20000) -> pd.DataFrame:
    """arr: engine.data.Arrays. pos: decision bar (fill at pos+1).
    Returns one row per input with columns: filled, fill, sl, tp, r, win, mfe_r, mae_r,
    bars, exit_reason. Unfilled rows have NaN r."""
    n = len(arr.open)
    pos = np.asarray(pos, int)
    m = len(pos)
    side = np.broadcast_to(np.asarray(side, float), (m,)).copy()
    atr_ref = np.broadcast_to(np.asarray(atr_ref, float), (m,)).copy()
    sl_atr = np.broadcast_to(np.asarray(sl_atr, float), (m,)).copy()
    tp_atr = np.broadcast_to(np.asarray(tp_atr, float), (m,)).copy()
    mb = np.broadcast_to(np.asarray(max_bars, int), (m,)).copy()
    H = int(mb.max())

    tmin = arr.time.astype("datetime64[m]").astype(np.int64)
    gap_next = np.ones(n, bool)
    gap_next[:-1] = (tmin[1:] - tmin[:-1]) > GAP_MIN
    forb = (arr.mod >= 23 * 60) | (arr.mod < 60)
    time_exit_bar = (arr.mod >= FLAT_MIN) | ((arr.dow == 4) & (arr.mod >= FRI_FLAT_MIN)) | gap_next

    out = {k: np.full(m, np.nan) for k in ("fill", "sl", "tp", "r", "mfe_r", "mae_r", "bars")}
    filled = np.zeros(m, bool)
    reason = np.full(m, "", dtype=object)

    j0 = pos + 1
    ok = (j0 < n) & np.isfinite(atr_ref) & (atr_ref > 0)
    jj = np.clip(j0, 0, n - 1)
    ok &= ~arr.blocked[jj] & ~forb[jj] & (arr.spread[jj] <= max_spread)
    ok &= ~gap_next[np.clip(pos, 0, n - 1)]          # decision bar must be followed by its next minute
    idx_ok = np.flatnonzero(ok)

    for s in range(0, len(idx_ok), chunk):
        ii = idx_ok[s:s + chunk]
        j = j0[ii]
        sd = side[ii]
        sp_j = arr.spread[j]
        fill = np.where(sd > 0, arr.open[j] + sp_j, arr.open[j])
        dist = sl_atr[ii] * atr_ref[ii]
        sl = fill - sd * dist
        tp = fill + sd * tp_atr[ii] * atr_ref[ii]
        r_px = dist + comm

        K = np.arange(H)
        kk = np.minimum(j[:, None] + K[None, :], n - 1)
        inside = (K[None, :] < mb[ii][:, None]) & (j[:, None] + K[None, :] < n)
        sp = arr.spread[kk]
        o, h, lo, c = arr.open[kk], arr.high[kk], arr.low[kk], arr.close[kk]
        long = (sd > 0)[:, None]
        ex_o = np.where(long, o, o + sp)
        ex_h = np.where(long, h, h + sp)
        ex_l = np.where(long, lo, lo + sp)
        ex_c = np.where(long, c, c + sp)
        fav = np.where(long, ex_h, ex_l)
        adv = np.where(long, ex_l, ex_h)
        s2 = sd[:, None]
        sl_hit = (s2 * (adv - sl[:, None]) <= 0) & inside
        tp_hit = (s2 * (fav - tp[:, None]) >= 0) & inside
        tp_hit &= ~sl_hit                                   # both in one bar -> stop
        held = K[None, :] + 1
        t_hit = (time_exit_bar[kk] | (held >= mb[ii][:, None])) & inside
        big = H + 1

        def first(mask):
            f = np.where(mask.any(1), mask.argmax(1), big)
            return f

        f_sl, f_tp, f_t = first(sl_hit), first(tp_hit), first(t_hit)
        f_px = np.minimum(f_sl, f_tp)
        use_px = f_px <= f_t
        k_exit = np.where(use_px, f_px, f_t)
        k_exit = np.minimum(k_exit, H - 1)
        rows = np.arange(len(ii))
        eo = ex_o[rows, k_exit]
        gap_sl = (k_exit > 0) & (s2[:, 0] * (eo - sl) <= 0)
        px_sl = np.where(gap_sl, eo, sl)
        px_tp = np.where(k_exit > 0, np.where(sd > 0, np.maximum(tp, eo), np.minimum(tp, eo)), tp)
        exit_px = np.where(use_px & (f_sl <= f_tp), px_sl, np.where(use_px, px_tp, ex_c[rows, k_exit]))
        rr = (sd * (exit_px - fill) - comm) / r_px
        rs = np.where(use_px & (f_sl <= f_tp), np.where(gap_sl, "stop_gap", "sl"), np.where(use_px, "tp", "time"))

        # MFE / MAE (net R, exit side) as in sim.py: bars before a price exit, bars up to
        # and including a time-exit bar, then the realized exit itself
        last_seen = np.where(use_px, k_exit - 1, k_exit)
        upto = K[None, :] <= last_seen[:, None]
        fav_r = (s2 * (fav - fill[:, None]) - comm) / r_px[:, None]
        adv_r = (s2 * (adv - fill[:, None]) - comm) / r_px[:, None]
        mfe = np.maximum(np.where(upto, fav_r, -np.inf).max(1), rr)
        mae = np.minimum(np.where(upto, adv_r, np.inf).min(1), rr)

        out["fill"][ii], out["sl"][ii], out["tp"][ii] = fill, sl, tp
        out["r"][ii], out["mfe_r"][ii], out["mae_r"][ii] = rr, mfe, mae
        out["bars"][ii] = k_exit + 1
        reason[ii] = rs
        filled[ii] = True

    df = pd.DataFrame(out)
    df["filled"] = filled
    df["win"] = np.where(filled, (df["r"] > 0).astype(float), np.nan)
    df["exit_reason"] = reason
    return df
