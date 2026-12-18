"""Candles, the report's offset and point-in-time prices, on tiny made-up bars."""

from datetime import date, datetime, timedelta
from random import Random

import pytest

from app.ledger import Level, build_ledger
from app.market import (
    Bar,
    FxProCsvSource,
    Market,
    MemorySource,
    OffsetEstimate,
    OffsetPeriod,
    estimate_offsets,
)
from app.market.fxpro_csv import HEADER, parse
from app.rules import Severity, evaluate_rules
from tests.synthetic import CONFIG, T, at, hits, report, statuses

SETTINGS = CONFIG.market
MIN = timedelta(minutes=1)


def bar(time, close, *, low=None, high=None, spread=0.2):
    low, high = close - 0.1 if low is None else low, close + 0.1 if high is None else high
    return Bar(time, close, high, low, close, 50, 5000, spread)


def line(day, clock, *, ticks=50, volume=5000, close="3000.00", spread=20):
    return "\t".join([day, clock, close, close, close, close, str(ticks), str(volume), str(spread)])


# --- the export ---------------------------------------------------------------------------------


def test_summary_bars_and_earlier_dates_are_left_out():
    lines = [
        HEADER,
        line("2016.01.18", "10:00:00"),  # before the first date
        line("2016.01.19", "10:00:00"),
        line("2016.01.19", "10:01:00", ticks=5001, volume=0),  # fake
        line("2017.02.01", "10:00:00", ticks=9000, volume=0),  # fake
        line("2017.02.01", "10:01:00", ticks=5000, volume=0),  # not above the limit
        line("2017.02.01", "10:02:00", ticks=9000, volume=1),
    ]
    columns, removed, _ = parse(lines, SETTINGS)
    assert len(columns[0]) == 3 and removed == {2016: 1, 2017: 1}
    assert columns[7][0] == pytest.approx(0.2)  # 20 points


@pytest.mark.parametrize(
    "day, ahead",
    [("2026.03.27", 2), ("2026.03.30", 3), ("2026.10.23", 3), ("2026.10.26", 2)],
)
def test_a_file_that_shows_no_clock_falls_back_to_the_reference_zone(day, ahead, tmp_path):
    path = tmp_path / "GOLD_M1_FxPro_test.csv"
    path.write_text("\n".join([HEADER, line(day, "12:00:00")]), encoding="utf-8")
    source = FxProCsvSource(path, SETTINGS)
    noon = datetime.strptime(day, "%Y.%m.%d").replace(hour=12)
    (found,) = source.get_m1(noon - timedelta(hours=5), noon)
    assert found.time == noon - timedelta(hours=ahead)


def test_the_cache_is_reused_and_dropped_when_the_file_changes(tmp_path):
    path = tmp_path / "GOLD_M1_FxPro_test.csv"
    rows = [HEADER, line("2026.01.05", "12:00:00"), line("2026.01.05", "12:01:00", volume=0,
                                                         ticks=9000)]  # fmt: skip
    path.write_text("\n".join(rows), encoding="utf-8")
    first = FxProCsvSource(path, SETTINGS, tmp_path / "cache")
    again = FxProCsvSource(path, SETTINGS, tmp_path / "cache")
    assert len(first) == len(again) == 1 and again.removed_summary_bars == {2026: 1}
    assert again.clock == first.clock
    assert [i.code for i in again.issues] == ["summary_bars_removed"]
    path.write_text("\n".join([*rows, line("2026.01.05", "12:02:00")]), encoding="utf-8")
    assert len(FxProCsvSource(path, SETTINGS, tmp_path / "cache")) == 2


def test_a_replaced_export_of_the_same_size_or_name_is_never_served_from_the_cache(tmp_path):
    import os

    path = tmp_path / "GOLD_M1_FxPro_test.csv"
    old = "\n".join([HEADER, line("2026.01.05", "12:00:00", close="3000.00")])
    new = "\n".join([HEADER, line("2026.01.05", "12:00:00", close="3111.11")])
    assert len(old) == len(new)
    path.write_text(old, encoding="utf-8")
    os.utime(path, ns=(10**18, 10**18))
    first = FxProCsvSource(path, SETTINGS, tmp_path / "cache")
    path.write_text(new, encoding="utf-8")  # same size, same name, a later write
    os.utime(path, ns=(10**18 + 5 * 10**9, 10**18 + 5 * 10**9))
    again = FxProCsvSource(path, SETTINGS, tmp_path / "cache")
    start = datetime(2026, 1, 5, 0, 0)
    assert first.get_m1(start, start + timedelta(days=1))[0].close == 3000.00
    assert again.get_m1(start, start + timedelta(days=1))[0].close == 3111.11


