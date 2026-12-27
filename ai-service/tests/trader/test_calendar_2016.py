"""Calendar v2026.12.22-1 (step E2b): the six High events back to 2016-01-19, from the official
publishers only, in front of the unchanged rows of v2026.12.18-2."""

import csv
import hashlib
import json
from collections import Counter
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.trader.news import load_calendar
from app.trader.news.calendar import COLUMNS, DEFAULT_DIR

NEW_YORK, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
STEM = "us_calendar_2016-01_2026-12_v2026.12.22-1"
OLDER = {  # the two earlier versions, unchanged
    "us_calendar_2025-10_2026-12_v2026.12.18-1": None,
    "us_calendar_2021-06_2026-12_v2026.12.18-2": None,
}
HIGH = ("US_NFP", "US_CPI", "US_FOMC_STATEMENT", "US_FOMC_PRESSER", "US_GDP_ADV", "US_PCE")
OFFICIAL = ("www.bls.gov", "www.federalreserve.gov", "www.bea.gov")


def rows(stem=STEM):
    with (DEFAULT_DIR / f"{stem}.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def manifest(stem=STEM):
    return json.loads((DEFAULT_DIR / f"{stem}.manifest.json").read_text(encoding="utf-8"))


NEW = [r for r in rows() if r["event_id"] >= "E2001"]
BY_ID = {r["event_id"]: r for r in rows()}


def utc(day: str, clock: str) -> datetime:
    local = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=NEW_YORK)
    return local.astimezone(UTC).replace(tzinfo=None)


def find(code, day=None, reference=None):
    found = [
        r
        for r in NEW
        if r["event_code"] == code
        and (day is None or r["date_local"] == day)
        and (reference is None or r["reference_period"] == reference)
    ]
    assert len(found) == 1, (code, day, reference, found)
    return found[0]


# --- the files --------------------------------------------------------------------------------


def test_it_is_the_default_version_and_loads():
    calendar = load_calendar()
    assert calendar.version == "2026.12.22-1"
    assert (calendar.coverage_from, calendar.coverage_to) == (date(2016, 1, 19), date(2026, 12, 31))
    assert len(calendar.events) == 1170 and calendar.cancelled == 7


def test_checksum_row_count_and_columns_agree_with_the_manifest():
    raw = (DEFAULT_DIR / f"{STEM}.csv").read_bytes()
    found = manifest()
    assert hashlib.sha256(raw).hexdigest() == found["checksum_sha256"]
    assert raw.count(b"\r\n") == found["row_count"] + 1 == 1178
    assert b"\n" not in raw.replace(b"\r\n", b"")
    with (DEFAULT_DIR / f"{STEM}.csv").open(encoding="utf-8", newline="") as file:
        assert csv.DictReader(file).fieldnames == COLUMNS


def test_the_rows_of_the_second_version_follow_byte_for_byte():
    new = (DEFAULT_DIR / f"{STEM}.csv").read_bytes()
    old = (DEFAULT_DIR / "us_calendar_2021-06_2026-12_v2026.12.18-2.csv").read_bytes()
    assert new.endswith(old.partition(b"\r\n")[2])
    assert len(NEW) == 289 and len(rows()) == 289 + len(
        rows("us_calendar_2021-06_2026-12_v2026.12.18-2")
    )


@pytest.mark.parametrize("stem", sorted(OLDER))
def test_the_earlier_versions_still_match_their_own_manifests(stem):
    raw = (DEFAULT_DIR / f"{stem}.csv").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == manifest(stem)["checksum_sha256"]
    assert load_calendar(version=manifest(stem)["calendar_version"]).events


# --- no duplicates, coverage, conversion -------------------------------------------------------


def test_no_duplicates():
    everything = rows()
    assert len({r["event_id"] for r in everything}) == len(everything)
    timed = [(r["event_code"], r["datetime_utc"]) for r in everything if r["datetime_utc"]]
    assert len(set(timed)) == len(timed)
    pairs = Counter((r["event_code"], r["reference_period"]) for r in NEW)
    assert max(pairs.values()) == 1  # one row per event in the new period


def test_coverage_starts_on_the_19th_of_january_2016_for_every_high_event():
    calendar = load_calendar()
    assert calendar.covers(datetime(2016, 1, 19, 0, 0)) and not calendar.covers(
        datetime(2016, 1, 18)
    )
    assert min(e.time_utc for e in calendar.events).date() >= date(2016, 1, 19)
    for code in HIGH:
        first = min(e.time_utc for e in calendar.events if e.code == code)
        assert first.year == 2016, code
    # Medium events still begin where version 2 began (documented in importance_coverage)
    medium = [e for e in calendar.events if e.importance == "Medium"]
    assert min(e.time_utc for e in medium).date() >= date(2021, 6, 1)
    assert "2021-06-01" in manifest()["importance_coverage"]["Medium"]
    assert all(r["importance"] == "High" for r in NEW)
    last = max(date.fromisoformat(r["date_local"] or r["original_date_local"]) for r in NEW)
    assert last <= date(2021, 5, 31)


