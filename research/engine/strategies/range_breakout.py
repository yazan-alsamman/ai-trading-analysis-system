"""Candidate 1: session range breakout.

Each day: build the range between range_start and range_end (server minutes).
After range_end and before trade_end, a buy-stop above the range and a
sell-stop below it work as one-cancels-other: the side that breaks first is
traded, the other is cancelled. If both trigger in the same M1 bar the day is
skipped (cannot tell which came first).

Stop: middle of the range (sl_mode="mid") or the opposite side ("opposite").
Target: tp_r times the stop distance from the trigger price.
Days whose range is narrower than min_w or wider than max_w daily ATRs are skipped.
"""
import numpy as np
import pandas as pd


def day_bounds(bars: pd.DataFrame):
    d = bars.index.normalize().to_numpy()
    starts = np.flatnonzero(np.r_[True, d[1:] != d[:-1]])
    return starts, np.r_[starts[1:], len(d)]


def range_breakout(bars: pd.DataFrame, range_start: int = 60, range_end: int = 480, trade_end: int = 840,
                   buffer_atr: float = 0.02, sl_mode: str = "mid", tp_r: float = 1.5,
                   min_w: float = 0.05, max_w: float = 0.6, days=(0, 1, 2, 3, 4)) -> pd.DataFrame:
    mod = bars["mod"].to_numpy()
    hi, lo = bars["high"].to_numpy(), bars["low"].to_numpy()
    sp, atr, dow = bars["spread_px"].to_numpy(), bars["atr_d"].to_numpy(), bars["dow"].to_numpy()
    rows = []
    for s, e in zip(*day_bounds(bars)):
        if dow[s] not in days:
            continue
        m = mod[s:e]
        r = np.flatnonzero((m >= range_start) & (m < range_end)) + s
        if len(r) < 0.8 * (range_end - range_start):
            continue
        rh, rl, a = hi[r].max(), lo[r].min(), atr[r[-1]]
        w = rh - rl
        if not (min_w * a <= w <= max_w * a):
            continue
        t = np.flatnonzero((m >= range_end) & (m < trade_end)) + s
        if len(t) == 0:
            continue
        up, dn = rh + buffer_atr * a, rl - buffer_atr * a
        up_hit = np.flatnonzero(hi[t] + sp[t] >= up)
        dn_hit = np.flatnonzero(lo[t] <= dn)
        fu = up_hit[0] if len(up_hit) else np.inf
        fd = dn_hit[0] if len(dn_hit) else np.inf
        if fu == fd:                     # both inf (no break) or same bar (ambiguous)
            continue
        side = 1 if fu < fd else -1
        k = t[int(min(fu, fd))]
        trigger = up if side > 0 else dn
        if sl_mode == "mid":
            sl = (rh + rl) / 2
        else:
            sl = rl if side > 0 else rh
        risk = abs(trigger - sl)
        rows.append({"bar": k - 1, "side": side, "kind": "stop", "price": trigger, "sl": sl,
                     "tp": trigger + side * tp_r * risk, "expiry": 1, "atr": a,
                     "tag": f"rb_{range_start}_{range_end}", "grade": 1.0})
    return pd.DataFrame(rows, columns=["bar", "side", "kind", "price", "sl", "tp", "expiry", "atr", "tag", "grade"])
