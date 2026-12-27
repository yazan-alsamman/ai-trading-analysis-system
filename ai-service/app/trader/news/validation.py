"""The calendar's check against prices (step E2b; a check, never a source): for each event, the M1
high-low range in the release minute divided by the median range at the same New York minute
over the previous 20 trading days. Only ratios leave this module, never a price.

    trading day   a day whose same New York minute has a bar; the search goes back at most
                  ``max_back_days`` calendar days
    not checked   no bar in the release minute (e.g. Good Friday), or fewer than ``days``
                  earlier trading days (the start of the export)
"""

from bisect import bisect_left
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

NEW_YORK, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
EPOCH = datetime(1970, 1, 1)


@dataclass(frozen=True)
class Ratio:
    event_id: str
    code: str
    year: int
    ratio: float | None  # None: not checked
    reason: str | None = None


def to_utc(local: datetime) -> datetime:
    return local.replace(tzinfo=NEW_YORK).astimezone(UTC).replace(tzinfo=None)


def range_lookup(times, highs, lows) -> Callable[[datetime], float | None]:
    """The high-low range of the bar that opens at a naive UTC minute, or None; ``times`` are
    sorted minutes since 1970-01-01 UTC."""

    def bar_range(when_utc: datetime) -> float | None:
        minute = (when_utc - EPOCH).total_seconds() / 60
        i = bisect_left(times, minute)
        if i < len(times) and times[i] == minute:
            return highs[i] - lows[i]
        return None

    return bar_range


def release_ratios(
    events: Iterable[tuple[str, str, datetime]],
    bar_range: Callable[[datetime], float | None],
    days: int = 20,
    max_back_days: int = 60,
) -> list[Ratio]:
    """``events``: (event id, code, New York local time of the release)."""
    found = []
    for event_id, code, local in events:
        own = bar_range(to_utc(local))
        previous, day = [], local
        while len(previous) < days and (local - day).days < max_back_days:
            day -= timedelta(days=1)
            earlier = bar_range(to_utc(day))
            if earlier is not None:
                previous.append(earlier)
        if own is None:
            found.append(Ratio(event_id, code, local.year, None, "no bar in the release minute"))
        elif len(previous) < days:
            found.append(Ratio(event_id, code, local.year, None, f"fewer than {days} earlier days"))
        else:
            base = median(previous)
            found.append(Ratio(event_id, code, local.year, own / base if base else float("inf")))
    return found
