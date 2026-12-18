"""Holiday closures and early closes: the candidate list, the data confirmation, and features."""

import tomllib
from dataclasses import replace
from datetime import date, datetime, timedelta

import numpy as np

from ml.config import HOLIDAYS_PATH
from ml.data import holidays as hol
from ml.features import compute
from ml.labels.series import Series
from tests.ml_support import (
    CONFIG,
    calendar_index,
    flat_table,
    minutes,
    ny_to_utc,
    open_minutes,
    walk_edits,
)

MARKET = CONFIG.market


def names(first=2021, last=2026):
    return {c.day: c.name for c in hol.candidates(first, last)}


def test_the_candidate_dates_follow_the_rules_and_nothing_else():
    found = names()
    assert found[date(2023, 4, 7)] == "Good Friday" and found[date(2024, 3, 29)] == "Good Friday"
    assert found[date(2025, 4, 18)] == "Good Friday" and found[date(2021, 4, 2)] == "Good Friday"
    assert found[date(2023, 11, 23)] == "Thanksgiving"
    assert found[date(2023, 11, 24)] == "Day after Thanksgiving"
    assert found[date(2024, 1, 15)] == "Martin Luther King Jr. Day"
    assert found[date(2024, 2, 19)] == "Presidents' Day"
    assert found[date(2024, 5, 27)] == "Memorial Day" and found[date(2024, 9, 2)] == "Labor Day"
    # a fixed holiday on a weekend: the observed weekday, as well as the date itself
    assert found[date(2022, 12, 26)] == "Christmas Day (observed)"  # Sunday 25th
    assert found[date(2022, 12, 23)] == "Christmas Eve (observed)"  # Saturday 24th
    assert found[date(2022, 6, 20)] == "Juneteenth (observed)"  # Sunday 19th
    assert date(2021, 6, 18) not in found and date(2021, 6, 19) not in found  # not before 2022
    assert found[date(2023, 6, 19)] == "Juneteenth"
    # only the listed holidays: no Veterans Day, Columbus Day, Easter Monday, May Day ...
    for day in (date(2023, 11, 10), date(2023, 10, 9), date(2023, 4, 10), date(2023, 5, 1)):
        assert day not in found
    assert set(n.removesuffix(" (observed)") for n in found.values()) == {
        "New Year's Day", "Martin Luther King Jr. Day", "Presidents' Day", "Good Friday",
        "Memorial Day", "Juneteenth", "Independence Day", "Labor Day", "Thanksgiving",
        "Day after Thanksgiving", "Christmas Eve", "Christmas Day", "New Year's Eve",
    }  # fmt: skip


def test_easter_is_right_for_known_years():
    assert hol.easter(2021) == date(2021, 4, 4) and hol.easter(2024) == date(2024, 3, 31)
    assert hol.easter(2025) == date(2025, 4, 20) and hol.easter(2026) == date(2026, 4, 5)


def presence(day: date, gone_from: tuple[int, int] | None, gone_to: tuple[int, int] | None):
    """UTC minutes with a bar over a window around ``day``, none between two New York times."""
    a, b = (
        datetime.combine(day - timedelta(days=3), datetime.min.time()),
        datetime.combine(day + timedelta(days=3), datetime.min.time()),
    )
    times = open_minutes(a, b)
    if gone_from is None:
        return times
    lo, hi = minutes(ny_to_utc(day, *gone_from)), minutes(ny_to_utc(day, *gone_to))
    return times[(times < lo) | (times >= hi)]


def test_a_full_day_closure_and_an_early_close_are_recognised_and_timed():
    day = date(2023, 4, 7)  # Good Friday
    kind, detail = hol.classify(presence(day, (0, 0), (17, 0)), day, MARKET)
    assert kind == "closed" and detail["to"] == "17:00"
    day = date(2023, 11, 24)  # the day after Thanksgiving: early close 13:30 New York
    kind, detail = hol.classify(presence(day, (13, 30), (17, 0)), day, MARKET)
    assert kind == "early_close" and detail["from"] == "13:30"


