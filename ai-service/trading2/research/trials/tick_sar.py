"""Tick-level trailing stop-and-reverse simulator (trial 3, rules in T3_PREREG.md).

sar(bid, ask, d) -> list of trades (side, entry_idx, exit_idx, entry_px, exit_px) for ONE session.
Long: track highest bid since entry; reverse at the first tick with bid <= max_bid - d (fill at that bid).
Short: track lowest ask since entry; reverse at the first tick with ask >= min_ask + d (fill at that ask).
Entry: OCO from the first tick: buy when ask >= ask0 + d, sell when bid <= bid0 - d.
The last open position is closed at the session's last tick (bid for longs, ask for shorts).
Vectorized search per leg in growing chunks (no per-tick Python loop).
"""
from __future__ import annotations

import numpy as np

CHUNK0 = 512


def _first_long_exit(bid: np.ndarray, i: int, d: float) -> int:
    """First j > i with bid[j] <= max(bid[i..j]) - d, or -1."""
    n = len(bid)
    run = bid[i]
    a, w = i + 1, CHUNK0
    while a < n:
        b = min(n, a + w)
        seg = bid[a:b]
        acc = np.maximum.accumulate(np.maximum(seg, run))   # running max incl. carry
        hit = np.flatnonzero(seg <= acc - d)
        if hit.size:
            return a + int(hit[0])
        run = acc[-1]
        a, w = b, w * 2
    return -1


def _first_short_exit(ask: np.ndarray, i: int, d: float) -> int:
    """First j > i with ask[j] >= min(ask[i..j]) + d, or -1."""
    n = len(ask)
    run = ask[i]
    a, w = i + 1, CHUNK0
    while a < n:
        b = min(n, a + w)
        seg = ask[a:b]
        acc = np.minimum.accumulate(np.minimum(seg, run))
        hit = np.flatnonzero(seg >= acc + d)
        if hit.size:
            return a + int(hit[0])
        run = acc[-1]
        a, w = b, w * 2
    return -1


def _entry(bid, ask, d):
    up = np.flatnonzero(ask >= ask[0] + d)
    dn = np.flatnonzero(bid <= bid[0] - d)
    iu = int(up[0]) if up.size else -1
    idn = int(dn[0]) if dn.size else -1
    if iu < 0 and idn < 0:
        return -1, 0
    if idn < 0 or (iu >= 0 and iu <= idn):
        return iu, 1
    return idn, -1


def sar(bid: np.ndarray, ask: np.ndarray, d: float) -> list[tuple]:
    n = len(bid)
    if n < 2:
        return []
    i, side = _entry(bid, ask, d)
    if i < 0:
        return []
    trades = []
    px = ask[i] if side > 0 else bid[i]
    while True:
        j = _first_long_exit(bid, i, d) if side > 0 else _first_short_exit(ask, i, d)
        if j < 0:                                   # session end: close at the last tick
            out = bid[n - 1] if side > 0 else ask[n - 1]
            trades.append((side, i, n - 1, px, out))
            return trades
        out = bid[j] if side > 0 else ask[j]
        trades.append((side, i, j, px, out))
        side, i, px = -side, j, out                # reverse at the same price


def pnl(trades, comm: float = 0.07, slip: float = 0.0) -> np.ndarray:
    if not trades:
        return np.zeros(0)
    t = np.array([(s, e, x) for s, _, _, e, x in trades], float)
    return t[:, 0] * (t[:, 2] - t[:, 1]) - comm - 2 * slip