def test_find_takes_the_newest_export_even_when_an_older_one_sorts_last(tmp_path):
    import os

    for name, stamp in (("GOLD_M1_FxPro_9.csv", 1), ("GOLD_M1_FxPro_1.csv", 2)):
        (tmp_path / name).write_text("\n".join([HEADER, line("2026.01.05", "12:00:00")]))
        os.utime(tmp_path / name, ns=(stamp * 10**18, stamp * 10**18))
    source = FxProCsvSource.find(tmp_path, SETTINGS)
    assert (tmp_path / "cache" / "GOLD_M1_FxPro_1.m1cache").exists() and source is not None
    assert not (tmp_path / "cache" / "GOLD_M1_FxPro_9.m1cache").exists()


def test_one_request_has_a_longest_window():
    source = MemorySource([], SETTINGS)
    with pytest.raises(ValueError, match="7 days"):
        source.get_m1(datetime(2026, 1, 1), datetime(2026, 1, 9))


# --- the offset ---------------------------------------------------------------------------------


def walk(start: datetime, minutes: int) -> dict[datetime, float]:
    """A price that wanders, so that a wrong hour rarely has it."""
    random, price, out = Random(7), 3000.0, {}
    for i in range(minutes):
        price += random.uniform(-3, 3)
        out[start + i * MIN] = round(price, 2)
    return out


def trading(prices: dict, offset_of, days=(0,), count=12):
    """A report whose fills are the market's prices, ``offset_of(day)`` hours ahead of it."""
    trades = []
    for day in days:
        for i in range(count):
            opened = day * 1440 + i * 17
            entry, exit_ = (
                prices[at(m) - timedelta(hours=offset_of(day))] for m in (opened, opened + 5)
            )
            trades.append(T(opened, opened + 5, entry=entry, pnl=round(exit_ - entry, 2), sl=None))
    return report(trades)


def source_of(prices: dict):
    return MemorySource([bar(t, p) for t, p in prices.items()], SETTINGS)


@pytest.fixture(scope="module")
def prices():
    return walk(at(0) - timedelta(days=2), 75 * 1440)  # March to mid May


@pytest.mark.parametrize("offset", [0, 2, -5])
def test_the_offset_is_the_one_whose_candles_hold_the_fills(prices, offset):
    found = estimate_offsets(trading(prices, lambda _: offset), source_of(prices), SETTINGS)
    (period,) = found.periods
    assert (period.status, period.offset, period.matches) == ("resolved", offset, period.fills)
    assert period.runner_up_matches < period.matches / 2 and period.timestamp_grade == "B"
    assert period.name == "winter 2025-2026" and found.offset_at(at(0)) == offset


def test_summer_and_winter_are_estimated_apart(prices):
    parsed = trading(prices, lambda day: 2 if day < 27 else 3, days=(0, 40))
    winter, summer = estimate_offsets(parsed, source_of(prices), SETTINGS).periods
    assert (winter.offset, summer.offset) == (2, 3)
    assert summer.start == date(2026, 3, 29)


def test_a_change_on_a_us_date_splits_the_season(prices):
    # 8 March 2026 is the US date, three weeks before the EU one
    parsed = trading(prices, lambda day: 2 if day < 6 else 3, days=(0, 7))
    first, second = estimate_offsets(parsed, source_of(prices), SETTINGS).periods
    assert (first.offset, second.offset, second.start) == (2, 3, date(2026, 3, 8))


def test_a_change_on_any_other_date_is_flagged(prices):
    parsed = trading(prices, lambda day: 2 if day < 40 else 1, days=(35, 65))  # April, May
    (period,) = estimate_offsets(parsed, source_of(prices), SETTINGS).periods
    assert (period.status, period.offset, period.timestamp_grade) == ("review", None, "C")


def test_too_few_fills_or_no_clear_winner_is_unresolved(prices):
    few = estimate_offsets(trading(prices, lambda _: 2, count=4), source_of(prices), SETTINGS)
    assert (few.periods[0].status, few.periods[0].note) == ("unresolved", "needs 2 more gold fills")
    flat = {t: 3000.0 for t in prices}
    (period,) = estimate_offsets(trading(flat, lambda _: 2), source_of(flat), SETTINGS).periods
    assert period.status == "unresolved" and "clearly" in period.note
    assert period.offset is None and period.confidence == "none"


