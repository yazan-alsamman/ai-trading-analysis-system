"""``analyse``: report bytes to the report JSON v1, end to end."""

import copy
import json
import re
from datetime import datetime, timedelta

import pytest

from app.trader.analysis import Sources, analyse, analyse_report, dumps, validate_report
from app.trader.market import MemorySource
from app.trader.news import load_calendar
from app.trader.report import parse_report
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG, T, report
from tests.trader.test_context import ENTRY_UTC, MIN, make_bars, up
from tests.trader.test_report_fixtures import csv_rows

STAMP = datetime(2026, 12, 18, 12, 0)
FILES = ["scenario_fxpro_demo.html", "scenario_fxpro_demo.xlsx", "scenario_fxpro_demo_open.xlsx",
         "scenario_fxpro_demo_open.html"]  # fmt: skip
EXPECTED = csv_rows("scenario_expected.csv")
CODES = {r["code"].split()[0]: int(r["position"]) for r in EXPECTED}
NO_CANDLES = Sources(None)


def run(name, sources=NO_CANDLES):
    return analyse(fixture_bytes(name), sources, CONFIG, STAMP)


@pytest.fixture(scope="module", params=FILES)
def produced(request):
    return request.param, run(request.param)


def test_every_demo_report_validates(produced):
    _, result = produced
    assert validate_report(result) == []
    assert result["header"]["report_schema_version"] == "1"
    assert result["header"]["generated_at"] == "2026-12-18T12:00:00Z"
    assert result["header"]["model"] == {"value": None, "reason": "milestone 2"}


def test_the_output_is_deterministic():
    first, second = run(FILES[0]), run(FILES[0])
    assert first == second and dumps(first) == dumps(second)
    later = analyse(fixture_bytes(FILES[0]), NO_CANDLES, CONFIG, STAMP + timedelta(days=1))
    assert {k: v for k, v in later.items() if k != "header"} == {
        k: v for k, v in first.items() if k != "header"
    }


def test_the_input_summary_has_no_identity(produced):
    name, result = produced
    summary = result["input_summary"]
    assert summary["report_format"] == ("xlsx" if name.endswith("xlsx") else "html")
    assert summary["language_profile"] == "mt5_en" and summary["account_masked"].startswith("****")
    assert summary["counts"]["positions_closed"] > 0


def test_the_rule_hits_match_the_expectations(produced):
    _, result = produced
    found: dict[int, set[str]] = {}
    for hit in result["rules"]["results"]:
        for ticket in hit["scope"]["positions"]:
            found.setdefault(ticket, set()).add(hit["rule"])
    for row in EXPECTED:
        rules = found.get(int(row["position"]), set())
        for wanted in filter(None, row["must_fire"].split(";")):
            rule = wanted.partition("(")[0]
            if rule != "M08":
                assert rule in rules, wanted
        for unwanted in filter(None, row["must_not_fire"].split(";")):
            assert unwanted == "M08" or unwanted not in rules, unwanted
    ids = {h["id"] for h in result["rules"]["results"]}
    assert all(set(t["rule_references"]) <= ids for t in result["trades"])


def test_gold_trades_have_chart_blocks_and_others_are_listed_apart(produced):
    _, result = produced
    tickets = {t["position"] for t in result["trades"]}
    assert CODES["X1"] not in tickets
    assert [o["position"] for o in result["other_symbols"]] == [CODES["X1"]]
    for trade in result["trades"]:
        assert trade["at_entry"]["entry_quality"]["status"] == "model_not_available_milestone_2"
        assert {"notes", "statuses", "outcome_path"} <= set(trade["after_the_trade"])
        assert trade["timeframes"]["basis"] == "inferred"


def test_the_open_position_is_there_without_an_exit():
    open_file = run("scenario_fxpro_demo_open.xlsx")
    (still_open,) = [t for t in open_file["trades"] if t["is_open"]]
    assert still_open["exits"] == [] and still_open["close_reason"] is None
    assert still_open["stop"]["to_open_position"] is True
    assert not [t for t in run("scenario_fxpro_demo.xlsx")["trades"] if t["is_open"]]


def test_without_candles_every_trade_is_listed_but_has_no_chart_data(produced):
    _, result = produced
    assert result["candles"]["windows"] == []
    for trade in result["trades"]:
        assert trade["offset"]["status"] == "unresolved" and trade["offset"]["reason"]
        assert trade["candle_windows"] == {"display": None, "higher": None}
        assert trade["entries"][0]["time_utc"] is None
    assert result["data_quality"]["timestamp_grades"]["C"] == len(result["trades"])


def test_the_changed_stop_is_drawn_dashed_with_an_unknown_start():
    result = run("scenario_fxpro_demo.html")
    widened = next(t for t in result["trades"] if t["position"] == CODES["T3"])
    assert widened["stop"]["initial"]["price"] and widened["stop"]["final"]["from"] == "unknown"
    assert widened["stop"]["final"]["dashed"] and "time unknown" in widened["stop"]["final"]["note"]
    steady = next(t for t in result["trades"] if t["stop"]["final"] is None)
    assert steady["stop"]["initial"] is not None


