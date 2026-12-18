"""Dense per-minute view of a period's bars, and the exclusions of the candidate grid.

``Series`` is built from the bars the access layer returned for ONE period (plus the look-back
before it). Everything a candidate at time ``t`` may use is found at indices below ``t``; the
path of its label is read from [t, t + T) only, and only for candidates that passed the checks.
"""

from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import numpy as np
import pyarrow as pa

from ml import lockbox, splits
from ml.config import Horizon, ModelConfig
from ml.data import integrity as it
from ml.labels import atr as atr_mod

UTC = ZoneInfo("UTC")
KEPT = 0
REASONS = {
    1: "embargo",
    2: "purged_label_window_crosses_period_boundary",
    3: "market_closed",
    4: "daily_break_window",
    5: "insufficient_history_for_atr",
    6: "gap_or_flagged_bar_in_atr_lookback",
    8: "label_window_crosses_weekend",
    9: "gap_or_flagged_bar_in_label_window",
    10: "label_window_beyond_loaded_bars",
    11: "zero_atr",
    12: "outside_training_and_validation",
}
CODE = {name: code for code, name in REASONS.items()}


@dataclass
class Series:
    base: int  # the minute of index 0 (UTC, minutes since 1970)
    open_mask: np.ndarray  # the schedule says the market is open
    hi: np.ndarray  # bid high, close, spread (price units): NaN where there is no usable bar
    lo: np.ndarray
    close: np.ndarray
    spread: np.ndarray
    usable_minutes: np.ndarray
    bad_cum: np.ndarray  # prefix sums: open minutes with no clean bar, and flagged bars
    bad_cum_strict: np.ndarray  # the same, without the edge-minute tolerance
    flagged_cum: np.ndarray  # prefix sums: flagged bars (not summary bars)
    missing_cum: np.ndarray  # prefix sums: open minutes with no bar, edge minutes excepted
    break_cum: np.ndarray  # prefix sums of closed minutes: the daily break
    weekend_cum: np.ndarray  # ... and the weekend (a closure of at least weekend_min_closed_hours)
    ny_minute: np.ndarray  # New York minute of the day
    open_idx: np.ndarray  # indices of the scheduled-open minutes: the TRADING-time grid
    open_rank: np.ndarray  # open minutes before each index (prefix sums of open_mask)
    ohlc: tuple = field(repr=False, default=())
    _bars: dict = field(default_factory=dict, repr=False)

    @property
    def size(self) -> int:
        return len(self.open_mask)

    def bars(self, timeframe: str) -> atr_mod.BarSeries:
        if timeframe not in self._bars:
            m = self.usable_minutes
            o, h, lo, c = (a[m - self.base] for a in self.ohlc)
            self._bars[timeframe] = atr_mod.aggregate(m, o, h, lo, c, atr_mod.MINUTES[timeframe])
        return self._bars[timeframe]

    @classmethod
    def from_table(cls, table: pa.Table, config: ModelConfig) -> "Series":
        """``table``: the dataset's columns (all rows, usable or not) for the loaded span."""
        p = config.labels
        ts = table["ts_utc"].to_numpy().astype("datetime64[s]").astype(np.int64) // 60
        flags = table["flags"].to_numpy()
        usable = table["usable"].to_numpy(zero_copy_only=False).astype(bool)
        grid = it.OpenMinutes(int(ts[0]), int(ts[-1]), config.market)
        n = len(grid.mask)
        index = ts - grid.base

        def dense(name, scale=1.0):
            out = np.full(n, np.nan)
            col = table[name].to_numpy(zero_copy_only=False).astype(float)
            out[index[usable]] = col[usable] * scale
            return out

        hi, lo, cl, op = dense("high"), dense("low"), dense("close"), dense("open")
        sp = dense("spread_points", 0.01)
        clean = np.zeros(n, dtype=bool)
        clean[index[usable & (flags == 0)]] = True
        flagged_real = np.zeros(n, dtype=bool)
        flagged_real[index[(flags != 0) & (flags & it.F_SUMMARY == 0)]] = True
        open_mask = grid.mask
        missing = open_mask & ~clean & ~flagged_real
        edge = np.zeros(n, dtype=bool)
        for step in range(1, p["edge_minute_tolerance"] + 1):
            edge[: n - step] |= open_mask[: n - step] & ~open_mask[step:]
        bad = missing & ~edge | flagged_real
        strict = missing | flagged_real
        closed = ~open_mask
        weekend = _long_runs(closed, p["weekend_min_closed_hours"] * 60)
        return cls(
            base=grid.base,
            open_mask=open_mask,
            hi=hi,
            lo=lo,
            close=cl,
            spread=sp,
            usable_minutes=ts[usable],
            bad_cum=_cum(bad),
            flagged_cum=_cum(flagged_real),
            missing_cum=_cum(missing & ~edge),
            bad_cum_strict=_cum(strict),
            break_cum=_cum(closed & ~weekend),
            weekend_cum=_cum(weekend),
            ny_minute=_ny_minute(grid.base, n, config.market["schedule_zone"]),
            open_idx=np.flatnonzero(open_mask),
            open_rank=_cum(open_mask),
            ohlc=(op, hi, lo, cl),
        )


def _cum(mask: np.ndarray) -> np.ndarray:
    return np.concatenate([[0], np.cumsum(mask, dtype=np.int64)])


def _long_runs(mask: np.ndarray, length: int) -> np.ndarray:
    """The True runs of ``mask`` that are at least ``length`` long."""
    edges = np.diff(np.concatenate([[0], mask.view(np.int8), [0]]))
    starts, stops = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    out = np.zeros(len(mask), dtype=bool)
    for a, b in zip(starts, stops, strict=True):
        if b - a >= length:
            out[a:b] = True
    return out


