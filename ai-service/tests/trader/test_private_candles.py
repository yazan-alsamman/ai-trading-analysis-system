"""The real candle export (outside the repo). Skipped unless it is there.

Only counts are asserted, so a failure prints none of the private history.
"""

import os
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import pytest

from app.trader.analysis import Sources, analyse, analyse_report, dumps, validate_report
from app.trader.context import evaluate_context
from app.trader.ledger import build_ledger
from app.trader.market import FxProCsvSource, build_market
from app.trader.news import load_calendar
from app.trader.report import parse_report
from app.trader.rules import evaluate_rules
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG
from tests.trader.test_real_trader import data  # noqa: F401  (the private history, if present)

pytestmark = pytest.mark.candles


@pytest.fixture(scope="module")
def source():
    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    found = FxProCsvSource.pinned(Path(folder), CONFIG.market) if folder else None
    if found is None:
        pytest.skip("the candle export is not on this machine")
    return found


def test_the_export_loads(source):
    assert len(source) > 3_000_000


def test_the_measured_clock_covers_the_whole_export(source):
    periods = source.clock.periods
    assert periods[0].start is None and periods[-1].end is None
    assert all(a.end == b.start for a, b in zip(periods, periods[1:], strict=False))
    assert all(p.days_used and p.agreement >= 0.9 for p in periods)
    assert source.clock.unexplained == []
    # the pinned export (config/price_export.toml, re-pinned in step E8a): its first bar is
    # 2016-01-19 01:00 on the server clock (the 18th in UTC); it was made on 2026-12-24 and its
    # last kept bar, the final one dropped, is 10:32 UTC on the 24th (12:32 server time)
    times = source._columns[0]
    first = (date(2016, 1, 18) - date(1970, 1, 1)).days
    last = (date(2026, 12, 24) - date(1970, 1, 1)).days
    assert times[0] // 1440 == first and times[-1] // 1440 == last


def test_the_engine_reads_the_pinned_export_and_the_archive_glob_does_not_match_it(source):
    """Step E2b: the new export is read by name and hash; trader-analysis/ finds exports with
    "GOLD_M1_FxPro_*.csv", which matches the old export and not the new one."""
    from fnmatch import fnmatch

    from app.trader.market.fxpro_csv import load_pin

    pin = load_pin()
    assert source.removed_summary_bars  # the summary-bar cleaning ran on this file
    assert not fnmatch(pin["file"], CONFIG.market["file_pattern"])
    folder = Path(os.environ["TRADER_ANALYSIS_PRIVATE_DIR"])
    assert [p.name for p in folder.glob(CONFIG.market["file_pattern"])] == [
        "GOLD_M1_FxPro_201601190100_202612172359.csv"
    ]


@pytest.mark.parametrize(
    "day, hours",
    [("2025-07-01", 3), ("2025-12-01", 2), ("2026-07-01", 3), ("2026-12-01", 2)],
)
def test_the_server_clock_in_2025_and_2026(source, day, hours):
    minutes = (date.fromisoformat(day) - date(1970, 1, 1)).days * 1440
    assert source.clock.offset_at(minutes) == hours


@pytest.mark.parametrize(
    "name",
    ["scenario_fxpro_demo.html", "scenario_fxpro_demo_open.xlsx", "scenario_long_fxpro_demo.xlsx"],
)
def test_the_demo_is_two_hours_ahead(source, name):
    market = build_market(parse_report(fixture_bytes(name)), source, CONFIG.market)
    assert [(p.status, p.offset) for p in market.offsets.periods] == [("resolved", 2)]


@pytest.mark.real_trader
def test_the_real_trader_clock_and_pending_cases(source, data):  # noqa: F811
    market = build_market(data.report, source, CONFIG.market)
    # NOT 0: the portal marks its times UTC (assumption B8), but its fills sit on a broker
    # server clock, +3 until the US clock change and +2 after it
    found = [(p.status, p.offset) for p in market.offsets.periods]
    assert found == [("resolved", 3), ("resolved", 2)]
    ledger = build_ledger(data.report, CONFIG, market)
    rules = evaluate_rules(data.report, ledger, CONFIG)
    awaiting = sum(r.status == "awaiting_floating_pnl" for r in ledger.risks)
    pending = Counter(s.rule for s in rules.statuses if s.status == "pending_prices")
    assert (awaiting, pending["M03"]) == (0, 0)
    assert pending["M13"] == 0


def news_of(report, source):
    market = build_market(report, source, CONFIG.market)
    calendar = load_calendar()
    ledger = build_ledger(report, CONFIG, market)
    return evaluate_rules(report, ledger, CONFIG, calendar)


@pytest.mark.parametrize(
    "name",
    ["scenario_fxpro_demo.html", "scenario_fxpro_demo_open.xlsx", "scenario_long_fxpro_demo.xlsx"],
)
def test_the_demo_has_no_news_hit_and_nothing_unavailable(source, name):
    rules = news_of(parse_report(fixture_bytes(name)), source)  # no High event on 17 Dec 2026
    assert [r for r in rules.results if r.rule == "M08"] == []
    assert [s for s in rules.statuses if s.rule == "M08"] == []
    assert rules.calendar_version


