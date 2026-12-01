"""ICT / SMC concepts as precise, causal (real-time) definitions on a chosen timeframe.

Everything is evaluated at the CLOSE of a timeframe (TF) bar, using only bars that have closed.
Key causal rule: a swing point at bar s with strength n is only KNOWN at the close of bar s+n.

Concepts (each returns events: tf bar position `t`, direction `side` = expected move, `level`, extra fields)
- swings          fractal highs/lows (n bars each side), with the time they become known
- structure       BOS = close beyond the last unbroken swing in the direction of the current structure
                  CHoCH = the same, against the current structure (first break that flips it)
                  break by CLOSE (body) or by WICK (high/low through, acted on at that bar's close)
- sweep           price trades through an unbroken swing (liquidity) but closes back inside:
                  same bar ('wick') or within m bars ('reclaim m'); optional min/max penetration in ATR
- fvg             three-bar gap left by a displacement candle
- order block     last opposite-colour candle before a displacement break (BOS/CHoCH)
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def resample(bars: pd.DataFrame, rule: str) -> pd.DataFrame:
    tf = bars.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = tf.close.shift()
    tr = np.maximum(tf.high - tf.low, np.maximum((tf.high - pc).abs(), (tf.low - pc).abs()))
    tf["atr"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    tf["close_time"] = tf.index + pd.Timedelta(rule)
    return tf


HINDSIGHT = 0  # research switch ONLY: bars of look-ahead when confirming swings (0 = honest). Measures hindsight bias.


def swings(tf: pd.DataFrame, n: int) -> pd.DataFrame:
    """Fractal swings: high[s] strictly above the n highs on each side. Known at bar s+n (its close)."""
    h, l = tf.high.to_numpy(), tf.low.to_numpy()
    N = len(tf)
    is_sh = np.ones(N, bool)
    is_sl = np.ones(N, bool)
    for k in range(1, n + 1):
        is_sh[k:] &= h[k:] > h[:-k]
        is_sh[:-k] &= h[:-k] > h[k:]
        is_sl[k:] &= l[k:] < l[:-k]
        is_sl[:-k] &= l[:-k] < l[k:]
    is_sh[:n] = is_sh[N - n:] = False
    is_sl[:n] = is_sl[N - n:] = False
    rows = [pd.DataFrame({"s": np.flatnonzero(is_sh), "kind": "H"}), pd.DataFrame({"s": np.flatnonzero(is_sl), "kind": "L"})]
    sw = pd.concat(rows).sort_values("s").reset_index(drop=True)
    sw["price"] = np.where(sw.kind == "H", h[sw.s], l[sw.s])
    sw["known_at"] = sw.s + max(n - int(HINDSIGHT), 0)
    return sw


def _known_series(tf_len: int, sw: pd.DataFrame, kind: str) -> tuple[np.ndarray, np.ndarray]:
    """For each TF bar t: the most recent swing of `kind` known at t (price, swing bar), else NaN / -1."""
    x = sw[sw.kind == kind].sort_values("known_at")
    price = np.full(tf_len, np.nan)
    sbar = np.full(tf_len, -1)
    k = x.known_at.to_numpy()
    j = np.searchsorted(k, np.arange(tf_len), side="right") - 1
    ok = j >= 0
    price[ok] = x.price.to_numpy()[j[ok]]
    sbar[ok] = x.s.to_numpy()[j[ok]]
    return price, sbar


def structure_events(tf: pd.DataFrame, n: int, mode: str = "close", disp_atr: float = 0.0) -> pd.DataFrame:
    """BOS / CHoCH. Each known swing can be broken once. mode: 'close' (body close beyond) or 'wick'.
    disp_atr: the break candle's body must be ≥ disp_atr × ATR (displacement)."""
    sw = swings(tf, n)
    sh, sh_bar = _known_series(len(tf), sw, "H")
    sl, sl_bar = _known_series(len(tf), sw, "L")
    o, h, l, c, atr = (tf[k].to_numpy() for k in ("open", "high", "low", "close", "atr"))
    trend = 0
    used_h = used_l = -1
    out = []
    for t in range(len(tf)):
        body = abs(c[t] - o[t])
        disp_ok = disp_atr <= 0 or (np.isfinite(atr[t]) and body >= disp_atr * atr[t])
        up_px = c[t] if mode == "close" else h[t]
        dn_px = c[t] if mode == "close" else l[t]
        if sh_bar[t] >= 0 and sh_bar[t] != used_h and up_px > sh[t]:
            used_h = sh_bar[t]
            kind = "BOS" if trend >= 0 else "CHoCH"
            if trend == 0:
                kind = "BOS"
            if disp_ok:
                out.append((t, 1, sh[t], kind, sh_bar[t]))
            trend = 1
        elif sl_bar[t] >= 0 and sl_bar[t] != used_l and dn_px < sl[t]:
            used_l = sl_bar[t]
            kind = "BOS" if trend <= 0 else "CHoCH"
            if disp_ok:
                out.append((t, -1, sl[t], kind, sl_bar[t]))
            trend = -1
    return pd.DataFrame(out, columns=["t", "side", "level", "kind", "swing_bar"])


