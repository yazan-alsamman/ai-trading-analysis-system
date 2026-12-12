"""Round 7: SMC / ICT ideas and composite (multi-confirmation) technical strategies, as exact mechanical rules.
Each returns DataFrame(m, side[, stop_px]); m = the minute whose close triggers the entry (fill at next open).
Only completed bars / past minutes are used. H4 trend = cand_families2.trend_sign.
"""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from .cand_families import dedup
from .cand_families2 import tf_bars, trend_sign


@numba.njit(cache=True)
def _first_touch(hi, lo, start, level, side, win):
    """First minute after start[k] (within win minutes of bars) where price trades back to level[k]."""
    n = len(hi)
    out = np.full(len(start), -1, np.int64)
    for k in range(len(start)):
        for j in range(start[k] + 1, min(start[k] + 1 + win, n)):
            if (side[k] > 0 and lo[j] <= level[k]) or (side[k] < 0 and hi[j] >= level[k]):
                out[k] = j
                break
    return out


def _retest(b, start, level, side, stop, win, trend):
    hi, lo = b["high"].to_numpy(), b["low"].to_numpy()
    j = _first_touch(hi, lo, start.astype(np.int64), level.astype(np.float64), side.astype(np.int64), win)
    ok = j >= 0
    c = pd.DataFrame({"m": j[ok], "side": side[ok], "stop_px": stop[ok]})
    if trend:
        tr = trend_sign(b)[c["m"].to_numpy()]
        c = c[tr == c["side"].to_numpy()]
    c = c[np.isfinite(c["stop_px"])]
    return dedup(c, b, 30)


def fvg_retest(b: pd.DataFrame, min_atr: float = 0.3, win: int = 240, trend: bool = False) -> pd.DataFrame:
    """ICT fair value gap on M5: low[k] > high[k-2] (bullish gap) of size >= min_atr ATR_H1. Buy the first return
    to the top of the gap (low[k]) within `win` minutes; stop 0.2 ATR below the gap bottom. Mirror for bearish."""
    q = tf_bars(b, "5min")
    a = b["atr"].to_numpy()[q["m"].to_numpy()]
    h, l = q["h"].to_numpy(), q["l"].to_numpy()
    h2, l2 = np.r_[np.nan, np.nan, h[:-2]], np.r_[np.nan, np.nan, l[:-2]]
    bull = (l - h2) >= min_atr * a
    bear = (l2 - h) >= min_atr * a
    m = q["m"].to_numpy()
    start = np.r_[m[bull], m[bear]]
    level = np.r_[l[bull], h[bear]]
    side = np.r_[np.ones(bull.sum(), int), -np.ones(bear.sum(), int)]
    stop = np.r_[h2[bull] - 0.2 * a[bull], l2[bear] + 0.2 * a[bear]]
    return _retest(b, start, level, side, stop, win, trend)


def order_block(b: pd.DataFrame, disp_atr: float = 1.0, win: int = 480, trend: bool = False) -> pd.DataFrame:
    """SMC order block on M15: a down bar followed by an up bar with body >= disp_atr ATR that closes above the
    high of the previous 8 bars (displacement + break). Buy the first return to the down bar's high; stop 0.2 ATR
    below its low. Mirror for bearish."""
    q = tf_bars(b, "15min")
    m = q["m"].to_numpy()
    a = b["atr"].to_numpy()[m]
    o, h, l, c = (q[x].to_numpy() for x in ("o", "h", "l", "c"))
    po, ph, pl, pc = (np.r_[np.nan, x[:-1]] for x in (o, h, l, c))
    hh = pd.Series(h).rolling(8).max().shift(1).to_numpy()
    ll = pd.Series(l).rolling(8).min().shift(1).to_numpy()
    bull = (pc < po) & ((c - o) >= disp_atr * a) & (c > hh)
    bear = (pc > po) & ((o - c) >= disp_atr * a) & (c < ll)
    start = np.r_[m[bull], m[bear]]
    level = np.r_[ph[bull], pl[bear]]
    side = np.r_[np.ones(bull.sum(), int), -np.ones(bear.sum(), int)]
    stop = np.r_[pl[bull] - 0.2 * a[bull], ph[bear] + 0.2 * a[bear]]
    return _retest(b, start, level, side, stop, win, trend)


