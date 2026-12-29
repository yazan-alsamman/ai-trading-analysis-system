"""The candle export's own clock, measured from the data.

The export's times are a broker server clock. Gold leaves a daily break between 17:00 and 18:00
New York time, so the first bar after a break of ``clock_min_break_minutes`` or more is the
reopen at 18:00 New York (converted with America/New_York, so US daylight saving is handled).
Its server time minus that moment in UTC is the server's offset from UTC on that day. The
offset of a week is the most common one of its days; days that do not fit (a holiday reopening
late) are outvoted. Weeks with too few clean days, or no clear winner, carry no evidence and
take the offset of the nearest measured week before them (after them at the start).

Consecutive weeks with one offset make a period. A change of offset is expected only on a US or
EU daylight-saving date (or a broker change listed in the config); any other is flagged
``unexplained``. Periods start on a Monday 00:00 of the server clock, so no weekend is ever cut
and moving a period's bars can never reorder them.

Only this export's clock is measured here. A trader's report has its own offset
(``app.market.offset``).
"""

from array import array
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.trader.market.offset import sunday

EPOCH = datetime(1970, 1, 1)
NEW_YORK, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
Reason = Literal["start", "us_dst", "eu_dst", "us_and_eu_dst", "reported", "unexplained"]


@dataclass(frozen=True)
class ClockPeriod:
    start: date | None  # a Monday on the server clock; None: from the first bar
    end: date | None  # the next period's start; None: to the last bar
    offset_hours: int  # server time = UTC + this
    weeks: int
    weeks_measured: int  # the others took the offset of a neighbour
    days_used: int  # clean reopen days in the measured weeks
    days_agreeing: int
    change: Reason  # why this period starts
    differs_from_reference_weeks: int  # weeks whose offset is not the reference zone's

    @property
    def agreement(self) -> float:
        return self.days_agreeing / self.days_used if self.days_used else 0.0


@dataclass
class ClockTable:
    reference_zone: str
    periods: list[ClockPeriod]

    def offset_at(self, server_minutes: int) -> int | None:
        """Hours the server is ahead of UTC at a server-clock time (minutes since 1970)."""
        if not self.periods:
            return None
        index = bisect_right(self._starts(), server_minutes) - 1
        return self.periods[max(index, 0)].offset_hours

    def _starts(self) -> list[int]:
        return [_midnight(p.start) if p.start else -(2**62) for p in self.periods]

    def to_json(self) -> dict:
        return {
            "reference_zone": self.reference_zone,
            "periods": [
                asdict(p) | {"start": _iso(p.start), "end": _iso(p.end)} for p in self.periods
            ],
        }

    @classmethod
    def from_json(cls, data: dict) -> "ClockTable":
        def day(text):
            return date.fromisoformat(text) if text else None

        periods = [p | {"start": day(p["start"]), "end": day(p["end"])} for p in data["periods"]]
        return cls(data["reference_zone"], [ClockPeriod(**p) for p in periods])

    @property
    def unexplained(self) -> list[ClockPeriod]:
        return [p for p in self.periods if p.change == "unexplained"]

    @property
    def differing(self) -> list[ClockPeriod]:
        return [p for p in self.periods if p.differs_from_reference_weeks]


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None


def _midnight(day: date) -> int:
    return (day - EPOCH.date()).days * 1440


def _when(minutes: int) -> datetime:
    return EPOCH + timedelta(minutes=minutes)


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def dst_dates(year: int) -> dict[date, str]:
    """The Sundays on which the US and the EU change their clocks."""
    found: dict[date, str] = {}
    for name, day in (
        ("us", sunday(year, 3, 2)),
        ("us", sunday(year, 11, 1)),
        ("eu", sunday(year, 3, -1)),
        ("eu", sunday(year, 10, -1)),
    ):
        found[day] = "us_and_eu_dst" if day in found else f"{name}_dst"
    return found