# --- candles, with a resolved offset ------------------------------------------------------------


def with_candles():
    """Twelve 5-minute trades on one morning at the prices of a rising market (offset +2 is the
    only one that fits), and one trade in April whose summer has too few fills to resolve."""
    trades = []
    for i in range(12):
        opened = i * 17
        entry = round(up(ENTRY_UTC + opened * MIN), 2)
        exit_ = round(up(ENTRY_UTC + (opened + 5) * MIN), 2)
        trades.append(T(opened, opened + 5, entry=entry, pnl=round(exit_ - entry, 2), sl=entry - 1))
    trades.append(T(40 * 1440, 40 * 1440 + 5, entry=3000.0, sl=2999.0))
    parsed = report(trades)
    sources = Sources(MemorySource(make_bars(up), CONFIG.market), None, "synthetic")
    return parsed, sources


def test_resolved_trades_get_windows_and_unresolved_ones_are_listed_without():
    parsed, sources = with_candles()
    result = analyse_report(parsed, sources, CONFIG, STAMP, "html")
    assert validate_report(result) == []
    resolved = [t for t in result["trades"] if t["offset"]["status"] == "resolved"]
    unresolved = [t for t in result["trades"] if t["offset"]["status"] == "unresolved"]
    assert (len(resolved), len(unresolved)) == (12, 1)
    assert unresolved[0]["candle_windows"] == {"display": None, "higher": None}
    assert unresolved[0]["price_badge"] is None and unresolved[0]["at_entry"]["grade"] == "C"

    windows = {w["id"]: w for w in result["candles"]["windows"]}
    assert sorted(windows) == ["M15-001", "M5-001"]  # overlapping windows are stored once
    for w in windows.values():
        assert w["bars"] == len(w["t"]) == len(w["o"]) == len(w["h"]) == len(w["l"]) == len(w["c"])
        assert w["t"] == sorted(w["t"]) and all(
            hi >= lo for hi, lo in zip(w["h"], w["l"], strict=True)
        )
    for trade in resolved:
        assert trade["candle_windows"] == {"display": "M5-001", "higher": "M15-001"}
        opened = datetime.fromisoformat(trade["entries"][0]["time_utc"].rstrip("Z"))
        first, last = windows["M5-001"]["t"][0], windows["M5-001"]["t"][-1]
        assert first <= (opened - datetime(1970, 1, 1)).total_seconds() <= last
        assert trade["price_badge"] == "ok" and trade["offset"]["offset_hours"] == 2
    assert result["data_quality"]["timestamp_grades"]["B"] == 12
    # the window is capped
    assert windows["M5-001"]["bars"] <= CONFIG.report["chart_max_window_bars"]


def test_a_long_window_is_cut_and_marked():
    parsed, sources = with_candles()
    tight = CONFIG.__class__(
        **{**CONFIG.__dict__, "report": {**CONFIG.report, "chart_max_window_bars": 40}}
    )
    result = analyse_report(parsed, sources, tight, STAMP)
    cut = [w for w in result["candles"]["windows"] if w["truncated"]]
    assert cut and all(w["bars"] <= 40 for w in result["candles"]["windows"])
    assert validate_report(result) == []


# --- privacy ------------------------------------------------------------------------------------


def numbers_in_comments(parsed) -> set[str]:
    texts = []
    for rows in (parsed.positions, parsed.orders, parsed.deals, parsed.balance_operations,
                 parsed.open_positions, parsed.working_orders):  # fmt: skip
        texts += [r.comment for r in rows if getattr(r, "comment", None)]
    return {n for text in texts for n in re.findall(r"\d{6,}", text)}


@pytest.mark.parametrize("name", FILES)
def test_no_name_account_number_comment_or_raw_cell_is_in_the_json(name):
    text = dumps(run(name))
    for forbidden in ("Test Trader", "100000001", '"raw_cells"', '"comment"'):
        assert forbidden not in text, forbidden
    parsed = parse_report(fixture_bytes(name))
    tickets = {str(x.ticket) for rows in (parsed.positions, parsed.orders, parsed.deals,
                                         parsed.open_positions) for x in rows}  # fmt: skip
    for number in numbers_in_comments(parsed) - tickets:
        assert number not in text


def test_wallet_numbers_in_comments_never_reach_the_json():
    parsed = report([T(0, 5)], cash=[(10, 500.0, "From 777888999 USD Wallet")])
    parsed.balance_operations[0].comment = "Deposit from #777888999"
    text = dumps(analyse_report(parsed, NO_CANDLES, CONFIG, STAMP))
    assert "777888999" not in text and "Wallet" not in text


# --- schema -------------------------------------------------------------------------------------


def test_the_schema_rejects_a_broken_report():
    good = run(FILES[0])
    assert validate_report(good) == []
    missing = copy.deepcopy(good)
    del missing["trades"]
    assert any("missing trades" in e for e in validate_report(missing))
    wrong = copy.deepcopy(good)
    wrong["trades"][0]["side"] = "up"
    wrong["rules"]["results"][0]["severity"] = "SEVERE"
    wrong["header"]["report_schema_version"] = "2"
    problems = validate_report(wrong)
    assert len(problems) >= 3
    extra = copy.deepcopy(good)
    extra["raw_cells"] = []
    assert any("unexpected raw_cells" in e for e in validate_report(extra))


