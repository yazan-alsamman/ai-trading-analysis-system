"""The gold trading schedule, to tell a market that was CLOSED from data that is MISSING.

Closed: the daily break and the weekend, in America/New_York (config [market] schedule_*).
Trading minutes count only the time between them. A holiday or early close is not in the
schedule, so it counts as trading time here; the caller decides what a gap it causes means.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

UTC = ZoneInfo("UTC")
MINUTE = timedelta(minutes=1)


def _open_segments(day: date, s: dict) -> list[tuple[datetime, datetime]]:
    """The open stretches of one New York calendar day, in naive UTC."""
    zone = ZoneInfo(s["schedule_zone"])
    start, end = s["schedule_break_start_hour"], s["schedule_break_end_hour"]
    weekday, close, reopen = (
        day.weekday(),
        s["schedule_week_close_weekday"],
        s["schedule_week_open_weekday"],
    )
    if weekday == close:
        spans = [(0, start)]  # closes for the weekend at the break
    elif weekday == reopen:
        spans = [(end, 24)]  # opens at the end of the break
    elif close < weekday < reopen:
        spans = []  # the closed days between
    else:
        spans = [(0, start), (end, 24)]
    out = []
    for first, last in spans:
        a = datetime(day.year, day.month, day.day, tzinfo=zone) + timedelta(hours=first)
        b = datetime(day.year, day.month, day.day, tzinfo=zone) + timedelta(hours=last)
        out.append((a.astimezone(UTC).replace(tzinfo=None), b.astimezone(UTC).replace(tzinfo=None)))
    return out


def trading_minutes(start_utc: datetime, end_utc: datetime, s: dict) -> int:
    """Minutes of [start, end) in which gold trades (naive UTC in, whole minutes out)."""
    if end_utc <= start_utc:
        return 0
    zone = ZoneInfo(s["schedule_zone"])
    first = start_utc.replace(tzinfo=UTC).astimezone(zone).date() - timedelta(days=1)
    last = end_utc.replace(tzinfo=UTC).astimezone(zone).date() + timedelta(days=1)
    total, day = timedelta(0), first
    while day <= last:
        for a, b in _open_segments(day, s):
            lo, hi = max(a, start_utc), min(b, end_utc)
            if hi > lo:
                total += hi - lo
        day += timedelta(days=1)
    return int(total / MINUTE)


def is_open(when_utc: datetime, s: dict) -> bool:
    return trading_minutes(when_utc, when_utc + MINUTE, s) > 0