def test_every_new_time_is_its_new_york_time_converted():
    for r in NEW:
        assert r["time_zone"] == "America/New_York"
        if r["status"] == "cancelled":
            assert not (r["date_local"] or r["time_local"] or r["datetime_utc"])
            continue
        expected = utc(r["date_local"], r["time_local"]).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert r["datetime_utc"] == expected, r["event_id"]


@pytest.mark.parametrize(
    "code, day, expected_utc",
    [
        ("US_NFP", "2016-03-04", "2016-03-04T13:30:00Z"),  # EST, nine days before DST starts
        ("US_CPI", "2016-03-16", "2016-03-16T12:30:00Z"),  # EDT, three days after (13 March)
        ("US_NFP", "2016-11-04", "2016-11-04T12:30:00Z"),  # EDT, two days before DST ends
        ("US_CPI", "2016-11-17", "2016-11-17T13:30:00Z"),  # EST, after 6 November
        ("US_FOMC_STATEMENT", "2016-11-02", "2016-11-02T18:00:00Z"),
        ("US_FOMC_STATEMENT", "2016-12-14", "2016-12-14T19:00:00Z"),
        ("US_NFP", "2020-03-06", "2020-03-06T13:30:00Z"),  # the Friday before 8 March 2020
        ("US_CPI", "2020-03-11", "2020-03-11T12:30:00Z"),  # the Wednesday after
    ],
)
def test_the_conversion_across_daylight_saving_changes(code, day, expected_utc):
    assert find(code, day)["datetime_utc"] == expected_utc


# --- hand-picked events, each checked against its official release page -------------------------


def test_the_january_2016_employment_situation():
    # https://www.bls.gov/news.release/archives/empsit_02052016.htm: "8:30 a.m. (EST) Friday,
    # February 5, 2016"
    r = find("US_NFP", reference="2016-01")
    assert (r["date_local"], r["time_local"], r["status"]) == ("2016-02-05", "08:30", "scheduled")
    assert r["source_url"].endswith("/news.release/archives/empsit_02052016.htm")


def test_the_december_2016_cpi():
    # https://www.bls.gov/news.release/archives/cpi_01182017.htm: "8:30 a.m. (EST) January 18, 2017"
    r = find("US_CPI", reference="2016-12")
    assert (r["date_local"], r["time_local"]) == ("2017-01-18", "08:30")


def test_the_december_2016_fomc_statement_and_press_conference():
    # monetary20161214a.htm: "For release at 2:00 p.m. EST"; fomcpresconf20161214.htm exists
    statement = find("US_FOMC_STATEMENT", "2016-12-14")
    assert statement["time_local"] == "14:00" and "2:00 p.m. EST" in statement["note"]
    presser = find("US_FOMC_PRESSER", "2016-12-14")
    assert presser["time_local"] == "14:30" and presser["note"].startswith("ESTIMATED TIME")


def test_press_conferences_before_2019_only_where_they_took_place():
    held = {
        r["date_local"] for r in NEW if r["event_code"] == "US_FOMC_PRESSER" and r["date_local"]
    }
    meetings = {r["date_local"] for r in NEW if r["event_code"] == "US_FOMC_STATEMENT"}
    before_2019 = sorted(d for d in held if d < "2019")
    assert [d[5:7] for d in before_2019] == ["03", "06", "09", "12"] * 3
    assert {d for d in meetings if d >= "2019"} == {d for d in held if d >= "2019"}
    assert "2016-01-27" in meetings and "2016-01-27" not in held


def test_the_delayed_fourth_quarter_2018_gdp():
    # BEA blog 2019-02-06: the initial estimate on Feb. 28 at 8:30 a.m. takes the place of the
    # advance estimate originally set for Jan. 30; the release's embargo line: 8:30 A.M. EST,
    # February 28, 2019
    r = find("US_GDP_ADV", reference="2018-Q4")
    assert (r["status"], r["date_local"], r["time_local"]) == ("rescheduled", "2019-02-28", "08:30")
    assert (r["original_date_local"], r["notice_date_local"]) == ("2019-01-30", "2019-02-06")
    assert "bea.gov/news/blog/2019-02-06" in r["source_url"]


