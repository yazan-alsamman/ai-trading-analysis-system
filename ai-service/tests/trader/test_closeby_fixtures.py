"""The official report with a real Close By (hedge account, exported 2026.12.18 15:45)."""

from datetime import datetime

import pytest

from app.trader.analysis import Sources, analyse, validate_report
from app.trader.ledger import build_ledger
from app.trader.report import parse_report
from app.trader.rules import evaluate_rules
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG
from tests.trader.test_report_fixtures import csv_rows

NAMES = ["scenario_closeby_fxpro_demo.html", "scenario_closeby_fxpro_demo.xlsx"]
BUY, SELL, ORDER = 424938431, 424938537, 424940144


@pytest.fixture(scope="module", params=NAMES)
def parsed(request):
    return parse_report(fixture_bytes(request.param))


@pytest.fixture(scope="module")
def rules(parsed):
    return evaluate_rules(parsed, build_ledger(parsed, CONFIG), CONFIG)


def pair(parsed):
    by = {p.ticket: p for p in parsed.positions}
    return by[BUY], by[SELL]


def test_counts(parsed):
    assert len(parsed.positions) == 41 and len([p for p in parsed.positions if p.is_gold]) == 40
    assert (len(parsed.orders), len(parsed.deals), len(parsed.balance_operations)) == (86, 84, 1)
    assert parsed.issues == []


def test_the_pair_is_linked_exactly_and_marked(parsed):
    buy, sell = pair(parsed)
    assert (buy.exit_deals, sell.exit_deals) == ((389869741,), (389869742,))
    assert (buy.close_by_order, sell.close_by_order) == (ORDER, ORDER)
    assert (buy.close_by_partner, sell.close_by_partner) == (SELL, BUY)
    assert buy.close_reason == sell.close_reason == "close_by"
    assert (buy.open_price, buy.close_price, sell.open_price, sell.close_price) == (
        3657.69, 3658.09, 3658.09, 3657.69)  # fmt: skip
    assert (buy.profit, sell.profit, buy.commission, sell.commission) == (0.40, 0.0, -0.04, -0.04)
    assert buy.pair_net_pnl == sell.pair_net_pnl == 0.32
    assert buy.pnl_allocation == sell.pnl_allocation == "arbitrary_close_by"
    order = next(o for o in parsed.orders if o.ticket == ORDER)
    assert (order.type, order.state, order.comment) == (
        "close by", "filled", f"#{BUY} by #{SELL}")  # fmt: skip


def test_the_ledger_has_no_mismatch_and_the_contract_size_stays_100(parsed):
    ledger = build_ledger(parsed, CONFIG)
    codes = [i.code for i in ledger.issues]
    assert "profit_recompute_mismatch" not in codes and "contract_size_disagreement" not in codes
    assert "close_by_pair_mismatch" not in codes
    gold = ledger.contract_sizes["GOLD"]
    assert gold.size.value == 100.0 and gold.positions_used == 38  # the pair is not a sample
    assert ledger.balance.status == "matched"


def test_a_pair_that_does_not_add_up_is_reported(parsed):
    buy, _ = pair(parsed)
    buy.profit = 5.0  # the pair no longer follows from its open prices
    try:
        codes = [i.code for i in build_ledger(parsed, CONFIG).issues]
    finally:
        buy.profit = 0.40
    assert "close_by_pair_mismatch" in codes


def test_m16_hits_the_sell_that_was_opened_while_the_buy_was_open(rules):
    m16 = [h for h in rules.results if h.rule == "M16"]
    assert (BUY not in [p for h in m16 for p in h.scope.positions]) and (
        SELL in [p for h in m16 for p in h.scope.positions]
    )
    (hit,) = [h for h in m16 if h.scope.positions == (SELL,)]
    assert hit.details["opposite_positions"] == [BUY] and hit.details["net"] == 0.0
    assert hit.details["together_minutes"][BUY] == pytest.approx(3 + 12 / 60, abs=0.02)


def test_the_pair_takes_no_part_in_m14_or_the_manual_close_counts(rules, parsed):
    from app.trader.rules.context import build_context
    from app.trader.rules.disposition import manual_closes

    context = build_context(parsed, build_ledger(parsed, CONFIG), CONFIG)
    wins, losses = manual_closes(context)
    assert not {BUY, SELL} & {t.ticket for t in wins + losses}
    closes = context.closes()
    assert [c.ticket for c in closes].count(BUY) == 1 and SELL not in [c.ticket for c in closes]
    assert next(c for c in closes if c.ticket == BUY).net == 0.32


def test_the_older_expectations_still_hold(rules):
    fired: dict[int, set[str]] = {}
    for hit in rules.results:
        for ticket in hit.scope.positions:
            fired.setdefault(ticket, set()).add(hit.rule)
    for row in csv_rows("scenario_expected.csv") + csv_rows("scenario_long_expected.csv"):
        if not row["position"] or int(row["position"]) not in fired and not row["must_fire"]:
            continue
        for wanted in filter(None, row["must_fire"].split(";")):
            code = wanted.partition("(")[0]
            if code != "M08":
                assert code in fired.get(int(row["position"]), set()), (row["code"], wanted)


def test_analyse_reports_the_pair(parsed):
    result = analyse(fixture_bytes(NAMES[0]), Sources(None), CONFIG, datetime(2026, 12, 18))
    assert validate_report(result) == []
    trades = {t["position"]: t for t in result["trades"]}
    assert trades[BUY]["close_reason"] == trades[SELL]["close_reason"] == "close_by"
    statuses = {s["status"] for s in trades[SELL]["after_the_trade"]["statuses"]}
    assert statuses <= {"unavailable_offset_unresolved", "not_assessable_close_by"}
