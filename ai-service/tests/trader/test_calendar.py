"""The economic calendar loader and rule M08, on made-up calendars (plus the shipped file)."""

import csv
import hashlib
import json
from datetime import date, datetime, timedelta

import pytest

from app.trader.ledger import build_ledger
from app.trader.market import OffsetPeriod
from app.trader.news import Calendar, CalendarError, load_calendar, read_calendar
from app.trader.news.calendar import COLUMNS
from app.trader.rules import evaluate_rules
from tests.trader.synthetic import CONFIG, START, T, hits, report, statuses


def row(ident, code="US_NFP", day="2026-03-02", clock="08:30", utc="2026-03-02T13:30:00Z",
        status="scheduled", original="", **extra):  # fmt: skip
    cancelled = status == "cancelled"
    values = {
        "event_id": ident, "event_code": code, "event_name": f"{code} name", "publisher": "BLS",
        "reference_period": "2026-02", "date_local": "" if cancelled else day,
        "time_local": "" if cancelled else clock, "time_zone": "America/New_York",
        "datetime_utc": "" if cancelled else utc, "importance": "High", "status": status,
        "original_date_local": original, "source_url": "https://example.test",
        "retrieved_on": "2026-12-18", "note": "",
    }  # fmt: skip
    return values | extra


def write(folder, rows, *, version="2026.1-1", first="2026-03-01", last="2026-12-31", **manifest):
    path = folder / f"cal_{version}.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        out = csv.DictWriter(file, COLUMNS)
        out.writeheader()
        out.writerows(rows)
    data = {
        "calendar_version": version, "coverage_from": first, "coverage_to": last,
        "importance_included": ["High"], "row_count": len(rows),
        "checksum_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    } | manifest  # fmt: skip
    manifest_path = folder / f"cal_{version}.manifest.json"
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    return path, manifest_path


def make(folder, rows, **kwargs) -> Calendar:
    return read_calendar(*write(folder, rows, **kwargs))


# --- loading ------------------------------------------------------------------------------------


def test_summer_and_winter_are_converted_with_the_new_york_rules(tmp_path):
    summer = row("E2", day="2026-07-02", utc="2026-07-02T12:30:00Z")
    calendar = make(tmp_path, [row("E1"), summer])
    assert [e.time_utc for e in calendar.events] == [
        datetime(2026, 3, 2, 13, 30), datetime(2026, 7, 2, 12, 30),
    ]  # fmt: skip
    assert calendar.version == "2026.1-1"


def test_a_utc_time_that_is_not_the_converted_local_time_fails(tmp_path):
    wrong = row("E1", day="2026-07-02", utc="2026-07-02T13:30:00Z")  # a winter conversion
    with pytest.raises(CalendarError, match="E1: datetime_utc is not its local time converted"):
        make(tmp_path, [wrong])


def test_a_checksum_mismatch_fails(tmp_path):
    csv_path, manifest_path = write(tmp_path, [row("E1")])
    csv_path.write_text(csv_path.read_text() + "\n", encoding="utf-8")
    with pytest.raises(CalendarError, match="checksum"):
        read_calendar(csv_path, manifest_path)


def test_a_row_count_mismatch_fails(tmp_path):
    with pytest.raises(CalendarError, match="the manifest says 5"):
        make(tmp_path, [row("E1")], row_count=5)


def test_duplicates_fail(tmp_path):
    with pytest.raises(CalendarError, match="duplicate event_id"):
        make(tmp_path, [row("E1"), row("E1", code="US_CPI")])
    with pytest.raises(CalendarError, match="same event at the same time"):
        make(tmp_path, [row("E1"), row("E2")])


def test_a_cancelled_row_with_a_time_fails_and_is_never_an_event(tmp_path):
    with pytest.raises(CalendarError, match="cancelled row has a date or time"):
        make(tmp_path, [row("E1", status="cancelled", date_local="2026-03-02")])
    calendar = make(tmp_path, [row("E1", status="cancelled", original="2026-03-03"), row("E2")])
    assert [e.event_id for e in calendar.events] == ["E2"] and calendar.cancelled == 1


def test_an_event_outside_the_stated_coverage_fails(tmp_path):
    with pytest.raises(CalendarError, match="outside the coverage"):
        make(tmp_path, [row("E1")], first="2026-04-01")


def test_a_rescheduled_row_needs_a_different_original_date(tmp_path):
    with pytest.raises(CalendarError, match="without its original date"):
        make(tmp_path, [row("E1", status="rescheduled")])
    with pytest.raises(CalendarError, match="to its original date"):
        make(tmp_path, [row("E1", status="rescheduled", original="2026-03-02")])


def test_the_newest_version_is_loaded_unless_one_is_named(tmp_path):
    write(tmp_path, [row("E1")], version="2026.1-2")
    write(tmp_path, [row("E1")], version="2026.1-10")
    write(tmp_path, [row("E1")], version="2026.1-9")
    assert load_calendar(tmp_path).version == "2026.1-10"
    assert load_calendar(tmp_path, "2026.1-2").version == "2026.1-2"
    with pytest.raises(CalendarError):
        load_calendar(tmp_path, "1999.1-1")


def test_the_first_shipped_calendar_is_still_valid_and_has_no_notice_column():
    calendar = load_calendar(version="2026.12.18-1")
    assert calendar.events and calendar.cancelled == 3
    assert (calendar.coverage_from, calendar.coverage_to) == (date(2025, 10, 1), date(2026, 12, 31))
    assert {e.importance for e in calendar.events} == {"High"}
    assert all(entry.notice is None for entry in calendar.entries)


def test_the_second_shipped_calendar_is_still_valid():
    calendar = load_calendar(version="2026.12.18-2")
    assert calendar.events and calendar.cancelled == 5
    assert (calendar.coverage_from, calendar.coverage_to) == (date(2021, 6, 1), date(2026, 12, 31))
    assert {e.importance for e in calendar.events} == {"High", "Medium"}


# --- M08 ----------------------------------------------------------------------------------------

WINTER = OffsetPeriod(
    "w", date(2026, 1, 1), date(2026, 3, 29), "resolved", 2, 20, 20, 1.0, 3, 0, "high", "B"
)
SUMMER = OffsetPeriod(
    "s", date(2026, 3, 29), date(2026, 10, 25), "resolved", 3, 20, 20, 1.0, 2, 0, "high", "B"
)
UNRESOLVED = OffsetPeriod(
    "u", date(2026, 1, 1), date(2026, 12, 31), "unresolved", None, 5, 1, 0.2, 3, 1, "none", "C"
)


def minutes_to(local: datetime) -> float:
    return (local - START) / timedelta(minutes=1)


def m08(trades, calendar, offsets=(WINTER, SUMMER)):
    parsed = report(trades)
    ledger = build_ledger(parsed, CONFIG)
    ledger.time_offsets = list(offsets)
    return evaluate_rules(parsed, ledger, CONFIG, calendar)


@pytest.fixture
def calendar(tmp_path):
    rows = [
        row("E1"),  # 2026-03-02 08:30 ET = 13:30Z, local report time 15:30 at +2
        row("E2", code="US_CPI", day="2026-07-02", utc="2026-07-02T12:30:00Z"),  # 15:30 at +3
        row(
            "E3",
            code="US_CPI",
            day="2026-03-04",
            utc="2026-03-04T13:30:00Z",
            status="rescheduled",
            original="2026-03-09",
        ),  # fmt: skip
        row("E4", code="US_GDP_ADV", status="cancelled", original="2026-03-11"),
    ]
    return make(tmp_path, rows)


def entry(local: datetime, **kwargs):
    return T(minutes_to(local), minutes_to(local) + 1, **kwargs)


EVENT_LOCAL = datetime(2026, 3, 2, 15, 30)


@pytest.mark.parametrize(
    "seconds, hit",
    [(-300, True), (-301, False), (0, True), (300, True), (301, False)],
)
def test_the_window_includes_both_ends(calendar, seconds, hit):
    result = m08([entry(EVENT_LOCAL + timedelta(seconds=seconds))], calendar)
    found = hits(result, "M08")
    assert bool(found) == hit and statuses(result, "M08") == []
    if hit:
        (one,) = found
        assert one.measured == pytest.approx(seconds / 60)
        assert (one.kind, one.severity.name) == ("context_warning", "MEDIUM")
        assert one.details["event_code"] == "US_NFP"
        assert one.details["event_time_utc"] == datetime(2026, 3, 2, 13, 30)
        assert one.details["calendar_version"] == result.calendar_version == "2026.1-1"


def test_summer_uses_the_summer_offset_and_conversion(calendar):
    assert len(hits(m08([entry(datetime(2026, 7, 2, 15, 30))], calendar), "M08")) == 1
    # the winter wall-clock time is an hour away in summer: no hit
    assert hits(m08([entry(datetime(2026, 7, 2, 14, 30))], calendar), "M08") == []


def test_a_rescheduled_event_hits_on_its_new_date_only(calendar):
    new = m08([entry(datetime(2026, 3, 4, 15, 30))], calendar)
    assert [h.details["event_code"] for h in hits(new, "M08")] == ["US_CPI"]
    old = m08([entry(datetime(2026, 3, 9, 15, 30))], calendar)
    assert hits(old, "M08") == [] and statuses(old, "M08") == []


def test_a_cancelled_event_never_hits(calendar):
    result = m08([entry(datetime(2026, 3, 11, 15, 30))], calendar)  # its original date
    assert hits(result, "M08") == [] and statuses(result, "M08") == []


def test_an_unresolved_offset_is_a_status_not_a_guess(calendar):
    for offsets in ((UNRESOLVED,), ()):
        result = m08([entry(EVENT_LOCAL)], calendar, offsets)
        assert hits(result, "M08") == []
        assert [s.status for s in statuses(result, "M08")] == ["unavailable_offset_unresolved"]


def test_outside_the_coverage_is_a_status(calendar):
    early = m08([entry(datetime(2026, 2, 27, 15, 30))], calendar)  # coverage starts 1 March
    assert [s.status for s in statuses(early, "M08")] == ["unavailable_no_calendar_coverage"]
    nothing = m08([entry(EVENT_LOCAL)], None)
    assert [s.status for s in statuses(nothing, "M08")] == ["unavailable_no_calendar_coverage"]
    assert nothing.calendar_version is None


def test_m08_looks_at_high_events_only(tmp_path):
    medium = row("E1", code="US_PPI", importance="Medium")
    calendar = make(tmp_path, [medium], importance_included=["High", "Medium"])
    assert [e.code for e in calendar.near(datetime(2026, 3, 2, 13, 30), 5)] == ["US_PPI"]
    assert calendar.near(datetime(2026, 3, 2, 13, 30), 5, importance="High") == []
    result = m08([entry(EVENT_LOCAL)], calendar)
    assert hits(result, "M08") == [] and statuses(result, "M08") == []


def test_the_ninth_fomc_minutes_release_of_2025_is_the_december_meeting():
    """Nine releases fall in 2025: the first is the December 2024 meeting's, the ninth 2025's."""
    from app.trader.news import load_calendar

    events = load_calendar().events
    minutes = [e for e in events if e.code == "US_FOMC_MINUTES" and e.time_utc.year == 2025]
    assert len(minutes) == 9
    assert minutes[0].reference_period == "2024-12" and minutes[8].reference_period == "2025-12"
    assert minutes[8].time_utc.isoformat() == "2025-12-30T19:00:00"
