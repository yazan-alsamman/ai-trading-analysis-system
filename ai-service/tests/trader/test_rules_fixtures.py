"""The rules on the real exports, against scenario_expected.csv."""

from dataclasses import asdict

import pytest

from app.trader.ledger import Level, build_ledger
from app.trader.report import parse_report
from app.trader.rules import Severity, evaluate_rules
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG, hit_positions, hits, statuses
from tests.trader.test_report_fixtures import csv_rows

EXPECTED = csv_rows("scenario_expected.csv")
CODES = {r["code"].split()[0]: int(r["position"]) for r in EXPECTED}


def evaluate_file(name):
    report = parse_report(fixture_bytes(name))
    return evaluate_rules(report, build_ledger(report, CONFIG), CONFIG)


@pytest.fixture(scope="module", params=["", "_open"])
def names(request):
    return [f"scenario_fxpro_demo{request.param}.{ext}" for ext in ("html", "xlsx")]


@pytest.fixture(scope="module", params=[0, 1], ids=["html", "xlsx"])
def result(names, request):
    return evaluate_file(names[request.param])


@pytest.mark.parametrize("row", EXPECTED, ids=[r["code"] for r in EXPECTED])
def test_expected_rules(result, row):
    ticket = int(row["position"])
    found = {r.rule: r for r in result.results if ticket in r.scope.positions}
    for wanted in filter(None, row["must_fire"].split(";")):
        rule, _, band = wanted.partition("(")
        if rule == "M08":
            continue
        assert rule in found, wanted
        if band:
            assert found[rule].band == Severity[band.rstrip(")").upper()]
    for unwanted in filter(None, row["must_not_fire"].split(";")):
        assert unwanted == "M08" or unwanted not in found, unwanted


def test_no_doubling_chain(result):
    assert hits(result, "M10") == []


def test_adding_at_the_same_price_is_not_adding_to_a_loser(result):
    same_price = {CODES["A2"], CODES["T2"]}
    assert same_price.isdisjoint(hit_positions(result, "M13"))
    assert same_price.isdisjoint(t for s in statuses(result, "M13") for t in s.positions)


def test_info_results_are_never_aggravated(result):
    assert {(r.severity, r.aggravated) for r in hits(result, "M05")} == {(Severity.INFO, False)}


def test_disposition_needs_more_wins(result):
    (status,) = statuses(result, "M14")
    assert status.status == "insufficient_evidence"
    assert status.needed == ("10 more winning and 0 more losing manual closes (have 5 and 23)")


def test_without_candles_news_has_no_offset_for_any_gold_entry(result):
    waiting = [s.positions[0] for s in statuses(result, "M08")]
    assert {s.status for s in statuses(result, "M08")} == {"unavailable_offset_unresolved"}
    assert CODES["X1"] not in waiting
    assert len(waiting) in (30, 31)  # 31 with the open position


def test_non_gold_is_excluded_from_every_rule(result):
    assert all(CODES["X1"] not in r.scope.positions for r in result.results)
    (status,) = [s for s in result.statuses if s.status == "excluded_non_gold"]
    assert status.positions == (CODES["X1"],)


def test_stop_change_notes(result):
    notes = {n.position: (n.change, n.level) for n in result.stop_notes}
    assert notes == {
        CODES["T3"]: ("widened", Level.I),
        CODES["S1"]: ("added_after_entry", Level.I),
        CODES["W1"]: ("widened", Level.I),
        CODES["T1"]: ("tightened", Level.I),
    }


def test_the_open_position_is_evaluated(names):
    result = evaluate_file(names[0])
    is_open_file = "_open" in names[0]
    assert ((424402022,) in [s.positions for s in statuses(result, "M08")]) == is_open_file
    assert 424402022 not in hit_positions(result, "M01")  # it has a stop
    assert 424402022 not in hit_positions(result, "M05")  # and a target


def test_html_and_xlsx_give_the_same_results(names):
    first, second = (asdict(evaluate_file(name)) for name in names)
    assert first == second


def test_every_result_is_complete(result):
    assert result.issues == []
    assert (result.config_version, result.timestamp_grade) == ("rules_v1", "B")
    for hit in result.results:
        assert hit.message and hit.levels and hit.scope.positions
        assert (hit.config_version, hit.threshold_source) == ("rules_v1", "default")
    dump = str(asdict(result))
    assert "Test Trader" not in dump and "100000001" not in dump
