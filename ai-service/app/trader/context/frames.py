"""Higher-timeframe bars, built in memory from the M1 candle source.

Bar boundaries follow the export's SERVER clock (the config's reference zone, verified for this
export), like MT5: M5-H4 start at server clock multiples of their length, D1 at server midnight
(a trading day), W1 at server Monday 00:00, built from D1.

Point in time: ``closed_bars(tf, when)`` returns only bars whose END is at or before ``when``,
so the bar being formed at ``when`` is never read. A bar once closed never changes, so each is
built once and kept.
"""

from bisect import bisect_left
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.trader.market.candles import Bar, CandleSource

EPOCH = datetime(1970, 1, 1)
UTC = ZoneInfo("UTC")
MINUTES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60, "H4": 240, "D1": 1440, "W1": 10080}
SESSION_MINUTES = {"D1": 1440, "W1": 5 * 1440}  # a full bar's nominal minutes
CHUNKS_KEPT = 64


@dataclass(frozen=True)
class FrameBar:
    start: datetime  # server clock, naive
    open: float
    high: float
    low: float
    close: float
    count: int  # M1 bars it was built from


class Frames:
    """One evaluation's bars. ``zone`` is the export's server clock, ``context`` the config's
    [context] table."""

    def __init__(self, source: CandleSource, zone: str, context: dict) -> None:
        self.source = source
        self.zone = ZoneInfo(zone)
        self.context = context
        self._chunk_span = source.max_window
        self._chunks: OrderedDict[int, tuple[list[datetime], list[Bar]]] = OrderedDict()
        self._bars: dict[tuple[str, datetime], FrameBar | None] = {}
        self._offsets: dict[datetime, timedelta] = {}

    # --- clock ----------------------------------------------------------------------------

    def to_local(self, utc: datetime) -> datetime:
        hour = utc.replace(minute=0, second=0, microsecond=0)
        if hour not in self._offsets:
            self._offsets[hour] = hour.replace(tzinfo=UTC).astimezone(self.zone).utcoffset()
        return utc + self._offsets[hour]

    def to_utc(self, local: datetime) -> datetime:
        return local.replace(tzinfo=self.zone).astimezone(UTC).replace(tzinfo=None)

    @staticmethod
    def floor(local: datetime, tf: str) -> datetime:
        if tf == "W1":
            day = local.replace(hour=0, minute=0, second=0, microsecond=0)
            return day - timedelta(days=day.weekday())
        if tf == "D1":
            return local.replace(hour=0, minute=0, second=0, microsecond=0)
        minutes = local.hour * 60 + local.minute
        step = MINUTES[tf]
        minutes -= minutes % step
        return local.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)

    @staticmethod
    def end_of(bar: FrameBar, tf: str) -> datetime:
        return bar.start + timedelta(minutes=MINUTES[tf])

    # --- coverage ---------------------------------------------------------------------

    @property
    def coverage_end(self) -> datetime | None:
        """Where the source's data ends (UTC); None if it cannot say."""
        return self.source.coverage_end

    def beyond_coverage(self, end: datetime) -> bool:
        """Whether something up to ``end`` (UTC) needs data the source does not have: after its
        last bar. Missing bars inside the covered span (closed market) do not count."""
        limit = self.source.coverage_end
        return limit is not None and end > limit

    # --- M1 ----------------------------------------------------------------------------

    def _chunk(self, index: int) -> tuple[list[datetime], list[Bar]]:
        if index in self._chunks:
            self._chunks.move_to_end(index)
            return self._chunks[index]
        start = EPOCH + index * self._chunk_span
        bars = self.source.get_m1(start, start + self._chunk_span)
        self._chunks[index] = ([b.time for b in bars], bars)
        if len(self._chunks) > CHUNKS_KEPT:
            self._chunks.popitem(last=False)
        return self._chunks[index]

    def m1(self, start: datetime, end: datetime) -> list[Bar]:
        """The M1 bars that open in [start, end), UTC."""
        if end <= start:
            return []
        out: list[Bar] = []
        first, last = (
            (start - EPOCH) // self._chunk_span,
            (end - EPOCH - timedelta(microseconds=1)) // self._chunk_span,
        )
        for index in range(first, last + 1):
            times, bars = self._chunk(index)
            out += bars[bisect_left(times, start) : bisect_left(times, end)]
        return out

    def previous_m1(self, before: datetime) -> Bar | None:
        """The last bar opening before ``before``, looking back ``history_lookback_days``."""
        index = (before - EPOCH - timedelta(microseconds=1)) // self._chunk_span
        reach = timedelta(days=self.context["history_lookback_days"])
        while EPOCH + index * self._chunk_span + self._chunk_span > before - reach:
            times, bars = self._chunk(index)
            position = bisect_left(times, before) - 1
            if position >= 0:
                return bars[position]
            index -= 1
        return None

    # --- bars ----------------------------------------------------------------------------

    def bar(self, tf: str, start: datetime) -> FrameBar | None:
        """The bar of ``tf`` starting at server time ``start`` (built from whatever M1 exists)."""
        key = (tf, start)
        if key not in self._bars:
            self._bars[key] = self._week(start) if tf == "W1" else self._build(tf, start)
        return self._bars[key]

    def _build(self, tf: str, start: datetime) -> FrameBar | None:
        end = start + (timedelta(days=1) if tf == "D1" else timedelta(minutes=MINUTES[tf]))
        bars = self.m1(self.to_utc(start), self.to_utc(end))
        if not bars:
            return None
        return FrameBar(
            start,
            bars[0].open,
            max(b.high for b in bars),
            min(b.low for b in bars),
            bars[-1].close,
            len(bars),
        )

    def _week(self, start: datetime) -> FrameBar | None:
        days = [self.bar("D1", start + timedelta(days=d)) for d in range(7)]
        days = [d for d in days if d]
        if not days:
            return None
        return FrameBar(
            start,
            days[0].open,
            max(d.high for d in days),
            min(d.low for d in days),
            days[-1].close,
            sum(d.count for d in days),
        )

    def bars_between(self, tf: str, start: datetime, end: datetime) -> list[FrameBar]:
        """Every bar of ``tf`` that opens in [start, end) (UTC), for drawing a chart. Unlike
        ``closed_bars`` this may include the bar that was forming at ``start``'s moment."""
        step = (
            timedelta(days=7)
            if tf == "W1"
            else (timedelta(days=1) if tf == "D1" else timedelta(minutes=MINUTES[tf]))
        )
        local_end = self.to_local(end)
        cursor, found = self.floor(self.to_local(start), tf), []
        while cursor < local_end:
            bar = self.bar(tf, cursor)
            if bar and self.to_utc(cursor) >= start:
                found.append(bar)
            cursor += step
        return found

    def closed_bars(self, tf: str, when: datetime, count: int) -> list[FrameBar]:
        """The last ``count`` bars of ``tf`` that had CLOSED by ``when`` (UTC), oldest first.
        Fewer if the history is shorter."""
        step = (
            timedelta(days=7)
            if tf == "W1"
            else (timedelta(days=1) if tf == "D1" else timedelta(minutes=MINUTES[tf]))
        )
        cursor = self.floor(self.to_local(when), tf)  # the bar being formed: not read
        found: list[FrameBar] = []
        while len(found) < count:
            start = cursor - step
            bar = self.bar(tf, start)
            if bar:
                found.append(bar)
                cursor = start
                continue
            before = self.previous_m1(self.to_utc(start))
            if before is None:
                break
            cursor = self.floor(self.to_local(before.time), tf) + step
        return found[::-1]