def test_the_calendar_version_is_recorded():
    sources = Sources(None, load_calendar(), "none")
    result = run(FILES[0], sources)
    assert result["header"]["versions"]["calendar"]["version"] == load_calendar().version
    assert result["rules"]["calendar_version"] == load_calendar().version
    assert json.loads(dumps(result)) == result


# --- daily loss and the portal path -------------------------------------------------------------


def test_the_daily_loss_is_of_start_equity_plus_the_inflows_of_that_day():
    parsed = report([T(10, 20, pnl=-10.0)], cash=[(30, 500.0, "Deposit")])  # a 100.00 loss
    (day,) = analyse_report(parsed, NO_CANDLES, CONFIG, STAMP)["daily_metrics"]["days"]
    # the account's first deposit (10 000) and a second (500) both came during this day
    assert day["equity_at_start"]["value"] == 0.0 and day["inflows_during_day"] == 10_500.0
    assert (day["loss_denominator"], day["loss_status"]) == (10_500.0, "ok")
    assert day["realised_loss_pct"] == pytest.approx(100 / 10_500 * 100, abs=1e-3)


def test_a_denominator_that_is_not_positive_gives_a_status_and_no_number():
    from app.trader.analysis.sections import daily_metrics
    from app.trader.ledger import build_ledger
    from app.trader.rules.context import build_context

    parsed = report([T(10, 20, pnl=-10.0)])
    ledger = build_ledger(parsed, CONFIG)
    ledger.cash_flows = []  # no capital known on the day
    (day,) = daily_metrics(build_context(parsed, ledger, CONFIG), None, ledger)["days"]
    assert (day["loss_status"], day["realised_loss_pct"]) == ("denominator_not_positive", None)
    assert validate_report(analyse_report(parsed, NO_CANDLES, CONFIG, STAMP)) == []


def test_the_internal_portal_path_is_marked_as_such():
    parsed = report([T(0, 5)])
    parsed.source = "broker_portal_export"
    result = analyse_report(parsed, NO_CANDLES, CONFIG, STAMP, "xlsx")
    assert result["input_summary"]["report_format"] == "broker_portal_export"
    assert result["input_summary"]["language_profile"] is None
    assert validate_report(result) == []


def test_a_chart_range_past_the_end_of_the_data_is_partial_and_a_trade_beyond_it_is_listed():
    parsed, _ = with_candles()
    late = round(up(ENTRY_UTC + 965 * MIN), 2)  # 23:05 UTC, after the break
    trades = [*parsed_trades(), T(965, 970, entry=late, pnl=0.5, sl=late - 1)]
    beyond = round(up(ENTRY_UTC + 1020 * MIN), 2)
    trades.append(T(1020, 1025, entry=beyond, pnl=0.5, sl=beyond - 1))  # after the data ends
    far = round(up(ENTRY_UTC + 3000 * MIN), 2)
    trades.append(T(3000, 3005, entry=far, pnl=0.5, sl=far - 1))  # two days after the end
    end = ENTRY_UTC + timedelta(minutes=975)  # the fills must be 12h inside the data
    source = Sources(MemorySource([b for b in make_bars(up) if b.time < end], CONFIG.market))
    result = analyse_report(report(trades), source, CONFIG, STAMP, "html")
    assert validate_report(result) == []
    status = {t["position"]: t["candle_status"] for t in result["trades"]}
    assert status[13] == status[14] == "partial_candles" and status[15] == "no_candles"
    assert status[1] == "ok"
    partial = [w for w in result["candles"]["windows"] if w["status"] == "partial_candles"]
    assert partial and all(w["to_utc"] > "2026-03-02T23:10:00Z" for w in partial)
    last = next(t for t in result["trades"] if t["position"] == 15)
    assert last["candle_windows"] == {"display": None, "higher": None}
    assert last["price_badge"] == "no_candles" and last["offset"]["status"] == "resolved"
    assert next(t for t in result["trades"] if t["position"] == 14)["price_badge"] == "no_candles"


def parsed_trades():
    trades = []
    for i in range(12):
        entry = round(up(ENTRY_UTC + i * 17 * MIN), 2)
        exit_ = round(up(ENTRY_UTC + (i * 17 + 5) * MIN), 2)
        trades.append(T(i * 17, i * 17 + 5, entry=entry, pnl=round(exit_ - entry, 2), sl=entry - 1))
    return trades


def test_every_trade_has_a_candle_status_and_a_complete_source_is_ok():
    parsed, sources = with_candles()
    result = analyse_report(parsed, sources, CONFIG, STAMP, "html")
    assert {
        t["candle_status"] for t in result["trades"] if t["offset"]["status"] == "resolved"
    } <= {
        "ok",
        "partial_candles",
    }
    assert [t["candle_status"] for t in result["trades"]][-1] == "unresolved_offset"
    assert {t["candle_status"] for t in run(FILES[0])["trades"]} == {"unresolved_offset"}
