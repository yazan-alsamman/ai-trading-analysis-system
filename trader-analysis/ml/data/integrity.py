"""Integrity checks on the training bars. Everything here FLAGS and COUNTS; nothing is deleted.

All arrays are numpy, sorted by time; times are minutes since 1970-01-01 (UTC unless stated).
"""

from datetime import datetime, timedelta

import numpy as np

from app.market import schedule

EPOCH = datetime(1970, 1, 1)
F_SUMMARY = 1  # removed summary bar (assumption B30): a gap, never a price
F_DUPLICATE = 2  # same minute as an earlier bar
F_OUT_OF_ORDER = 4  # earlier in time than the row before it in the file
F_OHLC = 8  # low > open/close, high < open/close, or a price <= 0
F_JUMP = 16  # an isolated extreme one-bar jump that reverts
F_CLOSED_MARKET = 32  # a real bar that opens while the schedule says the market is closed
UNUSABLE = F_SUMMARY | F_DUPLICATE | F_OHLC  # never a real price
FLAG_NAMES = {
    F_SUMMARY: "summary_bar",
    F_DUPLICATE: "duplicate_timestamp",
    F_OUT_OF_ORDER: "out_of_order",
    F_OHLC: "ohlc_invalid",
    F_JUMP: "extreme_jump",
    F_CLOSED_MARKET: "closed_market",
}


def years(minutes: np.ndarray) -> np.ndarray:
    """The calendar year of each time."""
    return (minutes.astype("datetime64[m]").astype("datetime64[Y]").astype(np.int64) + 1970).astype(
        np.int32
    )


def ohlc_invalid(o, h, lo, c) -> np.ndarray:
    prices = np.stack([o, h, lo, c])
    with np.errstate(invalid="ignore"):
        ok = (
            np.isfinite(prices).all(axis=0)
            & (prices > 0).all(axis=0)
            & (lo <= o)
            & (lo <= c)
            & (o <= h)
            & (c <= h)
            & (lo <= h)
        )
    return ~ok


def extreme_jumps(times: np.ndarray, close: np.ndarray, valid: np.ndarray, p: dict) -> np.ndarray:
    """Bars whose close jumps away from the previous valid close and is back at the next bar.

    Only bars with a valid bar one minute before and one minute after are judged (a gap is not a
    jump). The size to beat is the larger of ``jump_floor`` (relative) and ``jump_multiple`` times
    the trailing mean absolute one-minute move of the ``jump_trailing_bars`` before the bar."""
    mask = np.zeros(len(times), dtype=bool)
    idx = np.flatnonzero(valid)
    if len(idx) < 4:
        return mask
    t, c = times[idx], close[idx].astype(float)
    ret = np.zeros(len(idx))
    adjacent = np.zeros(len(idx), dtype=bool)  # a valid bar one minute before
    adjacent[1:] = np.diff(t) == 1
    ret[1:] = np.where(adjacent[1:], np.diff(c) / c[:-1], 0.0)
    n = p["jump_trailing_bars"]
    csum = np.concatenate([[0.0], np.cumsum(np.abs(ret))])
    lo = np.maximum(np.arange(len(idx)) - n, 0)
    trailing = (csum[np.arange(len(idx))] - csum[lo]) / np.maximum(np.arange(len(idx)) - lo, 1)
    limit = np.maximum(p["jump_floor"], p["jump_multiple"] * trailing)
    big = adjacent & (np.abs(ret) >= limit)
    first = np.flatnonzero(big)
    first = first[first + 1 < len(idx)]
    nxt = first + 1
    follows = adjacent[nxt]
    move = c[first] - c[first - 1]
    back = np.abs(c[nxt] - c[first - 1]) <= p["jump_revert_share"] * np.abs(move)
    isolated = ~big[first - 1] if len(first) else first.astype(bool)
    hit = follows & back & isolated
    mask[idx[first[hit]]] = True
    return mask


class OpenMinutes:
    """Which minutes the gold schedule says are open (``app.market.schedule``), as a prefix sum
    so that "open minutes between two bars" is a subtraction."""

    def __init__(self, first_min: int, last_min: int, settings: dict) -> None:
        self.base = first_min - 3 * 1440
        size = last_min - self.base + 3 * 1440
        mask = np.zeros(size, dtype=bool)
        first_day = (EPOCH + timedelta(minutes=first_min)).date() - timedelta(days=3)
        last_day = (EPOCH + timedelta(minutes=last_min)).date() + timedelta(days=3)
        day = first_day
        while day <= last_day:
            # the schedule's own segments (naive UTC), so there is one definition of "open"
            for a, b in schedule._open_segments(day, settings):
                lo = int((a - EPOCH).total_seconds() // 60) - self.base
                hi = int((b - EPOCH).total_seconds() // 60) - self.base
                mask[max(lo, 0) : max(min(hi, size), 0)] = True
            day += timedelta(days=1)
        self.mask = mask
        self.cum = np.concatenate([[0], np.cumsum(mask, dtype=np.int64)])

    def is_open(self, minutes: np.ndarray) -> np.ndarray:
        return self.mask[minutes - self.base]

    def between(self, start: np.ndarray, stop: np.ndarray) -> np.ndarray:
        """Open minutes in [start, stop)."""
        return self.cum[stop - self.base] - self.cum[start - self.base]


def find_gaps(present: np.ndarray, grid: OpenMinutes) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Missing minutes inside open trading hours between consecutive present minutes.

    ``present``: the minutes that have a real bar, sorted and unique. Returns (first missing
    minute, next present minute, open minutes missing) for each gap with at least one missing
    open minute. The daily break and the weekend are closed market, not gaps."""
    if len(present) < 2:
        empty = np.empty(0, dtype=np.int64)
        return empty, empty, empty
    holes = np.flatnonzero(np.diff(present) > 1)
    start = present[holes] + 1
    stop = present[holes + 1]
    missing = grid.between(start, stop)
    keep = missing > 0
    return start[keep], stop[keep], missing[keep]


def bucket(missing: np.ndarray, edges: list[int]) -> np.ndarray:
    """The bucket of each gap length: edges [1, 5, 59] make 1, 2-5, 6-59 and 60+."""
    return np.searchsorted(np.asarray(edges), missing, side="left")


def bucket_labels(edges: list[int]) -> list[str]:
    labels, low = [], 1
    for edge in edges:
        labels.append(f"{low}" if edge == low else f"{low}-{edge}")
        low = edge + 1
    labels.append(f"{low}+")
    return labels