# --- point-in-time prices -----------------------------------------------------------------------


def market(bars, offset=0):
    period = OffsetPeriod(
        "all", date(2000, 1, 1), date(2100, 1, 1), "resolved" if offset is not None else
        "unresolved", offset, 20, 20, 1.0, None, 0, "high", "B",
    )  # fmt: skip
    return Market(MemorySource(bars, SETTINGS), OffsetEstimate([period]), 10)


def test_only_a_bar_that_had_closed_is_used():
    now = datetime(2026, 3, 2, 12, 0, 30)
    minute = now.replace(second=0)
    bars = [bar(minute - 2 * MIN, 3690), bar(minute - MIN, 3695), bar(minute, 3800)]
    quote = market(bars).quote(now)
    assert (quote.bid, quote.ask) == (3695, 3695.2)
    assert market(bars, offset=2).quote(now + timedelta(hours=2)).bid == 3695
    assert market(bars).quote(minute + 30 * MIN) is None  # too old
    assert market(bars, offset=None).quote(now) is None


def overlapping(second_entry, side="buy"):
    """A position open while a second is added, its stop 3% of 10,000 away."""
    stop = second_entry - 30 if side == "buy" else second_entry + 30
    first = T(0, 120, entry=3700.0, side=side, lots=0.1, sl=None)
    return report([first, T(60, 90, entry=second_entry, side=side, lots=0.1, sl=stop)])


def priced(parsed, bid, offset=0):
    ledger = build_ledger(parsed, CONFIG, market([bar(at(59), bid)], offset))
    return ledger, evaluate_rules(parsed, ledger, CONFIG)


@pytest.mark.parametrize("side, bid, floating", [("buy", 3650, -500.0), ("sell", 3750, -502.0)])
def test_equity_includes_the_floating_result_of_open_gold(side, bid, floating):
    parsed = overlapping(3650.0 if side == "buy" else 3750.0, side)
    ledger, rules = priced(parsed, bid)
    second = ledger.risks[1]
    assert (second.status, second.floating_usd.value) == ("ok", floating)
    assert second.equity.value == 10_000 + floating
    assert second.equity.level == second.risk_pct.level == Level.R
    assert second.risk_pct.value == pytest.approx(300 / (10_000 + floating) * 100)
    (hit,) = hits(rules, "M03")
    assert hit.scope.positions == (2,) and hit.severity <= Severity.HIGH


@pytest.mark.parametrize("offset", [None, 5], ids=["unresolved offset", "no bar there"])
def test_without_a_price_the_position_stays_pending(offset):
    parsed = overlapping(3650.0)
    ledger, rules = priced(parsed, 3650, offset)
    assert ledger.risks[1].status == "awaiting_floating_pnl"
    assert [s.status for s in statuses(rules, "M03") if s.positions == (2,)] == ["pending_prices"]


@pytest.mark.parametrize(
    "side, second, bid",
    [("buy", 3701.0, 3690.0), ("sell", 3699.0, 3710.0)],
)
def test_candles_do_not_turn_a_better_fill_into_a_hit(side, second, bid):
    # the last bar suggests the old trade was losing, but the new fill was better: no hit
    _, rules = priced(overlapping(second, side), bid)
    assert hits(rules, "M13") == [] and statuses(rules, "M13") == []


def test_fills_the_data_may_not_reach_are_not_tested_against_it():
    """A fill within the offset range (-12h..+14h) of either edge of the data would read as a
    mismatch at the offsets that put it outside: missing data taken for a mismatch."""
    from app.market.offset import Fill, _testable

    first, last = datetime(2026, 1, 1), datetime(2026, 1, 31, 23, 59)
    inside = Fill(datetime(2026, 1, 15, 12, 0), 3000.0, "buy")
    near_end = Fill(last - timedelta(hours=3), 3000.0, "buy")
    near_start = Fill(first + timedelta(hours=3), 3000.0, "buy")
    assert _testable(inside, (first, last), SETTINGS)
    assert not _testable(near_end, (first, last), SETTINGS)
    assert not _testable(near_start, (first, last), SETTINGS)