@pytest.mark.real_trader
def test_the_real_trader_has_three_news_entries(source, data):  # noqa: F811
    rules = news_of(data.report, source)
    found = sorted(r.details["event_code"] for r in rules.results if r.rule == "M08")
    assert found == ["US_FOMC_PRESSER", "US_FOMC_STATEMENT", "US_NFP"]
    assert [s for s in rules.statuses if s.rule == "M08"] == []


def context_of(report, source):
    market = build_market(report, source, CONFIG.market)
    return evaluate_context(report, build_ledger(report, CONFIG, market), source, CONFIG)


def check_context(report, result):
    gold = [p for p in [*report.positions, *report.open_positions] if p.is_gold]
    assert len(result.trades) == len(gold)
    for trade in result.trades:
        assert trade.display_timeframe and trade.timeframe_basis == "inferred"
        assert trade.grade in ("B", "C")
        # every rule of a trade is a finding, a status, or simply did not fire; never both
        for rule in {r.rule for r in trade.results}:
            assert rule not in {s.rule for s in trade.statuses}
    assert {n.rule for n in result.notes} <= {"A01", "A02"}


@pytest.mark.parametrize(
    "name",
    ["scenario_fxpro_demo.html", "scenario_fxpro_demo_open.xlsx", "scenario_long_fxpro_demo.xlsx"],
)
def test_the_demo_context_runs(source, name):
    report = parse_report(fixture_bytes(name))
    check_context(report, context_of(report, source))


@pytest.mark.real_trader
def test_the_real_trader_context_runs(source, data):  # noqa: F811
    check_context(data.report, context_of(data.report, source))


def sources_of(source):
    return Sources(source, load_calendar(), "FxPro MT5 GOLD M1 export")


@pytest.mark.parametrize(
    "name",
    ["scenario_fxpro_demo.html", "scenario_fxpro_demo_open.xlsx", "scenario_long_fxpro_demo.xlsx"],
)
def test_the_demo_report_with_the_real_candles_validates(source, name):
    result = analyse(fixture_bytes(name), sources_of(source), CONFIG, datetime(2026, 12, 18))
    assert validate_report(result) == []
    assert all(t["offset"]["status"] == "resolved" for t in result["trades"])
    assert result["data_quality"]["timestamp_grades"]["C"] == 0
    assert result["candles"]["windows"]
    # a trade has no chart only where the candle export has no bar (badge "no_bar"); the export
    # ends before part of 2026-12-18
    for t in result["trades"]:
        assert t["candle_windows"]["display"] or t["price_badge"] == "no_bar"
    assert "Test Trader" not in dumps(result)


@pytest.mark.real_trader
def test_the_real_trader_report_validates(source, data):  # noqa: F811
    stamp = datetime(2026, 12, 18)
    result = analyse_report(data.report, sources_of(source), CONFIG, stamp, "xlsx")
    assert validate_report(result) == []
    drawn = sum(t["candle_windows"]["display"] is not None for t in result["trades"])
    assert drawn == len(result["trades"]) and drawn > 800
    assert result == analyse_report(data.report, sources_of(source), CONFIG, stamp, "xlsx")


@pytest.mark.parametrize("name", ["scenario_fxpro_demo.html", "scenario_long_fxpro_demo.xlsx"])
def test_no_demo_position_has_m15_with_the_real_candles(source, name):
    result = analyse(fixture_bytes(name), sources_of(source), CONFIG, datetime(2026, 12, 18))
    assert not [h for h in result["rules"]["results"] if h["rule"] == "M15"]
    # the equity needed is there: nothing waits for prices that the candles could give
    pending = [s for s in result["rules"]["statuses"] if s["rule"] == "M15"]
    assert not [s for s in pending if s["status"] == "pending_prices"]


def test_the_e8a_pin_names_the_new_export_and_keeps_the_earlier_files(source):
    """Step E8a: the engine reads GOLD_M1_201601190100_202612241233.csv by name and hash, held
    bars = rows - 1,235 summary bars - the final bar; both earlier exports stay in the folder
    and the archive glob still resolves to the oldest one only."""
    from app.trader.market.fxpro_csv import load_pin

    pin = load_pin()
    assert pin["file"] == "GOLD_M1_201601190100_202612241233.csv"
    assert pin["sha256"] == "65645162a960076fe0360cc849d4b4b2eae681c9b661730235bbcbdb2219167c"
    assert pin["drop_last_bar"] is True
    assert len(source) == 3_872_694 - 1_235 - 1
    assert sum(source.removed_summary_bars.values()) == 1_235
    folder = Path(os.environ["TRADER_ANALYSIS_PRIVATE_DIR"])
    for name in ("GOLD_M1_FxPro_201601190100_202612172359.csv",
                 "GOLD_M1_201601190100_202612220102.csv"):  # fmt: skip
        assert (folder / name).is_file()
