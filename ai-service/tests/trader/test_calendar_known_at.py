"""The point-in-time query, the notice-date column and the shipped calendar's own checks."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.trader.news import CalendarError, load_calendar, read_calendar
from app.trader.news.calendar import COLUMNS, COLUMNS_V1, DEFAULT_DIR
from tests.trader.test_calendar import make, row

NEW_YORK, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
FIRST = "us_calendar_2025-10_2026-12_v2026.12.18-1"
NEWEST = "us_calendar_2021-06_2026-12_v2026.12.18-2"


def utc(day: str, clock: str) -> datetime:
    local = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=NEW_YORK)
    return local.astimezone(UTC).replace(tzinfo=None)


# --- the notice column in the loader --------------------------------------------------------------


def test_the_first_format_without_the_notice_column_is_read(tmp_path):
    path = tmp_path / "cal_2026.1-1.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        out = csv.DictWriter(file, COLUMNS_V1, extrasaction="ignore")
        out.writeheader()
        out.writerow(row("E1"))
    manifest = {
        "calendar_version": "2026.1-1", "coverage_from": "2026-03-01", "coverage_to": "2026-12-31",
        "row_count": 1, "checksum_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }  # fmt: skip
    manifest_path = tmp_path / "cal_2026.1-1.manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert len(read_calendar(path, manifest_path).events) == 1


def test_other_columns_still_fail(tmp_path):
    path = tmp_path / "cal.csv"
    path.write_text("event_id,event_code\r\nE1,US_NFP\r\n", encoding="utf-8")
    manifest_path = tmp_path / "cal.manifest.json"
    manifest = {
        "calendar_version": "1", "coverage_from": "2026-03-01", "coverage_to": "2026-12-31",
        "row_count": 1, "checksum_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }  # fmt: skip
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CalendarError, match="columns"):
        read_calendar(path, manifest_path)


@pytest.mark.parametrize(
    "extra, message",
    [
        ({"notice_date_local": "2026-02-20"}, "a notice date on a row that never changed"),
        ({"status": "rescheduled", "original_date_local": "2026-02-27", "notice_date_local": "x"},
         "the notice date is not a date"),
        ({"status": "rescheduled", "original_date_local": "2026-02-27",
          "notice_date_local": "2026-03-03"}, "the notice date is after the event"),
    ],
)  # fmt: skip
def test_bad_notice_dates_fail(tmp_path, extra, message):
    with pytest.raises(CalendarError, match=message):
        make(tmp_path, [row("E1", **extra)])


# --- known_at on made-up rows --------------------------------------------------------------------


def moved(**extra):
    base = {
        "status": "rescheduled", "original_date_local": "2026-03-09",
        "notice_date_local": "2026-02-20",
    }  # fmt: skip
    return row("E1", **(base | extra))


def test_a_rescheduled_event_moves_at_its_notice_date(tmp_path):
    calendar = make(tmp_path, [moved()])
    new, original = datetime(2026, 3, 2, 13, 30), utc("2026-03-09", "08:30")
    before = datetime(2026, 2, 19, 23, 59)  # still 19 February in New York (18:59)
    assert [e.time_utc for e in calendar.known_at(before)] == [original]
    start_of_notice = utc("2026-02-20", "00:00")
    assert [e.time_utc for e in calendar.known_at(start_of_notice - timedelta(seconds=1))] == [
        original
    ]
    assert [e.time_utc for e in calendar.known_at(start_of_notice)] == [new]
    assert [e.time_utc for e in calendar.known_at(datetime(2026, 6, 1))] == [new]
    # the final events, which M08 uses, are the new one only
    assert [e.time_utc for e in calendar.events] == [new]


def test_the_notice_lag_is_a_stricter_reading(tmp_path):
    calendar = make(tmp_path, [moved()])
    on_notice_day = datetime(2026, 2, 20, 12)
    assert [e.time_utc for e in calendar.known_at(on_notice_day)] == [datetime(2026, 3, 2, 13, 30)]
    strict = calendar.known_at(on_notice_day, notice_lag_days=1)
    assert [e.time_utc for e in strict] == [utc("2026-03-09", "08:30")]


def test_a_cancelled_event_disappears_at_its_notice_date(tmp_path):
    cancelled = row(
        "E1",
        code="US_NFP",
        status="cancelled",
        original="2026-03-06",
        notice_date_local="2026-03-01",
    )
    usual = row("E2", day="2026-04-03", utc="2026-04-03T12:30:00Z")
    calendar = make(tmp_path, [cancelled, usual])
    assert calendar.cancelled == 1
    original = utc("2026-03-06", "08:30")  # the usual time of the code
    assert original in [e.time_utc for e in calendar.known_at(utc("2026-02-28", "12:00"))]
    assert original not in [e.time_utc for e in calendar.known_at(utc("2026-03-01", "00:00"))]


def test_without_a_notice_date_a_missed_event_shows_nothing_until_its_new_time(tmp_path):
    later = moved(notice_date_local="", day="2026-03-23", utc="2026-03-23T12:30:00Z")
    calendar = make(tmp_path, [later])
    original, new = utc("2026-03-09", "08:30"), utc("2026-03-23", "08:30")
    assert [e.time_utc for e in calendar.known_at(datetime(2026, 1, 1))] == [original]
    assert [e.time_utc for e in calendar.known_at(original - timedelta(seconds=1))] == [original]
    assert calendar.known_at(original) == []  # due, and nothing came
    assert calendar.known_at(new - timedelta(seconds=1)) == []
    assert [e.time_utc for e in calendar.known_at(new)] == [new]


def test_a_cancelled_event_without_a_notice_date_is_gone_when_it_was_due(tmp_path):
    cancelled = row("E1", status="cancelled", original="2026-03-06")
    calendar = make(tmp_path, [cancelled, row("E2", day="2026-04-03", utc="2026-04-03T12:30:00Z")])
    due = utc("2026-03-06", "08:30")
    assert due in [e.time_utc for e in calendar.known_at(due - timedelta(seconds=1))]
    assert due not in [e.time_utc for e in calendar.known_at(due)]


def test_two_originals_become_one_event(tmp_path):
    both = moved(original_date_local="2026-02-26;2026-03-19", notice_date_local="2026-02-10")
    calendar = make(tmp_path, [both])
    before = calendar.known_at(utc("2026-02-09", "12:00"))
    assert [e.time_utc for e in before] == [utc("2026-02-26", "08:30"), utc("2026-03-19", "08:30")]
    assert len(calendar.known_at(utc("2026-02-10", "12:00"))) == 1


def test_start_and_end_keep_the_events_between_them(tmp_path):
    a, b = (
        row("E1"),
        row("E2", day="2026-07-02", utc="2026-07-02T12:30:00Z", reference_period="2026-06"),
    )
    calendar = make(tmp_path, [a, b])
    moment = datetime(2026, 12, 1)
    assert [e.event_id for e in calendar.known_at(moment)] == ["E1", "E2"]
    assert [e.event_id for e in calendar.known_at(moment, start=datetime(2026, 5, 1))] == ["E2"]
    assert [e.event_id for e in calendar.known_at(moment, end=datetime(2026, 5, 1))] == ["E1"]
    exactly = datetime(2026, 3, 2, 13, 30)  # both ends are included
    assert [e.event_id for e in calendar.known_at(moment, start=exactly, end=exactly)] == ["E1"]


def test_the_estimated_time_note_is_exposed(tmp_path):
    calendar = make(
        tmp_path,
        [
            row("E1", note="ESTIMATED TIME: the usual one"),
            row("E2", day="2026-04-03", utc="2026-04-03T12:30:00Z", reference_period="2026-03"),
        ],
    )
    assert [e.time_estimated for e in calendar.events] == [True, False]


# --- known_at on the 2025 shutdown rows of the shipped calendar -------------------------------


@pytest.fixture(scope="module")
def shipped():
    return load_calendar()


def times(calendar, code, moment, reference=None):
    return [
        e.time_utc
        for e in calendar.known_at(moment)
        if e.code == code and (reference is None or e.reference_period == reference)
    ]


def test_the_september_2025_cpi_moved_on_its_notice(shipped):  # E0001, notice 2025-10-10
    original, new = utc("2025-10-15", "08:30"), utc("2025-10-24", "08:30")
    assert times(shipped, "US_CPI", utc("2025-10-09", "12:00"), "2025-09") == [original]
    assert times(shipped, "US_CPI", utc("2025-10-10", "12:00"), "2025-09") == [new]


def test_the_third_quarter_gdp_was_cancelled_then_replaced(shipped):  # E0004, E0013
    original, replacement = utc("2025-10-30", "08:30"), utc("2025-12-23", "08:30")
    code, ref = "US_GDP_ADV", "2025-Q3"
    assert times(shipped, code, utc("2025-10-20", "12:00"), ref) == [original]  # once, not twice
    assert times(shipped, code, utc("2025-11-23", "12:00"), ref) == [original]
    assert times(shipped, code, utc("2025-11-24", "12:00"), ref) == []  # cancelled
    assert times(shipped, code, utc("2025-12-09", "12:00"), ref) == []
    assert times(shipped, code, utc("2025-12-10", "12:00"), ref) == [replacement]


def test_the_combined_october_november_pce_shows_two_originals_first(shipped):  # E0016
    code, ref = "US_PCE", "2025-10/2025-11"
    early = times(shipped, code, utc("2026-01-06", "12:00"), ref)
    assert early == [utc("2025-11-26", "10:00"), utc("2025-12-19", "10:00")]
    assert times(shipped, code, utc("2026-01-07", "12:00"), ref) == [utc("2026-01-22", "10:00")]


def test_the_september_pce_moved_on_the_24th_of_november(shipped):  # E0008
    code, ref = "US_PCE", "2025-09"
    assert times(shipped, code, utc("2025-11-23", "12:00"), ref) == [utc("2025-10-31", "10:00")]
    assert times(shipped, code, utc("2025-11-24", "12:00"), ref) == [utc("2025-12-05", "10:00")]


def test_the_september_payrolls_have_no_notice_date_so_nothing_is_shown_while_missed(
    shipped,
):  # E0007
    code, ref = "US_NFP", "2025-09"
    assert times(shipped, code, utc("2025-10-02", "12:00"), ref) == [utc("2025-10-03", "08:30")]
    assert times(shipped, code, utc("2025-10-03", "12:30"), ref) == []
    assert times(shipped, code, utc("2025-11-19", "12:00"), ref) == []
    assert times(shipped, code, utc("2025-11-20", "13:30"), ref) == [utc("2025-11-20", "08:30")]


def test_the_cancelled_october_payrolls_vanish_when_due(shipped):  # E0005
    code, ref = "US_NFP", "2025-10"
    due = utc("2025-11-07", "08:30")
    assert times(shipped, code, due - timedelta(seconds=1), ref) == [due]
    assert times(shipped, code, due, ref) == []


def test_the_final_events_still_ignore_all_of_it(shipped):
    final = {e.event_id: e for e in shipped.events}
    assert final["E0001"].time_utc == utc("2025-10-24", "08:30") and "E0004" not in final


# --- the shipped calendar's own checks -----------------------------------------------------------


def shipped_rows(stem=NEWEST):
    with (DEFAULT_DIR / f"{stem}.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def manifest_of(stem=NEWEST):
    return json.loads((DEFAULT_DIR / f"{stem}.manifest.json").read_text(encoding="utf-8"))


def test_the_checksum_row_count_and_columns_agree_with_the_manifest():
    manifest = manifest_of()
    raw = (DEFAULT_DIR / f"{NEWEST}.csv").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == manifest["checksum_sha256"]
    assert raw.count(b"\r\n") == manifest["row_count"] + 1 and b"\n" not in raw.replace(
        b"\r\n", b""
    )
    assert len(shipped_rows()) == manifest["row_count"]
    with (DEFAULT_DIR / f"{NEWEST}.csv").open(encoding="utf-8", newline="") as file:
        assert csv.DictReader(file).fieldnames == COLUMNS
    assert manifest["importance_included"] == ["High", "Medium"]
    assert manifest["calendar_version"] == "2026.12.18-2"
    for key in ("sources", "change_log", "known_gaps", "built_at"):
        assert manifest[key]
    assert all(s["retrieved_on"] and s["terms"] and s["urls"] for s in manifest["sources"])


def test_every_time_is_its_local_time_converted_with_the_new_york_rules():
    for r in shipped_rows():
        assert r["time_zone"] == "America/New_York"
        if r["status"] == "cancelled":
            assert not (r["date_local"] or r["time_local"] or r["datetime_utc"]), r["event_id"]
            continue
        local = datetime.fromisoformat(f"{r['date_local']}T{r['time_local']}").replace(
            tzinfo=NEW_YORK
        )
        expected = local.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert r["datetime_utc"] == expected, r["event_id"]


# (event, reference) pairs that two rows share on purpose: version 1 lists the cancelled
# advance estimate of the third quarter of 2025 and the initial estimate that replaced it.
SHARED_REFERENCES = {("US_GDP_ADV", "2025-Q3")}


def test_no_event_and_reference_period_is_listed_twice_except_the_documented_pair():
    seen = Counter((r["event_code"], r["reference_period"]) for r in shipped_rows())
    assert {key for key, count in seen.items() if count > 1} == SHARED_REFERENCES
    pair = [
        r for r in shipped_rows() if (r["event_code"], r["reference_period"]) in SHARED_REFERENCES
    ]
    assert sorted(r["status"] for r in pair) == ["cancelled", "rescheduled"]


def test_the_original_rows_are_unchanged_in_every_original_column():
    first = {r["event_id"]: r for r in shipped_rows(FIRST)}
    now = {r["event_id"]: r for r in shipped_rows()}
    assert len(first) == 70 and set(first) <= set(now)
    for ident, old in first.items():
        assert {c: now[ident][c] for c in COLUMNS_V1} == old, ident
    # only the notice column differs, and only where a dated notice exists
    filled = {i for i in first if now[i]["notice_date_local"]}
    assert filled == {
        "E0001",
        "E0004",
        "E0008",
        "E0013",
        "E0016",
        "E0021",
        "E0022",
        "E0025",
        "E0029",
    }


def year_of(r):
    day = r["date_local"] if r["status"] == "scheduled" else r["original_date_local"].split(";")[0]
    return int(day[:4])


def releases_per_year(code):
    """Distinct events a year, each by the year it was first scheduled for."""
    groups = defaultdict(list)
    for r in shipped_rows():
        if r["event_code"] == code:
            groups[r["reference_period"]].append(r)
    years = Counter()
    for rows in groups.values():
        first = min(rows, key=lambda r: r["original_date_local"] or r["date_local"])
        years[year_of(first)] += max(len(first["original_date_local"].split(";")), 1)
    return years


# the year's expected number of releases, and the documented reason for every difference from it
FULL = {y: 12 for y in range(2022, 2027)}
EXPECTED = {
    "US_NFP": FULL | {2021: 7},
    "US_CPI": FULL | {2021: 7},
    "US_PPI": FULL | {2021: 7},
    "US_JOLTS": FULL | {2021: 7},
    "US_PCE": FULL | {2021: 7},
    "US_RETAIL_SALES": FULL | {2021: 7, 2025: 11, 2026: 13},  # 2025-26: see the gaps test
    "US_GDP_ADV": {2021: 2, 2022: 4, 2023: 4, 2024: 4, 2025: 4, 2026: 4},
    "US_GDP_2ND": {2021: 2, 2022: 4, 2023: 4, 2024: 4, 2025: 3, 2026: 4},
    # 2025: the second estimate of the third quarter was replaced by the initial estimate
    "US_GDP_3RD": {2021: 3, 2022: 4, 2023: 4, 2024: 4, 2025: 4, 2026: 4},
    "US_FOMC_STATEMENT": {2021: 5, 2022: 8, 2023: 8, 2024: 8, 2025: 8, 2026: 8},
    "US_FOMC_PRESSER": {2021: 5, 2022: 8, 2023: 8, 2024: 8, 2025: 8, 2026: 8},
    "US_FOMC_MINUTES": {2021: 4, 2022: 8, 2023: 8, 2024: 8, 2025: 9, 2026: 8},
}  # fmt: skip


@pytest.mark.parametrize("code", sorted(EXPECTED))
def test_each_year_has_the_expected_number_of_releases(code):
    assert dict(sorted(releases_per_year(code).items())) == EXPECTED[code], code


def test_every_shortfall_is_a_recorded_cancellation_or_a_documented_gap():
    cancelled = Counter(r["event_code"] for r in shipped_rows() if r["status"] == "cancelled")
    assert cancelled == {"US_GDP_ADV": 1, "US_NFP": 1, "US_CPI": 1, "US_JOLTS": 1, "US_PPI": 1}
    gaps = " ".join(manifest_of()["known_gaps"])
    assert "2025-Q3" in gaps and "second estimate" in gaps  # the one release with no row at all
    # retail sales: the originals of the moved releases are not stated, so 2025 and 2026 count by
    # the dates shown (two moved from 2025 to 2025's end and one into 2026)
    assert "Retail sales" in gaps and "original dates are not stated" in gaps


def test_weekly_claims_are_one_a_week_but_for_the_documented_gap():
    rows = [r for r in shipped_rows() if r["event_code"] == "US_JOBLESS_CLAIMS"]
    days = sorted(date.fromisoformat(r["date_local"]) for r in rows)
    assert len({r["reference_period"] for r in rows}) == len(rows)
    assert all(date.fromisoformat(r["reference_period"]).weekday() == 5 for r in rows)
    weeks = [b - a for a, b in zip(days, days[1:], strict=False)]
    assert all(timedelta(days=5) <= w <= timedelta(days=9) for w in weeks if w < timedelta(days=20))
    missed = [(a, b) for a, b in zip(days, days[1:], strict=False) if b - a > timedelta(days=9)]
    assert missed == [(date(2025, 9, 25), date(2025, 11, 20))]
    per_year = Counter(d.year for d in days)
    assert per_year[2021] == 31 and per_year[2022] == per_year[2023] == per_year[2024] == 52
    assert per_year[2025] == 46 and per_year[2026] == 52
    assert "2025-10-02" in " ".join(manifest_of()["known_gaps"])


HIGH_TIMES = {
    "US_NFP": {"08:30"}, "US_CPI": {"08:30"}, "US_GDP_ADV": {"08:30"}, "US_PCE": {"08:30", "10:00"},
    "US_FOMC_STATEMENT": {"14:00"}, "US_FOMC_PRESSER": {"14:30"},
}  # fmt: skip
PCE_AT_TEN = {"2021-11-24", "2024-11-27", "2025-04-30", "2025-12-05", "2026-01-22"}


def test_high_events_are_at_the_times_their_sources_state():
    for r in shipped_rows():
        if r["importance"] != "High" or r["status"] == "cancelled":
            continue
        assert r["time_local"] in HIGH_TIMES[r["event_code"]], r["event_id"]
        if r["event_code"] == "US_PCE":
            assert (r["time_local"] == "10:00") == (r["date_local"] in PCE_AT_TEN), r["event_id"]


def test_a_changed_row_has_a_notice_on_or_before_its_new_date_or_a_documented_reason():
    unknown = set(manifest_of()["notice_date_local"]["unknown"]["event_ids"])
    assert manifest_of()["notice_date_local"]["unknown"]["reason"]
    for r in shipped_rows():
        if r["status"] == "scheduled":
            assert not r["notice_date_local"], r["event_id"]
            continue
        if r["notice_date_local"]:
            assert r["event_id"] not in unknown
            if r["date_local"]:
                assert r["notice_date_local"] <= r["date_local"], r["event_id"]
            assert r["original_date_local"], r["event_id"]
        else:
            assert r["event_id"] in unknown, r["event_id"]
    assert unknown == {
        r["event_id"]
        for r in shipped_rows()
        if r["status"] != "scheduled" and not r["notice_date_local"]
    }


def test_estimated_times_are_flagged_and_counted():
    flagged = [r for r in shipped_rows() if r["note"].startswith("ESTIMATED TIME")]
    manifest = manifest_of()["estimated_times"]
    assert len(flagged) == manifest["rows"]
    assert Counter(r["event_code"] for r in flagged) == manifest["by_code"]
    calendar = load_calendar(version="2026.12.18-2")
    assert sum(e.time_estimated for e in calendar.events) == len(flagged)
    # claims and press conferences are estimated, a High event with a stated time never is
    assert {r["event_code"] for r in flagged} == {
        "US_JOBLESS_CLAIMS",
        "US_FOMC_PRESSER",
        "US_FOMC_MINUTES",
    }


def test_sources_are_official_us_government_publishers():
    allowed = ("bls.gov", "federalreserve.gov", "bea.gov", "census.gov", "doleta.gov", "dol.gov")
    for r in shipped_rows():
        host = r["source_url"].split("/")[2]
        assert host.endswith(allowed), (r["event_id"], r["source_url"])
        assert r["retrieved_on"] == "2026-12-18"
    assert {r["publisher"] for r in shipped_rows()} == {
        "BLS", "Federal Reserve Board", "BEA", "Census Bureau", "DOL",
    }  # fmt: skip
