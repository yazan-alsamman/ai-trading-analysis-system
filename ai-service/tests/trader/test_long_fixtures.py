"""The longer scripted run: filled pending orders, a stop moved into profit, M13 for real."""

from datetime import datetime

import pytest

from app.trader.analysis import Sources, analyse, validate_report
from app.trader.report import parse_report
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG
from tests.trader.test_report_fixtures import csv_rows

NAMES = ["scenario_long_fxpro_demo.html", "scenario_long_fxpro_demo.xlsx"]
EXPECTED = csv_rows("scenario_long_expected.csv")
OLDER = csv_rows("scenario_expected.csv")
STAMP = datetime(2026, 12, 18)


@pytest.fixture(scope="module", params=NAMES)
def parsed(request):
    return parse_report(fixture_bytes(request.param))


@pytest.fixture(scope="module", params=NAMES)
def produced(request):
    return analyse(fixture_bytes(request.param), Sources(None), CONFIG, STAMP)


def when(text):
    return datetime.strptime(text, "%Y.%m.%d %H:%M:%S") if text else None


def test_counts(parsed):
    assert len(parsed.positions) == 39 and len(parsed.open_positions) == 0
    assert len([p for p in parsed.positions if p.is_gold]) == 38
    assert (len(parsed.orders), len(parsed.deals), len(parsed.balance_operations)) == (83, 80, 1)
    assert parsed.issues == []


@pytest.mark.parametrize("row", EXPECTED, ids=[r["code"] for r in EXPECTED])
def test_every_expected_fact(parsed, row):
    p = {x.ticket: x for x in parsed.positions}[int(row["position"])]

    def price(key):
        return float(row[key]) if row[key] else None

    assert p.side == row["side"] and p.opened_by == row["opened_by"]
    assert p.order_placed_time == when(row["order_placed_time"])
    assert (p.open_time, p.close_time) == (when(row["entry_time"]), when(row["exit_time"]))
    assert p.close_reason == row["close_reason"]
    assert (p.initial_sl, p.final_sl) == (price("initial_sl"), price("final_sl"))
    assert p.sl_status == row["sl_status"]
    assert p.sl_locks_profit == (row["sl_locks_profit"] == "true")


def test_a_pending_fill_takes_time_and_price_from_the_fill_not_the_order(parsed):
    by = {p.ticket: p for p in parsed.positions}
    assert (by[424803936].open_price, by[424811776].open_price) == (3649.84, 3650.65)
    orders = {o.ticket: o for o in parsed.orders}
    assert (orders[424803936].price, orders[424811776].price) == (3650.02, 3650.60)
    assert by[424803936].open_time == orders[424803936].done_time  # the fill time
    assert by[424803936].order_placed_time == orders[424803936].open_time
    others = [p for p in parsed.positions if p.ticket not in (424803936, 424811776)]
    assert all(p.opened_by == "market" and p.order_placed_time is None for p in others)


def test_the_older_positions_still_hold(parsed):
    by = {p.ticket: p for p in parsed.positions}
    assert {int(r["position"]) for r in OLDER if r["position"]} - set(by) <= {
        o.ticket for o in parsed.orders if o.state == "canceled"
    }


def test_the_report_validates_and_the_rules_fire(produced):
    assert validate_report(produced) == []
    fired: dict[int, set[str]] = {}
    for hit in produced["rules"]["results"]:
        for ticket in hit["scope"]["positions"]:
            fired.setdefault(ticket, set()).add(hit["rule"])
    for row in EXPECTED:
        for rule in filter(None, row["must_fire"].split(";")):
            assert rule in fired.get(int(row["position"]), set()), (row["code"], rule)
    for row in OLDER:  # the older expectations hold in the longer file too (M08 needs a calendar)
        for rule in filter(None, row["must_fire"].split(";")):
            code = rule.partition("(")[0]
            if code != "M08" and int(row["position"]) in fired:
                assert code in fired[int(row["position"])], (row["code"], rule)


def test_m13_pairs_each_entry_with_the_right_earlier_one(produced):
    pairs = {
        h["scope"]["positions"][0]: h["details"]["earlier"]
        for h in produced["rules"]["results"]
        if h["rule"] == "M13" and h["scope"]["positions"][0] in (424783784, 424803936, 424811776)
    }
    assert pairs == {424783784: [424771489], 424803936: [424783784], 424811776: [424783784]}


def test_the_display_timeframes_and_stop_notes(produced):
    wanted = {int(r["position"]): r["display_timeframe"] for r in EXPECTED}
    got = {t["position"]: t["timeframes"]["display"] for t in produced["trades"]}
    assert {k: got[k] for k in wanted} == wanted
    be = next(t for t in produced["trades"] if t["position"] == 424795450)
    assert be["close_reason"] == "stop" and be["stop"]["final"]["price"] == 3653.3
    assert not [t for t in produced["trades"] if t["is_open"]]


def test_m16_hits_exactly_the_five_hedge_entries(produced):
    codes = {int(r["position"]): r["code"] for r in [*OLDER, *EXPECTED]}
    got = sorted(codes[p] for h in produced["rules"]["results"] if h["rule"] == "M16"
                 for p in h["scope"]["positions"])  # fmt: skip
    assert got == sorted(["T3 SL moved", "LS", "BE", "PF", "PS"])
    assert not [h for h in produced["rules"]["results"] if h["rule"] == "M15"]
