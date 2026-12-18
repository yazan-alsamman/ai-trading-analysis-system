"""Bars of M1..H4 from the dense per-minute view of a period, with their quality.

Bars start on the export's SERVER clock (the market config's reference zone, as
``app.context.frames``): M5, M15 and H1 at multiples of their length (the server offset is whole
hours, so also in UTC), H4 at server-clock multiples of four hours (not a UTC multiple: the
offset is +2 or +3 h). A bar is closed at ``end``; a feature at ``t`` may use a bar only if
``end <= t``.

The ``full`` sequence has one bar for every bar interval that holds a scheduled-open minute, so
a missing stretch of data shows up as DEFECTIVE bars (NaN prices) and a feature can refuse to be
computed over it: a bar is defective if any of its minutes is flagged, if more than
``max_missing_share`` of its open minutes have no bar, or if it has no price at all. The ``ok``
sequence drops the defective bars, as ``app.context.frames`` does for bars that do not exist, so
a value over it (rule C01's EMA and ATR) is the app's own.
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from ml.config import ModelConfig
from ml.data import holidays as holidays_mod
from ml.features.spec import MINUTES
from ml.labels.series import Series

UTC = ZoneInfo("UTC")
EPOCH = datetime(1970, 1, 1)


@dataclass
class TfBars:
    tf: str
    start: np.ndarray  # minute of the bar's open (UTC)
    end: np.ndarray  # the bar has CLOSED at this minute
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    true_range: np.ndarray  # high - low for the first bar; NaN after a defective bar
    defect: np.ndarray  # bool
    defect_cum: np.ndarray  # prefix sums of ``defect``

    @property
    def size(self) -> int:
        return len(self.start)

    def closed_count(self, t: np.ndarray) -> np.ndarray:
        """How many bars had CLOSED at or before each minute ``t``."""
        return np.searchsorted(self.end, t, side="right")

    def usable(self, closed: np.ndarray, window: int, recent: int, min_share: float) -> np.ndarray:
        """The NaN rule of the features: enough bars, at least ``min_share`` of the ``window``
        expected bars that closed last are present, and none of the last ``recent`` is missing."""
        first = closed - window
        have = first >= 0
        first = np.where(have, first, 0)
        absent = self.defect_cum[closed] - self.defect_cum[first]
        near = np.maximum(closed - min(recent, window), 0)
        last_absent = self.defect_cum[closed] - self.defect_cum[near]
        return have & (absent <= (1 - min_share) * window) & (last_absent == 0)


def holiday_adjusted(s: Series, config: ModelConfig) -> Series:
    """The series with the confirmed holiday closures and early closes (``config.holidays``) as
    CLOSED market, like the weekend: they are not open minutes, so a bar they cover does not
    exist and their missing minutes are not gaps. For features only: labels keep the rule that a
    window crossing a holiday is excluded (``ml.labels``)."""
    n = s.size
    hol = holidays_mod.closed_minutes(s.base, n, config.holidays)
    open_h = s.open_mask & ~hol
    missing = np.diff(s.missing_cum) > 0
    flagged = np.diff(s.flagged_cum) > 0
    edge = np.zeros(n, dtype=bool)  # the minute before a closure: the feed stops a minute early
    for step in range(1, config.labels["edge_minute_tolerance"] + 1):
        edge[: n - step] |= open_h[: n - step] & ~open_h[step:]
    missing_h = missing & open_h & ~edge
    flagged_h = flagged & open_h

    def cum(mask: np.ndarray) -> np.ndarray:
        return np.concatenate([[0], np.cumsum(mask, dtype=np.int64)])

    return replace(
        s,
        open_mask=open_h,
        open_rank=cum(open_h),
        missing_cum=cum(missing_h),
        flagged_cum=cum(flagged_h),
        bad_cum=cum(missing_h | flagged_h),
    )


def server_offsets(base: int, n: int, zone: str) -> np.ndarray:
    """The server clock's offset from UTC, in minutes, for every minute of the grid."""
    z = ZoneInfo(zone)
    hours = (n + 59) // 60 + 2
    start = EPOCH + timedelta(minutes=base - base % 60)
    table = np.empty(hours, dtype=np.int64)
    for i in range(hours):
        moment = (start + timedelta(hours=i)).replace(tzinfo=UTC)
        table[i] = int(moment.astimezone(z).utcoffset().total_seconds() // 60)
    index = (np.arange(n) + base % 60) // 60
    return table[index]


def build(
    s: Series, tf: str, zone: str, max_missing_share: float, offsets=None
) -> tuple[TfBars, TfBars]:
    """(full, ok) sequences of ``tf`` bars."""
    n, step = s.size, MINUTES[tf]
    off = server_offsets(s.base, n, zone) if offsets is None else offsets
    minute = np.arange(s.base, s.base + n, dtype=np.int64)
    ids = (minute + off) // step
    cuts = np.flatnonzero(np.diff(ids)) + 1
    first = np.concatenate([[0], cuts])
    last = np.concatenate([cuts, [n]]) - 1
    n_open = s.open_rank[last + 1] - s.open_rank[first]
    keep = n_open > 0
    first, last, n_open = first[keep], last[keep], n_open[keep]
    o_dense, h_dense, l_dense, c_dense = s.ohlc
    high = _reduce(np.fmax, h_dense, first, last)
    low = _reduce(np.fmin, l_dense, first, last)
    valid = ~np.isnan(c_dense)
    where = np.where(valid, np.arange(n), n)
    first_valid = _reduce(np.minimum, where, first, last)
    where = np.where(valid, np.arange(n), -1)
    last_valid = _reduce(np.maximum, where, first, last)
    has_price = last_valid >= 0
    opening = np.where(has_price, o_dense[np.minimum(first_valid, n - 1)], np.nan)
    closing = np.where(has_price, c_dense[np.maximum(last_valid, 0)], np.nan)
    flagged = s.flagged_cum[last + 1] - s.flagged_cum[first]
    missing = s.missing_cum[last + 1] - s.missing_cum[first]
    defect = (flagged > 0) | (missing > max_missing_share * n_open) | ~has_price
    for a in (opening, high, low, closing):
        a[defect] = np.nan
    start = ids[first] * step - off[first]
    end = (ids[last] + 1) * step - off[last]
    full = _bars(tf, start, end, opening, high, low, closing, defect)
    good = ~defect
    ok = _bars(
        tf, start[good], end[good], opening[good], high[good], low[good], closing[good],
        np.zeros(int(good.sum()), dtype=bool),
    )  # fmt: skip
    return full, ok


def _bars(tf, start, end, opening, high, low, closing, defect) -> TfBars:
    previous = np.concatenate([[np.nan], closing[:-1]])
    tr = np.maximum(high - low, np.maximum(np.abs(high - previous), np.abs(low - previous)))
    if len(tr):
        tr[0] = high[0] - low[0]
    return TfBars(
        tf, start, end, opening, high, low, closing, tr, defect,
        np.concatenate([[0], np.cumsum(defect, dtype=np.int64)]),
    )  # fmt: skip


def _reduce(func, values: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """``func.reduce`` of ``values[first:last+1]`` for each (first, last), where the groups are
    ordered, non-overlapping and may leave gaps between them."""
    stops = last + 1
    idx = np.empty(2 * len(first), dtype=np.int64)
    idx[0::2], idx[1::2] = first, np.minimum(stops, len(values))
    # reduceat over [first_0, stop_0, first_1, stop_1, ...]: every second result is a group
    out = func.reduceat(values, np.minimum(idx, len(values) - 1))[0::2]
    # a group that ends at the array end needs its own handling: reduceat's last slice is open
    if stops[-1] >= len(values):
        out[-1] = func.reduce(values[first[-1] : stops[-1]])
    return out