def bos_retest(b: pd.DataFrame, win: int = 240) -> pd.DataFrame:
    """SMC break of structure on M15 with the H4 trend: close above the last confirmed swing high (2 bars each
    side), then buy the first retest of that level within `win` minutes. Stop 0.2 ATR below the breakout bar's low."""
    q = tf_bars(b, "15min")
    m = q["m"].to_numpy()
    a = b["atr"].to_numpy()[m]
    h, l, c = q["h"].to_numpy(), q["l"].to_numpy(), q["c"].to_numpy()
    n = len(q)
    sh = np.full(n, np.nan)
    sl = np.full(n, np.nan)
    last_h = last_l = np.nan
    for k in range(4, n):   # swing at k-2 is confirmed at the close of bar k
        if h[k - 2] > max(h[k - 4], h[k - 3], h[k - 1], h[k]):
            last_h = h[k - 2]
        if l[k - 2] < min(l[k - 4], l[k - 3], l[k - 1], l[k]):
            last_l = l[k - 2]
        sh[k], sl[k] = last_h, last_l
    psh, psl = np.r_[np.nan, sh[:-1]], np.r_[np.nan, sl[:-1]]
    pc = np.r_[np.nan, c[:-1]]
    up = (c > psh) & (pc <= psh)
    dn = (c < psl) & (pc >= psl)
    start = np.r_[m[up], m[dn]]
    level = np.r_[psh[up], psl[dn]]
    side = np.r_[np.ones(up.sum(), int), -np.ones(dn.sum(), int)]
    stop = np.r_[l[up] - 0.2 * a[up], h[dn] + 0.2 * a[dn]]
    return _retest(b, start, level, side, stop, win, True)


def sweep_mss(b: pd.DataFrame, within: int = 6) -> pd.DataFrame:
    """ICT liquidity sweep + market structure shift on M5: a bar trades below the last confirmed swing low
    (fractal, 2 bars each side); within `within` bars a close above the last swing high -> buy. Stop 0.2 ATR below
    the sweep's low. Mirror for sells."""
    q = tf_bars(b, "5min")
    m = q["m"].to_numpy()
    a = b["atr"].to_numpy()[m]
    h, l, c = q["h"].to_numpy(), q["l"].to_numpy(), q["c"].to_numpy()
    n = len(q)
    last_h = last_l = np.nan
    sweep_lo_k = sweep_hi_k = -10**9
    sweep_lo_px = sweep_hi_px = np.nan
    out = []
    for k in range(4, n):
        if h[k - 2] > max(h[k - 4], h[k - 3], h[k - 1], h[k]):
            last_h = h[k - 2]
        if l[k - 2] < min(l[k - 4], l[k - 3], l[k - 1], l[k]):
            last_l = l[k - 2]
        if l[k] < last_l:
            sweep_lo_k, sweep_lo_px = k, l[k]
        if h[k] > last_h:
            sweep_hi_k, sweep_hi_px = k, h[k]
        if 0 < k - sweep_lo_k <= within and c[k] > last_h:
            out.append((m[k], 1, min(sweep_lo_px, l[k]) - 0.2 * a[k]))
            sweep_lo_k = -10**9
        if 0 < k - sweep_hi_k <= within and c[k] < last_l:
            out.append((m[k], -1, max(sweep_hi_px, h[k]) + 0.2 * a[k]))
            sweep_hi_k = -10**9
    return dedup(pd.DataFrame(out, columns=["m", "side", "stop_px"]), b, 30)


def killzone_sweep(b: pd.DataFrame) -> pd.DataFrame:
    """ICT killzones: London (02:00-05:00 NY) sweeps the Asia range (19:00-02:00) and closes back inside within
    30 min -> trade back into the range; New York (07:00-10:00) does the same with the London range (02:00-05:00).
    Stop 0.2 ATR beyond the sweep extreme. One per side per killzone per day."""
    mod, td = b["ny_mod"].to_numpy(), b["tday"].to_numpy()
    h, l, c, a = (b[x].to_numpy() for x in ("high", "low", "close", "atr"))
    out = []
    zones = [((1140, 1440), (0, 120), (120, 300)), ((120, 300), None, (420, 600))]
    for r1, r2, kz in zones:
        in_rng = (mod >= r1[0]) & (mod < r1[1])
        if r2 is not None:
            in_rng |= (mod >= r2[0]) & (mod < r2[1])
        rh = pd.Series(np.where(in_rng, h, np.nan)).groupby(td).transform("max").to_numpy()
        rl = pd.Series(np.where(in_rng, l, np.nan)).groupby(td).transform("min").to_numpy()
        idx = np.flatnonzero((mod >= kz[0]) & (mod < kz[1]))
        state = {}
        for i in idx:
            d = td[i]
            st = state.setdefault(d, {"lo": None, "hi": None, "lo_px": np.inf, "hi_px": -np.inf, "done": set()})
            if l[i] < rl[i]:
                st["lo"] = st["lo"] or i
                st["lo_px"] = min(st["lo_px"], l[i])
            if h[i] > rh[i]:
                st["hi"] = st["hi"] or i
                st["hi_px"] = max(st["hi_px"], h[i])
            if st["lo"] is not None and 1 not in st["done"] and i - st["lo"] <= 30 and c[i] > rl[i] and i > st["lo"]:
                out.append((i, 1, st["lo_px"] - 0.2 * a[i]))
                st["done"].add(1)
            if st["hi"] is not None and -1 not in st["done"] and i - st["hi"] <= 30 and c[i] < rh[i] and i > st["hi"]:
                out.append((i, -1, st["hi_px"] + 0.2 * a[i]))
                st["done"].add(-1)
    return pd.DataFrame(out, columns=["m", "side", "stop_px"]).sort_values("m").reset_index(drop=True)


