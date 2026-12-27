"""M1 trade simulator with realistic fills and in-trade management.

Conventions
- Bars are Bid OHLC; ask = bid + effective spread of that bar. Longs exit on bid, shorts on ask.
- An order's `ts` is the bar on whose CLOSE the signal was formed; the order is live from the next bar.
- Intrabar order is unknown on M1, so the conservative choice is used:
  * SL and TP both touched in one bar -> SL.
  * On the bar a limit/stop entry fills, only the SL can trigger (no TP, no partial).
- Management decisions (breakeven, trailing, invalidation, time stop) are taken at bar close and
  act from the next bar, so nothing uses information from the future.
- Trades are simulated independently; one-position-at-a-time is applied afterwards.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

from .costs import CostModel

REASONS = {0: "unfilled", -1: "invalid", 1: "sl", 2: "tp", 3: "managed_stop", 4: "time",
           5: "invalidation", 6: "forced", 7: "end_of_data"}
ENTRY_TYPES = {"market": 0, "limit": 1, "stop": 2}

ORDER_DEFAULTS = {
    "entry_type": "market", "entry_price": np.nan, "expiry_bars": 1,
    "sl": np.nan, "sl_dist": np.nan, "tp": np.nan, "tp_r": np.nan,
    "be_trigger_r": np.nan, "be_offset_r": 0.0,      # move SL to entry+offset once MFE >= trigger
    "trail_atr": np.nan, "trail_start_r": 0.0,       # ATR trailing stop once MFE >= start
    "partial_r": np.nan, "partial_frac": 0.5,        # take part of the position at partial_r
    "time_stop_bars": 0, "invalidation": np.nan,     # close-basis invalidation price
    "force_exit_ts": pd.NaT,                         # market exit at this bar's open (news, session end, opposite signal)
}


@njit(cache=True)
def _simulate(o, h, l, c, spr, atr, start, side, etype, eprice, expiry, sl_in, sl_dist, tp_in, tp_r,
              be_trig, be_off, tr_mult, tr_start, part_r, part_frac, tstop, inval, force_idx,
              slip_mkt, slip_stop, comm_rt):
    n = o.shape[0]
    m = start.shape[0]
    status = np.zeros(m, np.int64)
    entry_idx = np.full(m, -1, np.int64)
    exit_idx = np.full(m, -1, np.int64)
    entry_px = np.full(m, np.nan)
    exit_px = np.full(m, np.nan)
    sl0 = np.full(m, np.nan)
    tp0 = np.full(m, np.nan)
    risk_out = np.full(m, np.nan)
    pnl = np.full(m, np.nan)
    mfe_out = np.full(m, np.nan)
    mae_out = np.full(m, np.nan)

    for k in range(m):
        s = side[k]
        i0 = start[k]
        if i0 >= n:
            continue
        # ---------------- entry
        filled = False
        fill = np.nan
        ei = -1
        last = min(i0 + max(expiry[k], 1) - 1, n - 1)
        for i in range(i0, last + 1):
            if force_idx[k] >= 0 and i >= force_idx[k]:
                break
            a_open = o[i] + spr[i]
            if etype[k] == 0:
                fill = a_open + slip_mkt if s > 0 else o[i] - slip_mkt
                filled = True
            elif etype[k] == 1:  # limit
                p = eprice[k]
                if s > 0 and l[i] + spr[i] <= p:
                    fill = min(p, a_open)
                    filled = True
                elif s < 0 and h[i] >= p:
                    fill = max(p, o[i])
                    filled = True
            else:  # stop
                p = eprice[k]
                if s > 0 and h[i] + spr[i] >= p:
                    fill = max(p, a_open) + slip_stop
                    filled = True
                elif s < 0 and l[i] <= p:
                    fill = min(p, o[i]) - slip_stop
                    filled = True
            if filled:
                ei = i
                break
        if not filled:
            continue

        sl = sl_in[k] if not np.isnan(sl_in[k]) else fill - s * sl_dist[k]
        risk = s * (fill - sl)
        if not (risk > 0):
            status[k] = -1
            continue
        tp = tp_in[k] if not np.isnan(tp_in[k]) else fill + s * tp_r[k] * risk
        has_tp = not np.isnan(tp)
        has_part = (not np.isnan(part_r[k])) and part_r[k] > 0
        part_px = fill + s * part_r[k] * risk if has_part else np.nan

        status[k] = 1
        entry_idx[k] = ei
        entry_px[k] = fill
        sl0[k] = sl
        tp0[k] = tp
        risk_out[k] = risk

        remaining = 1.0
        realized = 0.0
        sl_moved = False
        be_done = False
        part_done = False
        mfe = 0.0
        mae = 0.0
        pending = 0
        reason = 7
        xpx = np.nan
        xi = n - 1
        done = False
        i = ei
        while i < n:
            first = i == ei
            pending_fill = first and etype[k] != 0
            if not first:
                if pending > 0 or (force_idx[k] >= 0 and i >= force_idx[k]):
                    reason = pending if pending > 0 else 6
                    xpx = o[i] - slip_mkt if s > 0 else o[i] + spr[i] + slip_mkt
                    xi = i
                    done = True
                    break
            if s > 0:
                adverse = l[i]
                fav = h[i]
                open_px = o[i]
            else:
                adverse = h[i] + spr[i]
                fav = l[i] + spr[i]
                open_px = o[i] + spr[i]
            if not pending_fill:
                mfe = max(mfe, s * (fav - fill))
            mae = min(mae, s * (adverse - fill))
            if not first:
                if s * (open_px - sl) <= 0:  # gapped through the stop
                    reason = 3 if sl_moved else 1
                    xpx = open_px - s * slip_stop
                    xi = i
                    done = True
                    break
                if has_tp and s * (open_px - tp) >= 0:
                    reason = 2
                    xpx = tp
                    xi = i
                    done = True
                    break
            if s * (adverse - sl) <= 0:
                reason = 3 if sl_moved else 1
                xpx = sl - s * slip_stop
                xi = i
                done = True
                break
            if has_part and not part_done and not pending_fill and s * (fav - part_px) >= 0:
                realized += part_frac[k] * s * (part_px - fill)
                remaining -= part_frac[k]
                part_done = True
            if has_tp and not pending_fill and s * (fav - tp) >= 0:
                reason = 2
                xpx = tp
                xi = i
                done = True
                break
            # ---- end-of-bar management, effective from the next bar
            if be_trig[k] > 0 and not be_done and mfe >= be_trig[k] * risk:
                new = fill + s * be_off[k] * risk
                if s * (new - sl) > 0:
                    sl = new
                    sl_moved = True
                be_done = True
            if tr_mult[k] > 0 and mfe >= tr_start[k] * risk and not np.isnan(atr[i]):
                cl = c[i] if s > 0 else c[i] + spr[i]
                new = cl - s * tr_mult[k] * atr[i]
                if s * (new - sl) > 0:
                    sl = new
                    sl_moved = True
            if not np.isnan(inval[k]) and s * (c[i] - inval[k]) < 0:
                pending = 5
            if pending == 0 and tstop[k] > 0 and (i - ei + 1) >= tstop[k]:
                pending = 4
            i += 1
        if not done:
            xi = n - 1
            xpx = c[xi] if s > 0 else c[xi] + spr[xi]
            reason = 7
        realized += remaining * s * (xpx - fill)
        exit_idx[k] = xi
        exit_px[k] = xpx
        status[k] = reason
        pnl[k] = realized - comm_rt
        mfe_out[k] = mfe / risk
        mae_out[k] = mae / risk
    return status, entry_idx, entry_px, sl0, tp0, risk_out, exit_idx, exit_px, pnl, mfe_out, mae_out


def _col(orders: pd.DataFrame, name: str) -> pd.Series:
    return orders[name] if name in orders else pd.Series(ORDER_DEFAULTS[name], index=orders.index)


def simulate(bars: pd.DataFrame, orders: pd.DataFrame, cost: CostModel,
             atr: pd.Series | None = None) -> pd.DataFrame:
    """Simulate orders on UTC M1 bars. `orders` needs columns ts, side (+1/-1), one of sl/sl_dist,
    and optional columns listed in ORDER_DEFAULTS. Returns one row per order."""
    idx = bars.index
    spr = cost.effective_spread(bars["spread"])
    atr_arr = np.full(len(bars), np.nan) if atr is None else atr.reindex(idx).to_numpy("float64")
    start = idx.searchsorted(pd.DatetimeIndex(orders["ts"]), side="right").astype(np.int64)
    force = np.full(len(orders), -1, np.int64)
    if "force_exit_ts" in orders:
        fts = pd.DatetimeIndex(orders["force_exit_ts"])
        ok = ~fts.isna()
        force[ok] = idx.searchsorted(fts[ok], side="left")
    et = _col(orders, "entry_type").map(ENTRY_TYPES)
    if et.isna().any():
        raise ValueError(f"entry_type must be one of {list(ENTRY_TYPES)}")
    f = lambda name: _col(orders, name).to_numpy("float64")  # noqa: E731
    i64 = lambda name: _col(orders, name).to_numpy("int64")  # noqa: E731

    res = _simulate(
        bars["open"].to_numpy("float64"), bars["high"].to_numpy("float64"),
        bars["low"].to_numpy("float64"), bars["close"].to_numpy("float64"), spr, atr_arr,
        start, orders["side"].to_numpy("int64"), et.to_numpy("int64"), f("entry_price"),
        i64("expiry_bars"), f("sl"), f("sl_dist"), f("tp"), f("tp_r"),
        f("be_trigger_r"), f("be_offset_r"), f("trail_atr"), f("trail_start_r"),
        f("partial_r"), f("partial_frac"), i64("time_stop_bars"), f("invalidation"), force,
        cost.slip_market, cost.slip_stop, 2 * cost.commission_per_unit_side,
    )
    status, ei, epx, sl0, tp0, risk, xi, xpx, pnl, mfe, mae = res
    out = orders.copy()
    out["reason"] = pd.Series(status).map(REASONS).to_numpy()
    out["filled"] = status > 0
    safe = lambda a: idx[np.clip(a, 0, len(idx) - 1)].where(a >= 0)  # noqa: E731
    out["entry_time"] = safe(ei)
    out["exit_time"] = safe(xi)
    out["entry_idx"], out["exit_idx"] = ei, xi
    out["entry_px"], out["exit_px"], out["sl0"], out["tp0"], out["risk"] = epx, xpx, sl0, tp0, risk
    out["pnl"] = pnl                                   # per unit (per oz), net of all costs
    out["r"] = pnl / risk                              # net R
    out["r_gross"] = (pnl + 2 * cost.commission_per_unit_side) / risk  # before commission
    out["mfe_r"], out["mae_r"] = mfe, mae
    out["bars_held"] = np.where(status > 0, xi - ei + 1, 0)
    return out


def apply_swap(trades: pd.DataFrame, long_pct_year: float, short_pct_year: float) -> pd.DataFrame:
    """Charge overnight financing as annual % of the entry price (MT5 swap_mode 'interest, current price').
    One charge per CALENDAR night crossed at the 17:00 New York rollover: Friday → Monday = 3 nights,
    which equals a triple-Friday charge in 5-day markets and nightly charges in 7-day markets.
    Adds `swap_r` and lowers `r` / `pnl` by it."""
    t = trades.copy()
    ny_in = t.entry_time.dt.tz_convert("America/New_York")
    ny_out = t.exit_time.dt.tz_convert("America/New_York")
    # trading-day ordinal: the day rolls at 17:00 NY
    d_in = ((ny_in + pd.Timedelta(hours=7)).dt.tz_localize(None).dt.normalize() - pd.Timestamp("2000-01-01")).dt.days
    d_out = ((ny_out + pd.Timedelta(hours=7)).dt.tz_localize(None).dt.normalize() - pd.Timestamp("2000-01-01")).dt.days
    nights = np.clip((d_out - d_in).fillna(0).to_numpy(dtype="float64"), 0, None)
    rate = np.where(t.side > 0, long_pct_year, short_pct_year) / 100 / 365
    swap = -rate * t.entry_px.to_numpy() * nights  # a negative swap rate is a cost (> 0)
    t["nights"] = nights
    t["swap_r"] = np.where(t.filled, swap / t.risk, 0.0)
    t["r"] = t.r - t.swap_r
    t["pnl"] = t.pnl - np.where(t.filled, swap, 0.0)
    return t


def one_at_a_time(trades: pd.DataFrame) -> pd.DataFrame:
    """Keep filled trades whose entry comes after the previous kept trade's exit."""
    t = trades[trades.filled].sort_values("entry_idx")
    keep, last_exit = [], -1
    for row_id, e, x in zip(t.index, t.entry_idx.to_numpy(), t.exit_idx.to_numpy()):
        if e > last_exit:
            keep.append(row_id)
            last_exit = x
    return t.loc[keep]
