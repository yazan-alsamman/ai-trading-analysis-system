"""The candle export's clock, measured from the daily break (synthetic bars, no private data)."""

from array import array
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.trader.market import clock
from tests.trader.synthetic import CONFIG

SETTINGS = CONFIG.market
NY, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")


def athens(utc: datetime) -> int:
    return int(
        utc.replace(tzinfo=UTC).astimezone(ZoneInfo("Europe/Athens")).utcoffset().seconds // 3600
    )


def server_bars(first: date, last: date, offset_of, skip=lambda d: False) -> array:
    """Gold's bars (one every 20 minutes) as a server clock ``offset_of(utc datetime)`` hours
    ahead of UTC would stamp them: trading from the 18:00 New York reopen (Sunday-Thursday) to
    the 17:00 close (Monday-Friday). ``skip(New York date)`` leaves a day out."""
    minutes = [*range(0, 17 * 60, 20), 17 * 60 - 1]  # the day's morning, up to the close
    evening = range(18 * 60, 24 * 60, 20)  # from the reopen
    out, day = [], first
    while day <= last:
        wanted = []
        if day.weekday() < 5:
            wanted += minutes
        if day.weekday() in (6, 0, 1, 2, 3):
            wanted += evening
        for m in [] if skip(day) else wanted:
            local = datetime(day.year, day.month, day.day, m // 60, m % 60, tzinfo=NY)
            utc = local.astimezone(UTC).replace(tzinfo=None)
            out.append(int((utc - clock.EPOCH).total_seconds() // 60) + offset_of(utc) * 60)
        day += timedelta(days=1)
    return array("q", sorted(out))


def table_of(offset_of, first=date(2023, 1, 2), last=date(2025, 6, 30), **kwargs):
    return clock.measure(server_bars(first, last, offset_of, **kwargs), SETTINGS)


def changes(table):
    return [(p.start, p.offset_hours, p.change) for p in table.periods]


def test_an_athens_clock_is_found_as_athens():
    table = table_of(athens)
    assert [(str(s), o) for s, o, _ in changes(table)] == [
        ("None", 2), ("2023-03-27", 3), ("2023-10-30", 2), ("2024-04-01", 3),
        ("2024-10-28", 2), ("2025-03-31", 3),
    ]  # fmt: skip
    assert {c for _, _, c in changes(table)[1:]} == {"eu_dst"}
    assert table.differing == [] and table.unexplained == []
    assert all(p.agreement == 1.0 for p in table.periods)
    assert (
        sum(p.weeks - p.weeks_measured for p in table.periods) <= 1
    )  # the file's last, partial week


def test_a_clock_that_follows_us_daylight_saving_is_found_a_week_off_athens():
    """Summer time ends on the first Sunday of November (2024-11-03), not the EU's last of
    October: one week the server is an hour ahead of Athens."""

    def shifted(utc: datetime) -> int:
        return 3 if datetime(2024, 3, 31) <= utc < datetime(2024, 11, 3, 6) else athens(utc)

    table = table_of(shifted)
    (differs,) = table.differing
    assert (differs.start, differs.end, differs.offset_hours) == (
        date(2024, 4, 1), date(2024, 11, 4), 3,
    )  # fmt: skip
    assert differs.differs_from_reference_weeks == 1
    assert changes(table)[3:5] == [
        (date(2024, 4, 1), 3, "eu_dst"),
        (date(2024, 11, 4), 2, "us_dst"),
    ]
    assert table.unexplained == []


def test_a_whole_season_an_hour_off_is_a_period_that_differs():
    """Winter 2023-24 stamped at +3 (as if the broker kept summer time)."""

    def shifted(utc: datetime) -> int:
        return 3 if datetime(2023, 10, 29) <= utc < datetime(2024, 3, 31) else athens(utc)

    table = table_of(shifted)
    # the shifted winter merges with the summers on both sides into one period at +3
    merged = [p for p in table.periods if p.offset_hours == 3 and p.weeks > 40]
    assert merged and merged[0].differs_from_reference_weeks == 22
    assert table.unexplained == []


def test_a_change_on_a_date_that_is_no_clock_change_is_flagged():
    def broken(utc: datetime) -> int:
        return athens(utc) + (1 if utc >= datetime(2024, 6, 16, 22) else 0)

    table = table_of(broken)
    (flag,) = table.unexplained
    assert (flag.start, flag.offset_hours) == (date(2024, 6, 17), 4)
    # the same change listed as a reported broker change is explained
    reported = SETTINGS | {"clock_reported_changes": ["2024-06-16"]}
    again = clock.measure(server_bars(date(2023, 1, 2), date(2025, 6, 30), broken), reported)
    assert again.unexplained == [] and "reported" in {p.change for p in again.periods}


def test_one_late_reopen_is_outvoted():
    """Christmas-like: on one day the market reopens an hour late."""
    bars = server_bars(date(2024, 4, 1), date(2024, 6, 28), athens)
    late = (datetime(2024, 5, 8, 22) - clock.EPOCH).total_seconds() // 60 + 180  # the reopen
    bars = array("q", (m for m in bars if not late <= m < late + 60))  # reopens an hour late
    table = clock.measure(bars, SETTINGS)
    assert [p.offset_hours for p in table.periods] == [3]
    assert table.periods[0].days_agreeing == table.periods[0].days_used - 1


def test_weeks_without_evidence_take_the_offset_of_the_week_before():
    bare = lambda d: date(2024, 5, 6) <= d <= date(2024, 5, 17)  # noqa: E731
    table = table_of(athens, skip=bare)
    summer = [p for p in table.periods if p.offset_hours == 3 and p.start == date(2024, 4, 1)]
    (period,) = summer
    assert period.weeks - period.weeks_measured == 2 and table.unexplained == []


def test_no_evidence_gives_no_table():
    assert clock.measure(array("q", [100, 101, 102]), SETTINGS).periods == []
    assert clock.measure(array("q"), SETTINGS).periods == []


def test_times_are_moved_by_their_period_and_the_table_survives_json():
    table = table_of(athens)
    again = clock.ClockTable.from_json(table.to_json())
    assert again == table
    bars = server_bars(date(2024, 3, 25), date(2024, 4, 5), athens)
    expected = array("q", (m - athens(clock.EPOCH + timedelta(minutes=m - 120)) * 60 for m in bars))
    clock.to_utc(bars, table, "Europe/Athens")
    # allow the two-hour guess above to land on the right side of the change
    assert all(a - b in (0, 60, -60) for a, b in zip(bars, expected, strict=True))
    assert list(bars) == sorted(bars)