def sweep_events(tf: pd.DataFrame, n: int, reclaim: int = 0, min_pen: float = 0.0, max_pen: float = 9.0,
                 equal_tol: float | None = None) -> pd.DataFrame:
    """Liquidity sweep of the last known, untaken swing. Bearish sweep: high goes above a swing high, then a
    close back below it on the same bar (reclaim=0) or within `reclaim` further bars → expected move DOWN.
    Penetration (beyond the level) must be within [min_pen, max_pen] × ATR.
    equal_tol: if set, only 'equal highs/lows' count: the last two known swings of that kind within tol×ATR
    (a resting-liquidity pool); the level is the more extreme of the two."""
    sw = swings(tf, n)
    o, h, l, c, atr = (tf[k].to_numpy() for k in ("open", "high", "low", "close", "atr"))
    out = []
    for kind, sgn in (("H", 1), ("L", -1)):
        x = sw[sw.kind == kind].sort_values("known_at").reset_index(drop=True)
        price, sbar = _known_series(len(tf), sw, kind)
        prev_price = np.full(len(tf), np.nan)
        if equal_tol is not None:
            k = x.known_at.to_numpy()
            j = np.searchsorted(k, np.arange(len(tf)), side="right") - 2
            ok = j >= 0
            prev_price[ok] = x.price.to_numpy()[j[ok]]
        taken = -1
        pending = None  # (start_t, level, swing_bar, extreme)
        for t in range(len(tf)):
            if not np.isfinite(atr[t]) or sbar[t] < 0:
                continue
            lvl = price[t]
            if equal_tol is not None:
                if not (np.isfinite(prev_price[t]) and abs(lvl - prev_price[t]) <= equal_tol * atr[t]):
                    pending = None
                    continue
                lvl = max(lvl, prev_price[t]) if sgn > 0 else min(lvl, prev_price[t])
            if pending is not None:
                st, plvl, pbar, ext = pending
                ext = max(ext, h[t]) if sgn > 0 else min(ext, l[t])
                if sgn * (c[t] - plvl) < 0:          # closed back inside → sweep confirmed
                    pen = sgn * (ext - plvl) / atr[t]
                    if min_pen <= pen <= max_pen:
                        out.append((t, -sgn, plvl, f"SWEEP_{kind}", pbar, pen, ext))
                    pending = None
                    taken = pbar
                    continue
                if t - st >= reclaim:
                    pending = None
                    taken = pbar                       # accepted beyond: no sweep, the level is gone
                    continue
                pending = (st, plvl, pbar, ext)
                continue
            if sbar[t] == taken:
                continue
            through = (h[t] > lvl) if sgn > 0 else (l[t] < lvl)
            if not through:
                continue
            ext = h[t] if sgn > 0 else l[t]
            if sgn * (c[t] - lvl) < 0:                 # same-bar reclaim
                pen = sgn * (ext - lvl) / atr[t]
                if min_pen <= pen <= max_pen:
                    out.append((t, -sgn, lvl, f"SWEEP_{kind}", sbar[t], pen, ext))
                taken = sbar[t]
            elif reclaim > 0:
                pending = (t, lvl, sbar[t], ext)
            else:
                taken = sbar[t]
    return pd.DataFrame(out, columns=["t", "side", "level", "kind", "swing_bar", "pen_atr", "extreme"]).sort_values("t")


def fvg_at(tf: pd.DataFrame, t: int, side: int) -> tuple[float, float] | None:
    """Fair value gap created by bar t-1 (three-bar pattern t-2, t-1, t). Returns (top, bottom) or None."""
    if t < 2:
        return None
    h, l = tf.high.to_numpy(), tf.low.to_numpy()
    if side > 0 and l[t] > h[t - 2]:
        return l[t], h[t - 2]
    if side < 0 and h[t] < l[t - 2]:
        return l[t - 2], h[t]
    return None


def order_block(tf: pd.DataFrame, t: int, side: int, lookback: int = 10, use_body: bool = False) -> tuple[float, float] | None:
    """Last opposite-colour candle before the break bar t (within `lookback`). Bullish OB = last down candle."""
    o, h, l, c = (tf[k].to_numpy() for k in ("open", "high", "low", "close"))
    for k in range(t - 1, max(t - lookback, 0) - 1, -1):
        if (side > 0 and c[k] < o[k]) or (side < 0 and c[k] > o[k]):
            top = max(o[k], c[k]) if use_body else h[k]
            bot = min(o[k], c[k]) if use_body else l[k]
            return top, bot
    return None


def zones(tf: pd.DataFrame, breaks: pd.DataFrame, zone: str, use_body: bool = False) -> pd.DataFrame:
    """OB or FVG zone for each break (BOS/CHoCH rows), known at the break bar's close. A resting limit order at
    the zone's near edge is the entry; the M1 simulator decides whether and when it fills (any touch fills,
    including touches that then run straight through the zone — those count as real losing trades)."""
    out = []
    for b in breaks.itertuples():
        z = order_block(tf, b.t, b.side, use_body=use_body) if zone == "OB" else fvg_at(tf, b.t, b.side)
        if z is None:
            continue
        top, bot = z
        edge, far = (top, bot) if b.side > 0 else (bot, top)
        out.append((b.t, b.side, edge, far, f"{zone}_{b.kind}"))
    return pd.DataFrame(out, columns=["t", "side", "entry_price", "far", "kind"])