def test_a_candidate_without_a_closure_in_the_data_is_rejected():
    day = date(2023, 5, 29)  # Memorial Day, bars all day
    kind, _ = hol.classify(presence(day, None, None), day, MARKET)
    assert kind.startswith("rejected: not confirmed")
    # a short outage in the middle of the day, away from the daily break, is not a closure
    kind, _ = hol.classify(presence(day, (9, 0), (10, 30)), day, MARKET)
    assert kind.startswith("rejected: not confirmed")
    # a weekend date has no scheduled minutes
    kind, _ = hol.classify(presence(date(2023, 7, 4), None, None), date(2023, 7, 1), MARKET)
    assert kind.startswith("rejected: no scheduled")


def test_a_closure_on_a_date_that_is_not_a_candidate_is_never_added():
    day = date(2023, 3, 15)  # an ordinary Wednesday, closed all day in this data
    present = presence(day, (0, 0), (17, 0))
    entries, rejected = hol.detect(present, MARKET, date(2023, 3, 18))
    assert day.isoformat() not in {e["date"] for e in entries}
    listed = {d.isoformat() for d in names()}
    assert {e["date"] for e in entries} <= listed  # whatever else is found is on the list
    assert not any(day.isoformat() in v for v in rejected.values())


def test_the_committed_list_holds_only_candidates_with_a_time_and_a_type():
    entries = tomllib.loads(HOLIDAYS_PATH.read_text(encoding="utf-8"))["holiday"]
    candidates = {d.isoformat(): n for d, n in names(2021, 2026).items()}
    assert len(entries) > 40 and len({e["date"] for e in entries}) == len(entries)
    for e in entries:
        assert candidates[e["date"]] == e["name"], e
        assert e["type"] in ("closed", "early_close") and e["from"] < e["to"] <= "24:00"
        assert date.fromisoformat(e["date"]) >= date(2021, 6, 1)
    assert tuple(CONFIG.holidays) == tuple(entries)
    # the closures the missing-minute analysis found: Christmas and New Year's Day 2024 / 2025
    dates = {e["date"] for e in entries}
    assert {"2024-12-25", "2025-01-01", "2025-04-18", "2025-12-25"} <= dates


def test_closed_minutes_cover_the_holiday_window_in_utc():
    entry = {"date": "2023-04-07", "from": "00:00", "to": "17:00"}
    base = minutes(datetime(2023, 4, 6, 12, 0))
    mask = hol.closed_minutes(base, 3 * 1440, (entry,))
    lo, hi = minutes(ny_to_utc(date(2023, 4, 7), 0)), minutes(ny_to_utc(date(2023, 4, 7), 17))
    assert mask[lo - base : hi - base].all() and mask.sum() == hi - lo


# --- features treat a holiday closure as closed market, like a weekend -------------------------
def test_a_holiday_closure_is_closed_market_for_features_but_an_outage_is_not():
    times = open_minutes(datetime(2023, 1, 15, 23), datetime(2023, 3, 31, 21))
    edits = walk_edits(times)
    day = date(2023, 3, 29)
    lo, hi = minutes(ny_to_utc(day, 0)), minutes(ny_to_utc(day, 17))
    kept = times[(times < lo) | (times >= hi)]
    table = flat_table(kept, edits={int(m): edits[int(m)] for m in kept})
    entry = {
        "date": day.isoformat(),
        "name": "test",
        "type": "closed",
        "from": "00:00",
        "to": "17:00",
    }
    t = np.array([minutes(datetime(2023, 3, 30, 13, 5))])
    outage = compute.Context(Series.from_table(table, CONFIG), CONFIG, calendar_index())
    closed = compute.Context(
        Series.from_table(table, CONFIG), replace(CONFIG, holidays=(entry,)), calendar_index()
    )
    a = compute.base_features(outage, t, "H-short")
    b = compute.base_features(closed, t, "H-short")
    # 17 of the last 150 H1 bars were missing: an outage over 5 %, a closure nothing
    assert np.isnan(a["tf2_ema_dist"]).all() and not np.isnan(b["tf2_ema_dist"]).any()
    assert not closed.s.open_mask[lo - closed.s.base : hi - closed.s.base].any()
    assert outage.s.open_mask[lo - outage.s.base : hi - outage.s.base].any()
