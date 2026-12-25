"""M1 candles behind one interface. Times are naive UTC, prices are BID.

A new source (the team's database, later) is one class: subclass ``CandleSource`` and write
``_read``.
"""

from abc import ABC, abstractmethod
from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.trader.report.models import Issue


@dataclass(frozen=True)
class Bar:
    time: datetime  # of its OPEN
    open: float
    high: float
    low: float
    close: float
    tick_volume: int
    volume: int
    spread: float  # in price units; the LOWEST in the bar, so bid + spread is a floor for ask


def is_summary_bar(tick_volume: int, volume: int, settings: dict) -> bool:
    """A fake bar the export adds: no real volume, yet a great many ticks."""
    return volume == 0 and tick_volume > settings["summary_tick_volume"]


class CandleSource(ABC):
    def __init__(self, settings: dict) -> None:
        """``settings`` is the config's [market] table."""
        self.max_window = timedelta(days=settings["max_window_days"])
        self.issues: list[Issue] = []

    def get_m1(self, start_utc: datetime, end_utc: datetime) -> list[Bar]:
        """The bars that open in [start, end). One call never spans more than ``max_window``."""
        if end_utc - start_utc > self.max_window:
            raise ValueError(f"A candle request may span {self.max_window.days} days at most.")
        return self._read(start_utc, end_utc)

    @abstractmethod
    def _read(self, start_utc: datetime, end_utc: datetime) -> list[Bar]: ...

    def bounds(self) -> tuple[datetime, datetime] | None:
        """(time of the first bar, time of the last bar), UTC; None if the source cannot say.

        Coverage is not the same as "has a bar": the market is closed at night and at the
        weekend, which is normal. What is missing is time the source does not cover at all,
        before its first bar or after its last."""
        return None

    @property
    def coverage_end(self) -> datetime | None:
        """Where the data ends: the end of the last bar (its open plus one minute). None = unknown,
        which is never treated as a limit."""
        found = self.bounds()
        return found[1] + timedelta(minutes=1) if found else None

    @property
    def coverage_start(self) -> datetime | None:
        found = self.bounds()
        return found[0] if found else None

    def covers(self, start_utc: datetime, end_utc: datetime) -> bool:
        """Whether [start, end) lies inside the covered span (gaps for closed hours are inside)."""
        found = self.bounds()
        return found is None or (
            found[0] <= start_utc and end_utc <= found[1] + timedelta(minutes=1)
        )


class MemorySource(CandleSource):
    """Bars already in memory."""

    def __init__(self, bars: list[Bar], settings: dict) -> None:
        super().__init__(settings)
        self._bars = sorted(bars, key=lambda b: b.time)
        self._times = [b.time for b in self._bars]

    def bounds(self) -> tuple[datetime, datetime] | None:
        return (self._times[0], self._times[-1]) if self._times else None

    def _read(self, start_utc: datetime, end_utc: datetime) -> list[Bar]:
        return self._bars[bisect_left(self._times, start_utc) : bisect_left(self._times, end_utc)]