def test_the_shutdown_personal_income_reports():
    december = find("US_PCE", reference="2018-12")
    assert (december["date_local"], december["original_date_local"]) == ("2019-03-01", "2019-01-31")
    assert december["notice_date_local"] == "2019-02-06"
    january = find("US_PCE", reference="2019-01")
    assert (january["date_local"], january["original_date_local"]) == ("2019-03-29", "2019-03-01")
    assert january["notice_date_local"] == "2019-02-28"
    assert not [r for r in NEW if (r["event_code"], r["reference_period"]) == ("US_PCE", "2019-02")]
    assert any("February 2019" in gap for gap in manifest()["known_gaps"])


def test_personal_income_at_ten_where_the_release_says_so():
    # e.g. personal-income-and-outlays-january-2016: "EMBARGOED UNTIL RELEASE AT 10:00 A.M. EST,
    # Friday, February 26, 2016"
    ten = sorted(
        r["date_local"] for r in NEW if r["event_code"] == "US_PCE" and r["time_local"] == "10:00"
    )
    assert ten == [
        "2016-02-26",
        "2016-12-22",
        "2018-12-21",
        "2019-11-27",
        "2019-12-20",
        "2020-11-25",
    ]
    times = {
        r["time_local"] for r in NEW if r["status"] != "cancelled" and r["event_code"] != "US_PCE"
    }
    assert times == {"08:30", "14:00", "14:30"}


# --- what is left out, and the sources ----------------------------------------------------------


def test_the_cancelled_march_2020_meeting_and_the_unscheduled_actions():
    cancelled = [r for r in NEW if r["status"] == "cancelled"]
    assert sorted(r["event_code"] for r in cancelled) == ["US_FOMC_PRESSER", "US_FOMC_STATEMENT"]
    assert {r["original_date_local"] for r in cancelled} == {"2020-03-18"}
    fed_days = {r["date_local"] for r in NEW if r["publisher"] == "Federal Reserve Board"}
    for day in ("2019-10-04", "2019-10-11", "2020-03-03", "2020-03-15", "2020-03-23"):
        assert day not in fed_days
    listed = " ".join(e["date"] for e in manifest()["excluded_unscheduled_fomc"])
    assert all(d in listed for d in ("2019-10-04", "2020-03-02", "2020-03-15", "2020-08-27"))


def test_events_per_year_by_series():
    counts = manifest()["rows_2016_2021"]["events_by_code_and_year"]
    found = Counter(
        (r["event_code"], (r["date_local"] or r["original_date_local"])[:4])
        for r in NEW
        if r["status"] != "cancelled"
    )
    assert {f"{c}|{y}": n for (c, y), n in found.items()} == {
        f"{c}|{y}": n for c, years in counts.items() for y, n in years.items()
    }
    full = {str(y): 12 for y in range(2016, 2021)}
    assert counts["US_CPI"] == full | {"2021": 5}
    assert counts["US_NFP"] == full | {"2016": 11, "2021": 5}  # January 2016's came on the 8th
    assert counts["US_PCE"] == full | {"2019": 11, "2021": 5}  # February 2019: documented gap
    assert counts["US_GDP_ADV"] == {str(y): 4 for y in range(2016, 2021)} | {"2021": 2}
    eight = {str(y): 8 for y in range(2016, 2020)}
    assert counts["US_FOMC_STATEMENT"] == eight | {"2020": 7, "2021": 3}  # March 2020 cancelled
    assert counts["US_FOMC_PRESSER"] == {"2016": 4, "2017": 4, "2018": 4, "2019": 8, "2020": 7,
                                         "2021": 3}  # fmt: skip


def test_sources_are_the_official_publishers_with_one_url_per_series_and_year():
    for r in NEW:
        assert r["source_url"].split("/")[2] in OFFICIAL, r["event_id"]
        assert r["retrieved_on"] == "2026-12-22"
    by_code = manifest()["sources_2016_2021"]["by_code_and_year"]
    assert set(by_code) == set(HIGH)
    assert all(set(years) == {str(y) for y in range(2016, 2022)} for years in by_code.values())


def test_only_press_conference_times_are_estimated_in_the_new_rows():
    estimated = {r["event_code"] for r in NEW if r["note"].startswith("ESTIMATED TIME")}
    assert estimated == {"US_FOMC_PRESSER"}
    found = manifest()["estimated_times"]
    everything = [r for r in rows() if r["note"].startswith("ESTIMATED TIME")]
    assert found["rows"] == len(everything)
    assert Counter(r["event_code"] for r in everything) == found["by_code"]
