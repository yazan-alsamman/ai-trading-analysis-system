"""Fast vectorized first-touch (triple-barrier) labeler on M1 bars.

Same price and cost model as research/engine/sim.py, so labels match the engine
trade by trade (see test_label.py::test_matches_engine), but every candidate is
simulated INDEPENDENTLY (no "one position at a time" skipping) and in numpy
chunks instead of a Python loop (~1M candidate-geometries per few seconds).

Price model
- Bars are BID OHLC. ASK = bid + spread (spread already includes the safety
  points), unless explicit ask OHLC arrays are given (tick-built bars).
- Long enters at ask, exits at bid. Short enters at bid, exits at ask.
- Commission (round trip, per ounce) is charged once per closed portion.
- R_px = |fill - sl| + commission. A full stop = -1R (minus slippage / gaps).

Conservative intrabar rules (identical to the engine)
1. Gap through the stop at a bar open (not the fill bar): exit at that open.
2. Stop and target inside the same M1 bar: the stop wins ("amb" flag = 1).
3. A stop/limit entry filled inside bar j: the target cannot be hit in bar j,
   the stop can.
4. Break-even / partial triggers computed on bar k act from bar k+1 (BE);
   a partial fills on bar k unless the stop is hit on bar k.
5. Time barrier: exit at the close of the last allowed bar. The last allowed bar
   is min(fill bar + max_bars - 1, first "forced" bar), forced = session flat
   (23:45), Friday flat (23:30), the next bar more than 30 minutes away, and optionally
   <= news_close_min minutes before a category-A release (engine news_policy="close").

Public API
- Market.from_frame(df, costs)      arrays + entry/forced-exit masks from engine.data.load_market
- label_events(mkt, events, costs)  shared-interface labels (win, r, mfe_r, mae_r, bars, exit_reason, ...)
- label_grid(mkt, pos, side, atr, costs, sl_mults, tp_ratios, horizons)
                                    many fill-anchored geometries for the same candidates in one pass
- label_managed(...)                same as label_events with break-even and/or a partial close
- m5_close_positions(df)            M1 positions of M5 closes (signal bars)
- htf_atr_at(df, rule, n, pos)      causal ATR(rule, n) known at M1 position pos (SMA of TR, as MT5 iATR)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

BIG = 1 << 30
REASONS = np.array(["sl", "sl_gap", "tp", "max_bars", "forced", "no_fill", "bad_sl", "be_stop"])
R_SL, R_SLGAP, R_TP, R_TIME, R_FORCED, R_NOFILL, R_BADSL, R_BE = range(8)


# --------------------------------------------------------------------------- market arrays
@dataclass
class Market:
    time: np.ndarray
    open: np.ndarray        # bid
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    a_open: np.ndarray      # ask
    a_high: np.ndarray
    a_low: np.ndarray
    a_close: np.ndarray
    spread: np.ndarray      # price units, incl. safety
    entry_ok: np.ndarray    # a new order may fill on this bar
    next_forced: np.ndarray  # index of the first forced-exit bar >= k

    @property
    def n(self) -> int:
        return len(self.open)

    @classmethod
    def from_arrays(cls, time, o, h, l, c, spread, mod, dow, blocked=None, max_spread=0.60,
                    flat_minute=23 * 60 + 45, friday_flat_minute=23 * 60 + 30, exit_on_gap_min=30,
                    forbidden=(23 * 60, 60), ask=None, mins_to_a=None, news_close_min=None):
        o, h, l, c, spread = (np.asarray(x, float) for x in (o, h, l, c, spread))
        n = len(o)
        if ask is None:
            ao, ah, al, ac = o + spread, h + spread, l + spread, c + spread
        else:
            ao, ah, al, ac = (np.asarray(x, float) for x in ask)
        time = np.asarray(time)
        mod, dow = np.asarray(mod), np.asarray(dow)
        forced = np.zeros(n, bool)
        if flat_minute is not None:
            forced |= mod >= flat_minute
        if friday_flat_minute is not None:
            forced |= (dow == 4) & (mod >= friday_flat_minute)
        gap = np.r_[(time[1:] - time[:-1]) > np.timedelta64(exit_on_gap_min, "m"), True]
        forced |= gap
        if news_close_min is not None and mins_to_a is not None:   # engine news_policy="close"
            forced |= np.asarray(mins_to_a, float) <= news_close_min
        idx = np.flatnonzero(forced)
        next_forced = idx[np.searchsorted(idx, np.arange(n))]
        a, b = forbidden
        forb = (mod >= a) | (mod < b) if a > b else (mod >= a) & (mod < b)
        blocked = np.zeros(n, bool) if blocked is None else np.asarray(blocked, bool)
        entry_ok = ~blocked & ~forb & (spread <= max_spread + 1e-12)
        return cls(time, o, h, l, c, ao, ah, al, ac, spread, entry_ok, next_forced)

    @classmethod
    def from_frame(cls, df: pd.DataFrame, costs, **kw):
        blocked = df["entry_blocked"].to_numpy(bool) if "entry_blocked" in df else None
        mta = df["mins_to_a"].to_numpy(float) if "mins_to_a" in df else None
        return cls.from_arrays(df.index.to_numpy(), df["open"], df["high"], df["low"], df["close"],
                               df["spread_px"], df["mod"].to_numpy(), df["dow"].to_numpy(), blocked,
                               max_spread=costs.max_spread_pts * 0.01, mins_to_a=mta, **kw)


# --------------------------------------------------------------------------- helpers
def m5_close_positions(df: pd.DataFrame, rule: str = "5min") -> np.ndarray:
    """M1 position of the last bar inside each M5 bar (the bar whose close is the M5 close)."""
    pos = pd.Series(np.arange(len(df)), index=df.index)
    return pos.resample(rule, label="left", closed="left").last().dropna().astype(int).to_numpy()


def htf_atr_at(df: pd.DataFrame, rule: str, n: int, pos: np.ndarray) -> np.ndarray:
    """ATR(n) on `rule` bars (SMA of true range), as known at the close of M1 bar `pos`
    (latest HTF bar whose last M1 bar is <= pos). Causal."""
    p = pd.Series(np.arange(len(df)), index=df.index)
    r = df.resample(rule, label="left", closed="left")
    h = pd.DataFrame({"high": r["high"].max(), "low": r["low"].min(), "close": r["close"].last(),
                      "pos": p.resample(rule, label="left", closed="left").last()}).dropna()
    prev = h["close"].shift(1)
    tr = np.maximum(h["high"] - h["low"], np.maximum((h["high"] - prev).abs(), (h["low"] - prev).abs()))
    a = tr.rolling(n).mean().to_numpy()
    hp = h["pos"].to_numpy().astype(int)
    k = np.searchsorted(hp, np.asarray(pos), side="right") - 1
    out = np.where(k >= 0, a[np.maximum(k, 0)], np.nan)
    return out


def _first(mask: np.ndarray) -> np.ndarray:
    return np.where(mask.any(1), mask.argmax(1), BIG)


# --------------------------------------------------------------------------- entries
def _fill(mkt: Market, pos, side, kind, price, expiry, slip):
    """Vectorized entry. Returns fill bar j (-1 = no fill), fill price, tp_ok_on_fill_bar."""
    N = len(pos)
    j_out = np.full(N, -1)
    f_out = np.full(N, np.nan)
    tp_ok0 = np.ones(N, bool)
    live = np.ones(N, bool)
    max_e = int(np.max(expiry)) if N else 0
    for e in range(1, max_e + 1):
        j = pos + e
        cand = live & (e <= expiry) & (j < mkt.n)
        if not cand.any():
            break
        jj = np.minimum(j, mkt.n - 1)
        ok = mkt.entry_ok[jj]
        live &= ~(cand & ~ok)            # blocked bar cancels the order (engine rule)
        cand &= ok
        o, h, l = mkt.open[jj], mkt.high[jj], mkt.low[jj]
        ao, ah, al = mkt.a_open[jj], mkt.a_high[jj], mkt.a_low[jj]
        L = side > 0
        f = np.full(N, np.nan)
        m = cand & (kind == 0)                                   # market
        f[m] = np.where(L[m], ao[m] + slip, o[m] - slip)
        m = cand & (kind == 1)                                   # stop
        hitL, hitS = m & L & (ah >= price), m & ~L & (l <= price)
        f[hitL] = np.maximum(price[hitL], ao[hitL]) + slip
        f[hitS] = np.minimum(price[hitS], o[hitS]) - slip
        m = cand & (kind == 2)                                   # limit
        hitL, hitS = m & L & (al <= price), m & ~L & (h >= price)
        f[hitL] = np.minimum(price[hitL], ao[hitL])
        f[hitS] = np.maximum(price[hitS], o[hitS])
        got = cand & ~np.isnan(f)
        j_out[got], f_out[got] = j[got], f[got]
        tp_ok0[got] = kind[got] == 0
        live &= ~got
    return j_out, f_out, tp_ok0


# --------------------------------------------------------------------------- core
class _Paths:
    """Exit-side price paths for a chunk of trades: rows = trades, cols = bar offset from fill bar."""

    def __init__(self, mkt: Market, j, side, max_bars):
        H = int(np.max(max_bars))
        off = np.arange(H)
        K = np.minimum(j[:, None] + off, mkt.n - 1)
        L = (side > 0)[:, None]
        self.fav = np.where(L, mkt.high[K], mkt.a_low[K])
        self.adv = np.where(L, mkt.low[K], mkt.a_high[K])
        self.ex_o = np.where(L, mkt.open[K], mkt.a_open[K])
        self.ex_c = np.where(L, mkt.close[K], mkt.a_close[K])
        self.forced_off = mkt.next_forced[j] - j                # offset of first forced bar
        self.off = off
        self.s = side[:, None].astype(float)
        self.rows = np.arange(len(j))

    def end_off(self, max_bars):
        return np.minimum(np.asarray(max_bars) - 1, self.forced_off)

    def hits(self, sl, tp, tp_ok0, end):
        valid = self.off[None, :] <= end[:, None]
        sl_hit = (self.s * (self.adv - sl[:, None]) <= 0) & valid
        tp_hit = (self.s * (self.fav - tp[:, None]) >= 0) & valid & ~np.isnan(tp)[:, None]
        tp_hit[:, 0] &= tp_ok0
        return _first(sl_hit), _first(tp_hit)


def _resolve(P: _Paths, fill, sl, tp, side, fs, ft, end, max_bars, comm, slip):
    """Exit offset, price and reason for unmanaged triple barrier given first-hit offsets."""
    r = P.rows
    is_sl = (fs <= ft) & (fs <= end)
    is_tp = ~is_sl & (ft <= end)
    e = np.where(is_sl, fs, np.where(is_tp, ft, end))
    ex_o = P.ex_o[r, np.minimum(e, P.ex_o.shape[1] - 1)]
    ex_c = P.ex_c[r, np.minimum(e, P.ex_c.shape[1] - 1)]
    gap = is_sl & (e > 0) & (side * (ex_o - sl) <= 0)
    px = np.where(is_sl, np.where(gap, ex_o, sl) - side * slip,
                  np.where(is_tp, np.where(e > 0, np.where(side > 0, np.maximum(tp, ex_o), np.minimum(tp, ex_o)), tp),
                           ex_c))
    reason = np.where(is_sl, np.where(gap, R_SLGAP, R_SL),
                      np.where(is_tp, R_TP, np.where(e >= np.asarray(max_bars) - 1, R_TIME, R_FORCED)))
    r_px = side * (fill - sl) + comm
    rr = (side * (px - fill) - comm) / r_px
    amb = is_sl & (ft == fs)
    return e, px, reason, rr, r_px, amb


def _excursions(P: _Paths, fill, e, px, r_px, side, comm, timed):
    """Engine-style MFE/MAE in net R: bars before the exit bar (and the exit bar itself for
    time exits, which happen at its close), plus the exit price."""
    before = P.off[None, :] < (e + timed)[:, None]
    nr = lambda x: (P.s * (x - fill[:, None]) - comm) / r_px[:, None]
    best = np.where(before, nr(P.fav), -np.inf).max(1)
    worst = np.where(before, nr(P.adv), np.inf).min(1)
    ex = (side * (px - fill) - comm) / r_px
    return np.maximum(best, ex), np.minimum(worst, ex)


KIND = {"market": 0, "stop": 1, "limit": 2}


def _prep(mkt, events, costs, anchor):
    ev = events.reset_index(drop=True)
    N = len(ev)
    pos = ev["pos"].to_numpy(int)
    side = ev["side"].to_numpy(int)
    kind = ev["entry_kind"].map(KIND).to_numpy(int) if "entry_kind" in ev else np.zeros(N, int)
    price = ev["entry_price"].to_numpy(float) if "entry_price" in ev else np.full(N, np.nan)
    expiry = ev["expiry"].fillna(1).to_numpy(int) if "expiry" in ev else np.ones(N, int)
    max_bars = ev["max_bars"].to_numpy(int)
    j, fill, tp_ok0 = _fill(mkt, pos, side, kind, price, expiry, costs.slip_px)
    if anchor == "fill":       # sl / tp given as distances from the actual fill
        sl = fill - side * ev["sl_dist"].to_numpy(float)
        tp = fill + side * ev["tp_dist"].to_numpy(float)
    else:
        sl = ev["sl"].to_numpy(float)
        tp = ev["tp"].to_numpy(float) if "tp" in ev else np.full(N, np.nan)
    if "tp_r" in ev:           # TP as a multiple of the actual stop distance from the fill
        tr = ev["tp_r"].to_numpy(float)
        tp = np.where(np.isnan(tp) & ~np.isnan(tr), fill + side * tr * np.abs(fill - sl), tp)
    return ev, pos, side, j, fill, tp_ok0, sl, tp, max_bars


def label_events(mkt: Market, events: pd.DataFrame, costs, anchor: str = "abs", chunk: int = 20000) -> pd.DataFrame:
    """events: pos, side (+1/-1), max_bars, and either sl/tp (absolute, anchor='abs') or
    sl_dist/tp_dist (from the fill, anchor='fill'); optional entry_kind, entry_price, expiry, and
    tp_r (TP = tp_r x actual stop distance from the fill, used where tp is NaN / absent).
    Returns events + fill_pos, fill, sl_px, tp_px, r_px, r, win, mfe_r, mae_r, bars, exit_reason, amb."""
    ev, pos, side, j, fill, tp_ok0, sl, tp, max_bars = _prep(mkt, events, costs, anchor)
    comm, slip = costs.comm_px, costs.slip_px
    N = len(ev)
    out = {k: np.full(N, np.nan) for k in ("r", "r_px", "mfe_r", "mae_r", "exit_px")}
    out["bars"] = np.zeros(N, int)
    out["reason"] = np.full(N, R_NOFILL)
    out["amb"] = np.zeros(N, bool)
    ok = (j >= 0)
    bad = ok & ~(side * (fill - sl) > 0)
    out["reason"][bad] = R_BADSL
    ok &= ~bad
    idx = np.flatnonzero(ok)
    for a in range(0, len(idx), chunk):
        ii = idx[a:a + chunk]
        P = _Paths(mkt, j[ii], side[ii], max_bars[ii])
        end = P.end_off(max_bars[ii])
        fs, ft = P.hits(sl[ii], tp[ii], tp_ok0[ii], end)
        e, px, reason, rr, r_px, amb = _resolve(P, fill[ii], sl[ii], tp[ii], side[ii], fs, ft, end,
                                               max_bars[ii], comm, slip)
        mfe, mae = _excursions(P, fill[ii], e, px, r_px, side[ii], comm,
                                (reason == R_TIME) | (reason == R_FORCED))
        out["r"][ii], out["r_px"][ii], out["exit_px"][ii] = rr, r_px, px
        out["mfe_r"][ii], out["mae_r"][ii] = mfe, mae
        out["bars"][ii], out["reason"][ii], out["amb"][ii] = e + 1, reason, amb
    res = ev.copy()
    res["fill_pos"] = np.where(ok, j, -1)
    res["fill"] = fill
    res["sl_px"], res["tp_px"] = sl, tp
    for k in ("r_px", "r", "mfe_r", "mae_r", "exit_px", "bars", "amb"):
        res[k] = out[k]
    res["exit_reason"] = REASONS[out["reason"]]
    res["win"] = np.where(ok, (out["r"] > 0).astype(float), np.nan)
    return res


def label_managed(mkt: Market, events: pd.DataFrame, costs, anchor: str = "abs", be_at_r=None,
                  be_lock_r: float = 0.0, partial_at_r=None, partial_frac: float = 0.5,
                  chunk: int = 20000) -> pd.DataFrame:
    """Like label_events, with optional break-even (stop -> net be_lock_r after +be_at_r net, from
    the next bar) and an optional partial close of partial_frac at +partial_at_r net (engine rules)."""
    ev, pos, side, j, fill, tp_ok0, sl, tp, max_bars = _prep(mkt, events, costs, anchor)
    comm, slip = costs.comm_px, costs.slip_px
    N = len(ev)
    r_out = np.full(N, np.nan)
    reason_out = np.full(N, R_NOFILL)
    bars_out = np.zeros(N, int)
    part_out = np.zeros(N, bool)
    ok = (j >= 0) & (side * (fill - sl) > 0)
    idx = np.flatnonzero(ok)
    for a in range(0, len(idx), chunk):
        ii = idx[a:a + chunk]
        s, f, sl0, tp_, mb = side[ii], fill[ii], sl[ii], tp[ii], max_bars[ii]
        P = _Paths(mkt, j[ii], s, mb)
        end = P.end_off(mb)
        valid = P.off[None, :] <= end[:, None]
        r_px = s * (f - sl0) + comm
        level = lambda x: f + s * (comm + x * r_px)
        S = P.s
        fav_ok = valid.copy()
        fav_ok[:, 0] &= tp_ok0[ii]
        # break-even trigger (best uses every bar, incl. a mid-bar fill bar)
        if be_at_r is not None:
            trig = _first((S * (P.fav - level(be_at_r)[:, None]) >= 0) & valid)
            be_px = level(be_lock_r)
        else:
            trig = np.full(len(ii), BIG)
            be_px = sl0
        after = P.off[None, :] > trig[:, None]
        stop_lvl = np.where(after, be_px[:, None], sl0[:, None])
        stop_hit = (S * (P.adv - stop_lvl) <= 0) & valid
        fs = _first(stop_hit)
        ft = _first((S * (P.fav - tp_[:, None]) >= 0) & fav_ok & ~np.isnan(tp_)[:, None])
        # a BE trigger on the same bar as an exit does not matter; trig only shifts the stop after it
        is_sl = (fs <= ft) & (fs <= end)
        is_tp = ~is_sl & (ft <= end)
        e = np.where(is_sl, fs, np.where(is_tp, ft, end))
        r = P.rows
        ec = np.minimum(e, P.ex_o.shape[1] - 1)
        ex_o, ex_c = P.ex_o[r, ec], P.ex_c[r, ec]
        act = np.where(e > trig, be_px, sl0)
        gap = is_sl & (e > 0) & (s * (ex_o - act) <= 0)
        px = np.where(is_sl, np.where(gap, ex_o, act) - s * slip,
                      np.where(is_tp, np.where(e > 0, np.where(s > 0, np.maximum(tp_, ex_o), np.minimum(tp_, ex_o)), tp_),
                               ex_c))
        reason = np.where(is_sl, np.where(e > trig, R_BE, np.where(gap, R_SLGAP, R_SL)),
                          np.where(is_tp, R_TP, np.where(e >= mb - 1, R_TIME, R_FORCED)))
        frac_rem = np.ones(len(ii))
        realized = np.zeros(len(ii))
        if partial_at_r is not None:
            lv = level(partial_at_r)
            fp = _first((S * (P.fav - lv[:, None]) >= 0) & fav_ok)
            done = (fp < e) | ((fp == e) & ~is_sl)          # stop on the same bar wins
            fpc = np.minimum(fp, P.ex_o.shape[1] - 1)
            o_fp = P.ex_o[r, fpc]
            ppx = np.where(fp > 0, np.where(s > 0, np.maximum(lv, o_fp), np.minimum(lv, o_fp)), lv)
            realized = np.where(done, partial_frac * (s * (ppx - f) - comm), 0.0)
            frac_rem = np.where(done, 1 - partial_frac, 1.0)
            part_out[ii] = done
        pnl = realized + frac_rem * (s * (px - f) - comm)
        r_out[ii] = pnl / r_px
        reason_out[ii] = reason
        bars_out[ii] = e + 1
    res = ev.copy()
    res["r"] = r_out
    res["win"] = np.where(ok, (r_out > 0).astype(float), np.nan)
    res["exit_reason"] = REASONS[reason_out]
    res["bars"] = bars_out
    res["partial"] = part_out
    return res


# --------------------------------------------------------------------------- grid
def label_grid(mkt: Market, pos, side, atr, costs, sl_mults, tp_ratios, horizons, group=None,
               chunk: int = 15000) -> pd.DataFrame:
    """Market entries at the bar after `pos`; SL = m * atr and TP = q * SL, both measured from the
    actual fill (exit-side prices), for every (m, q) and max holding h (bars), in one pass per chunk.
    If `group` (int array over candidates, e.g. year*100+hour) is given, returns aggregated stats per
    (group, m, q, h): n, n_win (r>0), n_tp, n_sl, n_to (time-outs incl. forced), n_to_win, sum_r,
    sum_r2, sum_r_to, sum_bars, sum_bars_res, sum_r_win, n_amb. Otherwise one compact row per (candidate, m, q, h)."""
    pos, side, atr = np.asarray(pos), np.asarray(side), np.asarray(atr, float)
    N = len(pos)
    kind = np.zeros(N, int)
    j, fill, tp_ok0 = _fill(mkt, pos, side, kind, np.full(N, np.nan), np.ones(N, int), costs.slip_px)
    ok = (j >= 0) & np.isfinite(atr) & (atr > 0)
    idx = np.flatnonzero(ok)
    H = int(max(horizons))
    comm, slip = costs.comm_px, costs.slip_px
    parts, acc = [], {}
    if group is not None:
        group = np.asarray(group)
        gvals, ginv = np.unique(group, return_inverse=True)
        G = len(gvals)
    for a in range(0, len(idx), chunk):
        ii = idx[a:a + chunk]
        P = _Paths(mkt, j[ii], side[ii], np.full(len(ii), H))
        endH = P.end_off(np.full(len(ii), H))
        s, f = side[ii], fill[ii]
        for m in sl_mults:
            d = m * atr[ii]
            sl = f - s * d
            for q in tp_ratios:
                tp = f + s * q * d
                fs, ft = P.hits(sl, tp, tp_ok0[ii], endH)
                for h in horizons:
                    hh = np.full(len(ii), h)
                    end = P.end_off(hh)
                    e, px, reason, rr, r_px, amb = _resolve(P, f, sl, tp, s, fs, ft, end, hh, comm, slip)
                    if group is None:
                        parts.append(pd.DataFrame({
                            "cand": ii.astype(np.int32), "m": np.float32(m), "q": np.float32(q),
                            "h": np.int16(h), "r": rr.astype(np.float32), "reason": reason.astype(np.int8),
                            "bars": (e + 1).astype(np.int16), "amb": amb}))
                        continue
                    g = ginv[ii]
                    to = (reason == R_TIME) | (reason == R_FORCED)
                    win = rr > 0
                    stats = {"n": np.ones_like(rr), "n_win": win, "n_tp": reason == R_TP,
                             "n_sl": (reason == R_SL) | (reason == R_SLGAP), "n_to": to, "n_to_win": to & win,
                             "sum_r": rr, "sum_r2": rr * rr, "sum_r_to": np.where(to, rr, 0.0),
                             "sum_bars": e + 1.0, "sum_bars_res": np.where(to, 0.0, e + 1.0),
                             "sum_r_win": np.where(win, rr, 0.0), "n_amb": amb}
                    key = (m, q, h)
                    cur = acc.setdefault(key, {k: np.zeros(G) for k in stats})
                    for k, v in stats.items():
                        cur[k] += np.bincount(g, weights=np.asarray(v, float), minlength=G)
    if group is None:
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    rows = []
    for (m, q, h), cur in acc.items():
        df = pd.DataFrame(cur)
        df.insert(0, "group", gvals)
        df.insert(1, "m", m)
        df.insert(2, "q", q)
        df.insert(3, "h", h)
        rows.append(df)
    return pd.concat(rows, ignore_index=True)


# --------------------------------------------------------------------------- recommended geometry (DESIGN.md)
GEOM = dict(sl_vu=1.0, tp_r=0.75, max_bars=120, max_cost_share=0.08, comm=0.07)


def seasonal_hour_range(df: pd.DataFrame, pos, days: int = 20) -> np.ndarray:
    """S_H1: mean H1 high-low range of the same server clock hour over the previous `days` trading
    days (strictly before today; needs >= 10). Causal."""
    h = df.resample("1h", label="left", closed="left").agg({"high": "max", "low": "min"}).dropna()
    h["rng"] = h["high"] - h["low"]
    piv = h.assign(day=h.index.normalize(), hour=h.index.hour).pivot_table(index="day", columns="hour", values="rng")
    exp = piv.rolling(days, min_periods=10).mean().shift(1).stack().rename("v")
    t = df.index[np.asarray(pos)]
    return exp.reindex(pd.MultiIndex.from_arrays([t.normalize(), t.hour])).to_numpy()


def vu_at(df: pd.DataFrame, pos) -> np.ndarray:
    """Volatility unit known at the close of M1 bar `pos`: VU = sqrt(ATR(M5,14) * S_H1,20(current hour))."""
    return np.sqrt(htf_atr_at(df, "5min", 14, pos) * seasonal_hour_range(df, pos))


def standard_geometry(df: pd.DataFrame, pos, side, geom: dict = GEOM) -> pd.DataFrame:
    """Recommended fill-anchored geometry for candidates decided at the close of M1 bar `pos`:
    SL = sl_vu x VU from the fill, TP = tp_r x SL, time barrier max_bars M1 bars, market entry next bar.
    floor_ok = cost share of R <= max_cost_share using the spread of the fill bar (live: current spread).
    Use with label_events(..., anchor='fill')."""
    pos, side = np.asarray(pos), np.asarray(side)
    vu = vu_at(df, pos)
    d = geom["sl_vu"] * vu
    sp = df["spread_px"].to_numpy()[np.minimum(pos + 1, len(df) - 1)]
    cost = sp + geom["comm"]
    return pd.DataFrame({"pos": pos, "side": side, "entry_kind": "market", "sl_dist": d,
                         "tp_dist": geom["tp_r"] * d, "max_bars": geom["max_bars"], "atr_ref": vu,
                         "cost_px": cost, "cost_share": cost / (d + geom["comm"]),
                         "floor_ok": d >= cost / geom["max_cost_share"] - geom["comm"]})