def _ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def composite_macd(b: pd.DataFrame) -> pd.DataFrame:
    """Multi-confirmation (M15): EMA20 > EMA50, MACD histogram crosses above 0, RSI14 between 45 and 65,
    close above the day's VWAP, H4 trend up -> buy. Mirror for sells."""
    from .range_build import day_vwap
    q = tf_bars(b, "15min")
    m = q["m"].to_numpy()
    c = q["c"].to_numpy()
    e20, e50 = _ema(c, 20), _ema(c, 50)
    macd = _ema(c, 12) - _ema(c, 26)
    hist = macd - _ema(macd, 9)
    ph = np.r_[np.nan, hist[:-1]]
    d = np.diff(c, prepend=np.nan)
    up = pd.Series(np.clip(d, 0, None)).ewm(alpha=1 / 14, adjust=False).mean()
    dn = pd.Series(np.clip(-d, 0, None)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()
    vw = day_vwap(b)[m]
    tr = trend_sign(b)[m]
    buy = (e20 > e50) & (ph <= 0) & (hist > 0) & (rsi > 45) & (rsi < 65) & (c > vw) & (tr > 0)
    sell = (e20 < e50) & (ph >= 0) & (hist < 0) & (rsi < 55) & (rsi > 35) & (c < vw) & (tr < 0)
    return pd.concat([pd.DataFrame({"m": m[buy], "side": 1}), pd.DataFrame({"m": m[sell], "side": -1})]
                     ).sort_values("m").reset_index(drop=True)


def supertrend_adx(b: pd.DataFrame, n: int = 10, mult: float = 3.0, adx_min: float = 20.0) -> pd.DataFrame:
    """Supertrend(10, 3) flip on M15, confirmed by ADX14 >= adx_min and the H4 trend -> follow the flip."""
    q = tf_bars(b, "15min")
    m = q["m"].to_numpy()
    h, l, c = q["h"].to_numpy(), q["l"].to_numpy(), q["c"].to_numpy()
    pc = np.r_[c[0], c[:-1]]
    tr_ = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    atr = pd.Series(tr_).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    mid = (h + l) / 2
    ub, lb = mid + mult * atr, mid - mult * atr
    fu, fl = ub.copy(), lb.copy()
    dirn = np.ones(len(c), int)
    for k in range(1, len(c)):
        fu[k] = ub[k] if (ub[k] < fu[k - 1] or c[k - 1] > fu[k - 1]) else fu[k - 1]
        fl[k] = lb[k] if (lb[k] > fl[k - 1] or c[k - 1] < fl[k - 1]) else fl[k - 1]
        dirn[k] = 1 if c[k] > fu[k - 1] else (-1 if c[k] < fl[k - 1] else dirn[k - 1])
    upm, dnm = h - np.r_[h[0], h[:-1]], np.r_[l[0], l[:-1]] - l
    pdm = np.where((upm > dnm) & (upm > 0), upm, 0.0)
    ndm = np.where((dnm > upm) & (dnm > 0), dnm, 0.0)
    a14 = pd.Series(tr_).ewm(alpha=1 / 14, adjust=False).mean()
    pdi = 100 * pd.Series(pdm).ewm(alpha=1 / 14, adjust=False).mean() / a14
    ndi = 100 * pd.Series(ndm).ewm(alpha=1 / 14, adjust=False).mean() / a14
    adx = (100 * (pdi - ndi).abs() / (pdi + ndi)).ewm(alpha=1 / 14, adjust=False).mean().to_numpy()
    flip = dirn != np.r_[dirn[0], dirn[:-1]]
    trd = trend_sign(b)[m]
    sel = flip & (adx >= adx_min) & (trd == dirn)
    return pd.DataFrame({"m": m[sel], "side": dirn[sel]})