def _ny_minute(base: int, n: int, zone: str) -> np.ndarray:
    """The local minute of the day (0-1439) in the schedule's zone for every minute."""
    from datetime import datetime, timedelta

    tz, epoch = ZoneInfo(zone), datetime(1970, 1, 1, tzinfo=UTC)
    first_hour = base // 60
    hours = np.arange(first_hour, (base + n) // 60 + 1)
    offsets = np.array(
        [
            int((epoch + timedelta(hours=int(h))).astimezone(tz).utcoffset().total_seconds() // 60)
            for h in hours
        ]
    )
    minutes = base + np.arange(n)
    return ((minutes + offsets[minutes // 60 - first_hour]) % 1440).astype(np.int16)


@dataclass
class Evaluation:
    t: np.ndarray
    reason: np.ndarray  # 0 = kept
    r: np.ndarray  # ATR of the horizon's timeframe (price units); NaN unless computed
    close: np.ndarray  # bid close of the bar that closes at t
    spread: np.ndarray  # that bar's spread (price units)
    atr_closed_count: np.ndarray
    edge_dependent: np.ndarray  # kept only because of the edge-minute tolerance
    lookback_crosses_weekend: np.ndarray
    crosses_break: np.ndarray  # kept, and its window continues across the daily break

    @property
    def kept(self) -> np.ndarray:
        return self.reason == KEPT


def evaluate(
    s: Series, t: np.ndarray, period: np.ndarray, horizon: Horizon, config: ModelConfig
) -> Evaluation:
    """Exclusions in a fixed order (each candidate is counted under the FIRST that applies), then
    R, the entry bar and its spread for the kept ones. ``t``: entry minutes (UTC); ``period``:
    ``ml.splits`` codes. Uses only bars that closed at or before ``t`` for R and the entry."""
    p, ctx = config.labels, config.context
    n = len(t)
    reason = np.zeros(n, dtype=np.int8)

    def mark(mask: np.ndarray, name: str) -> None:
        reason[mask & (reason == KEPT)] = CODE[name]

    if (period == splits.TEST).any():
        raise lockbox.LockboxSealedError("A candidate in the sealed final test period.")
    mark(period == splits.OUTSIDE, "outside_training_and_validation")
    mark(period == splits.EMBARGO, "embargo")
    mark(period == splits.PURGED, "purged_label_window_crosses_period_boundary")
    ti = t - s.base
    inside = (ti >= 1) & (ti < s.size)
    ti = np.clip(ti, 1, s.size - 1)
    mark(~inside | ~s.open_mask[ti] | ~s.open_mask[ti - 1], "market_closed")
    margin = p["break_margin_minutes"]
    start = config.market["schedule_break_start_hour"] * 60 - margin
    stop = config.market["schedule_break_end_hour"] * 60 + margin
    mark((s.ny_minute[ti] >= start) & (s.ny_minute[ti] < stop), "daily_break_window")

    bars = s.bars(horizon.timeframe)
    window, period_n = ctx["warmup_bars"], ctx["atr_period"]
    closed = np.searchsorted(bars.end, t, side="right")  # bars CLOSED at or before t
    mark(closed < window, "insufficient_history_for_atr")
    first_bar = np.clip(closed - window, 0, len(bars.start) - 1)
    look_start = np.clip(bars.start[first_bar] - s.base, 0, s.size - 1)
    look_bad = s.bad_cum[ti] - s.bad_cum[look_start]
    mark(look_bad > 0, "gap_or_flagged_bar_in_atr_lookback")

    # The window is the next T OPEN-MARKET minutes from t: the closed hour of the daily break is
    # skipped. It must not cross the weekend close, and no scheduled-open minute of it may be
    # missing or flagged (that also catches holidays and early closes).
    barrier = int(horizon.barrier.total_seconds() // 60)
    last_pos = s.open_rank[ti] + barrier - 1  # ti is an open minute here
    mark(last_pos >= len(s.open_idx), "label_window_beyond_loaded_bars")
    end = s.open_idx[np.minimum(last_pos, len(s.open_idx) - 1)] + 1
    mark(s.weekend_cum[end] - s.weekend_cum[ti] > 0, "label_window_crosses_weekend")
    mark(s.bad_cum[end] - s.bad_cum[ti] > 0, "gap_or_flagged_bar_in_label_window")

    r = np.full(n, np.nan)
    keep = reason == KEPT
    if keep.any():
        r[keep] = ctx_atr(bars, closed[keep], window, period_n) * p["r_atr_multiple"]
    mark(~(r > 0), "zero_atr")
    keep = reason == KEPT
    strict = (s.bad_cum_strict[ti] - s.bad_cum_strict[look_start] > 0) | (
        s.bad_cum_strict[end] - s.bad_cum_strict[ti] > 0
    )
    entry_bar = ti - 1
    return Evaluation(
        t=t,
        reason=reason,
        r=np.where(keep, r, np.nan),
        close=np.where(keep, s.close[entry_bar], np.nan),
        spread=np.where(keep, s.spread[entry_bar], np.nan),
        atr_closed_count=closed,
        edge_dependent=keep & strict,
        lookback_crosses_weekend=keep & (s.weekend_cum[ti] - s.weekend_cum[look_start] > 0),
        crosses_break=keep & (s.break_cum[end] - s.break_cum[ti] > 0),
    )


def ctx_atr(bars: atr_mod.BarSeries, closed: np.ndarray, window: int, period: int) -> np.ndarray:
    """ATR for each entry; entries that share their last closed bar share the computation."""
    unique, back = np.unique(closed, return_inverse=True)
    return atr_mod.wilder_atr(bars, unique, window, period)[back]