def reopen_days(times: array, settings: dict) -> list[tuple[int, int, float]]:
    """Per reopen after a long break: (server minute, offset in whole hours, residual minutes).

    The offset is the one that puts the bar at 18:00 New York on the nearest New York date.
    """
    reopen = settings["clock_reopen_hour_ny"]
    cache: dict[date, int] = {}  # New York date -> its reopen, in minutes since 1970 UTC

    def reopen_utc(day: date) -> int:
        if day not in cache:
            local = datetime(day.year, day.month, day.day, reopen, tzinfo=NEW_YORK)
            cache[day] = _midnight(day) + reopen * 60 - int(local.utcoffset().total_seconds() // 60)
        return cache[day]

    out = []
    break_minutes = settings["clock_min_break_minutes"]
    for before, after in zip(times, times[1:], strict=False):
        if after - before < break_minutes:
            continue
        day = _when(after).date()
        diff = min((after - reopen_utc(day + timedelta(days=step)) for step in (-1, 0, 1)), key=abs)
        hours = round(diff / 60)
        out.append((after, hours, diff - 60 * hours))
    return out


def measure(times: array, settings: dict) -> ClockTable:
    """The offset table of a file's server times (sorted, minutes since 1970 on the server
    clock). Empty if no week gives evidence."""
    tolerance = settings["clock_tolerance_minutes"]
    per_week: dict[date, list[int]] = {}
    for minute, hours, residual in reopen_days(times, settings):
        if abs(residual) <= tolerance:
            per_week.setdefault(_monday(_when(minute).date()), []).append(hours)

    reference = settings["reference_timezone"]
    if not per_week or not times:
        return ClockTable(reference, [])

    weeks, day = [], _monday(_when(times[0]).date())
    last = _monday(_when(times[-1]).date())
    while day <= last:
        weeks.append(day)
        day += timedelta(days=7)

    # (offset, clean days, days agreeing) of a week with evidence
    measured: dict[date, tuple[int, int, int]] = {}
    for week in weeks:
        found = Counter(per_week.get(week, ()))
        top = found.most_common(2)
        n = sum(found.values())
        if (
            n >= settings["clock_min_days_per_week"]
            and top[0][1] / n >= settings["clock_min_week_agreement"]
            and (len(top) == 1 or top[0][1] > top[1][1])
        ):
            measured[week] = (top[0][0], n, top[0][1])

    known = sorted(measured)
    if not known:
        return ClockTable(reference, [])
    offsets: dict[date, int] = {}
    for week in weeks:
        before = [k for k in known if k <= week]
        offsets[week] = measured[before[-1] if before else known[0]][0]

    explained = {date.fromisoformat(d) for d in settings["clock_reported_changes"]}
    periods, run = [], [weeks[0]]
    reasons: list[Reason] = ["start"]
    for week in weeks[1:]:
        if offsets[week] == offsets[run[-1]]:
            run.append(week)
            continue
        periods.append(run)
        reasons.append(_reason(week, known, explained))
        run = [week]
    periods.append(run)

    out = []
    for i, run in enumerate(periods):
        rows = [measured[w] for w in run if w in measured]
        out.append(
            ClockPeriod(
                start=None if i == 0 else run[0],
                end=None if i == len(periods) - 1 else periods[i + 1][0],
                offset_hours=offsets[run[0]],
                weeks=len(run),
                weeks_measured=len(rows),
                days_used=sum(n for _, n, _ in rows),
                days_agreeing=sum(a for _, _, a in rows),
                change=reasons[i],
                differs_from_reference_weeks=sum(
                    _reference(w, reference) != offsets[w] for w in run
                ),
            )
        )
    return ClockTable(reference, out)


def _reason(week: date, measured: list[date], reported: set[date]) -> Reason:
    """Why the offset changed at ``week``: a DST date, or a reported change, between the last
    measured week with the old offset and this one's weekend."""
    before = [m for m in measured if m < week]
    low = before[-1] if before else week - timedelta(days=7)
    window = [low + timedelta(days=d) for d in range(6, (week - low).days, 7)]  # the Sundays
    if any(d in reported for d in window):
        return "reported"
    for year in {d.year for d in window}:
        hit = [r for d, r in dst_dates(year).items() if d in window]
        if hit:
            return hit[0]  # type: ignore[return-value]
    return "unexplained"


def _reference(week: date, zone: str) -> int:
    """The reference zone's hours ahead of UTC in the middle of a week."""
    noon = datetime(week.year, week.month, week.day, 12) + timedelta(days=2)
    return int(noon.replace(tzinfo=ZoneInfo(zone)).utcoffset().total_seconds() // 3600)


def to_utc(times: array, table: ClockTable, zone: str) -> None:
    """Move sorted server times to UTC in place: by the table, or by ``zone`` when the table is
    empty (a file with no week that shows its clock)."""
    if table.periods:
        starts = [-(2**62) if p.start is None else _midnight(p.start) for p in table.periods]
        bounds = [bisect_left(times, s) for s in starts[1:]] + [len(times)]
        first = 0
        for period, last in zip(table.periods, bounds, strict=True):
            shift = period.offset_hours * 60
            for i in range(first, last):
                times[i] -= shift
            first = last
        return
    tz, cache = ZoneInfo(zone), {}
    for i, minute in enumerate(times):
        hour = minute // 60
        if hour not in cache:
            local = _when(hour * 60).replace(tzinfo=tz)
            cache[hour] = int(local.utcoffset().total_seconds() // 60)
        times[i] = minute - cache[hour]
