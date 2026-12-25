"""Prices for the synthetic trader generator (step E3a): the pinned FxPro GOLD M1 export, cleaned
by the engine's own reader, as numpy arrays limited to ONE split's price period.

    SplitPrices   the bars whose time lies in [split start, split end] (UTC); nothing later is
                  ever loaded into it, so a trader of a split cannot read another split's
                  prices (decision 74, Amendment 4 "Split windows"). It is also a CandleSource,
                  so the engine reads the same bars for the features.
    open mask     a bar exists AND the gold schedule (America/New_York: the daily break 17-18
                  and the weekend) says the market is open; holidays have no bars
    server time   UTC + the export's measured clock offset (the engine's clock table)
    hourly        H1 bars from M1 on whole UTC hours; ATR(14) and the EMA(50) slope of the
                  closed hours, as the engine computes them

Only the generator may look at prices after an entry (to simulate skill); the feature engine
never imports this package (tested).
"""

from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from app.trader.market import Bar, FxProCsvSource
from app.trader.market.candles import CandleSource

EPOCH = datetime(1970, 1, 1)
MINUTE = 60  # seconds


def to_minute(when: datetime) -> int:
    return int((when - EPOCH).total_seconds() // MINUTE)


def to_time(minute: int) -> datetime:
    return EPOCH + timedelta(minutes=int(minute))


def _ny_open_mask(minutes: np.ndarray, market: dict) -> np.ndarray:
    """True where the gold schedule is open (vectorised form of market.schedule.is_open)."""
    import pandas as pd

    stamps = pd.to_datetime(minutes.astype("int64") * 60, unit="s", utc=True)
    local = stamps.tz_convert(market["schedule_zone"])
    hour = np.asarray(local.hour)
    weekday = np.asarray(local.day_of_week)
    start, end = market["schedule_break_start_hour"], market["schedule_break_end_hour"]
    close, reopen = market["schedule_week_close_weekday"], market["schedule_week_open_weekday"]
    in_break = (hour >= start) & (hour < end)
    closed = in_break.copy()
    closed |= (weekday == close) & (hour >= end)  # Friday after the close
    closed |= (weekday > close) & (weekday < reopen)  # Saturday
    closed |= (weekday == reopen) & (hour < end)  # Sunday before the reopen
    return ~closed


@dataclass
class SplitPrices(CandleSource):
    """M1 bars of one split, as arrays (UTC minutes; bid OHLC; spread in price units)."""

    name: str
    start: date
    end: date  # inclusive
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    lo: np.ndarray
    c: np.ndarray
    spread: np.ndarray
    is_open: np.ndarray
    offsets: list = field(default_factory=list)  # [(utc minute from, offset hours)]
    market: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        CandleSource.__init__(self, self.market)
        self._hourly = None

    # --- the bounds of the split --------------------------------------------------------------

    @property
    def first_minute(self) -> int:
        return to_minute(datetime(self.start.year, self.start.month, self.start.day))

    @property
    def end_minute(self) -> int:
        """The first minute after the split (exclusive)."""
        nxt = self.end + timedelta(days=1)
        return to_minute(datetime(nxt.year, nxt.month, nxt.day))

    def index_at_or_after(self, minute: int) -> int:
        return int(np.searchsorted(self.t, minute, side="left"))

    # --- CandleSource for the engine ----------------------------------------------------------

    def _read(self, start_utc: datetime, end_utc: datetime) -> list[Bar]:
        a = int(np.searchsorted(self.t, to_minute(start_utc), side="left"))
        b = int(np.searchsorted(self.t, to_minute(end_utc), side="left"))
        times = self.t[a:b].astype("datetime64[m]").astype(datetime).tolist()
        cols = zip(times, self.o[a:b].tolist(), self.h[a:b].tolist(), self.lo[a:b].tolist(),
                   self.c[a:b].tolist(), self.spread[a:b].tolist(), strict=True)  # fmt: skip
        return [Bar(t, o, h, lo, c, 0, 0, s) for t, o, h, lo, c, s in cols]

    def bounds(self):
        if not len(self.t):
            return None
        return to_time(self.t[0]), to_time(self.t[-1])

    # --- clock ----------------------------------------------------------------------------------

    def server_offset_hours(self, utc_minute: int) -> int:
        starts = [m for m, _ in self.offsets]
        k = bisect_right(starts, utc_minute) - 1
        return self.offsets[max(k, 0)][1]

    def server_time(self, utc_minute: int) -> datetime:
        return to_time(utc_minute + 60 * self.server_offset_hours(utc_minute))

    # --- hourly bars, ATR and trend ---------------------------------------------------------------

    def hourly(self):
        """(hour start minutes, open, high, low, close, ATR14 of the closed hours up to and
        including each hour, EMA50 slope likewise), built once."""
        if self._hourly is None:
            hours = self.t // 60
            starts = np.flatnonzero(np.r_[True, hours[1:] != hours[:-1]])
            ends = np.r_[starts[1:], len(self.t)]
            ho = self.o[starts]
            hh = np.maximum.reduceat(self.h, starts)
            hl = np.minimum.reduceat(self.lo, starts)
            hc = self.c[ends - 1]
            prev = np.r_[hc[0], hc[:-1]]
            tr = np.maximum(hh - hl, np.maximum(np.abs(hh - prev), np.abs(hl - prev)))
            kernel = np.ones(14) / 14
            atr = np.full(len(tr), np.nan)
            if len(tr) >= 15:
                atr[14:] = np.convolve(tr[1:], kernel, mode="valid")
            alpha = 2 / 51
            ema = np.empty(len(hc))
            ema[0] = hc[0]
            for k in range(1, len(hc)):
                ema[k] = ema[k - 1] + alpha * (hc[k] - ema[k - 1])
            slope = np.r_[0.0, np.diff(ema)]
            slope[:60] = np.nan
            self._hourly = (hours[starts] * 60, ho, hh, hl, hc, atr, slope)
        return self._hourly

    def closed_hour(self, minute: int) -> int:
        """Index of the last H1 bar that had closed by ``minute`` (-1 if none)."""
        starts = self.hourly()[0]
        return int(np.searchsorted(starts + 60, minute, side="right")) - 1

    def atr_at(self, minute: int) -> float | None:
        k = self.closed_hour(minute)
        if k < 0:
            return None
        value = self.hourly()[5][k]
        return None if np.isnan(value) else float(value)

    def slope_at(self, minute: int) -> float | None:
        k = self.closed_hour(minute)
        if k < 0:
            return None
        value = self.hourly()[6][k]
        return None if np.isnan(value) else float(value)


def _split_arrays(source: FxProCsvSource, start: date, end: date) -> dict:
    cols = source._columns
    times = np.asarray(cols[0], dtype=np.int64)
    first = to_minute(datetime(start.year, start.month, start.day))
    nxt = end + timedelta(days=1)
    last = to_minute(datetime(nxt.year, nxt.month, nxt.day))
    a, b = int(np.searchsorted(times, first)), int(np.searchsorted(times, last))
    out = {"t": times[a:b]}
    for key, k in (("o", 1), ("h", 2), ("lo", 3), ("c", 4), ("spread", 7)):
        out[key] = np.asarray(cols[k][a:b], dtype=np.float64)
    offsets = []
    for period in source.clock.periods:
        if period.start is None:
            begin = -(2**62)
        else:
            day = datetime(period.start.year, period.start.month, period.start.day)
            begin = to_minute(day) - 60 * period.offset_hours
        offsets.append((begin, period.offset_hours))
    out["offsets"] = np.asarray(offsets, dtype=np.int64)
    return out


def cache_splits(folder: Path, market: dict, splits: dict, cache: Path) -> dict[str, Path]:
    """Write each split's arrays once to ``cache`` (inside the private folder), so worker
    processes load only their split. ``splits``: name -> (start, end)."""
    cache.mkdir(parents=True, exist_ok=True)
    paths = {name: cache / f"prices_{name}.npz" for name in splits}
    if all(p.exists() for p in paths.values()):
        return paths
    source = FxProCsvSource.pinned(folder, market)
    if source is None:
        raise FileNotFoundError("the pinned FxPro export is not in the private folder")
    for name, (start, end) in splits.items():
        np.savez(paths[name], **_split_arrays(source, start, end))
    return paths


def load_split(
    path: Path,
    market: dict,
    name: str,
    start: date,
    end: date,
    spread_override: float | None = None,
) -> SplitPrices:
    """One split's bars from its cache file. ``spread_override``: a constant spread (the C6
    sensitivity), else each bar's own."""
    with np.load(path) as z:
        arrays = {k: z[k] for k in z.files}
    spread = arrays["spread"]
    if spread_override is not None:
        spread = np.full(len(spread), float(spread_override))
    t = arrays["t"]
    return SplitPrices(
        name=name,
        start=start,
        end=end,
        t=t,
        o=arrays["o"],
        h=arrays["h"],
        lo=arrays["lo"],
        c=arrays["c"],
        spread=spread,
        is_open=_ny_open_mask(t, market),
        offsets=[(int(a), int(b)) for a, b in arrays["offsets"]],
        market=market,
    )
