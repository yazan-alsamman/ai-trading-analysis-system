"""The later export of the same account: one position open and one pending order placed."""

from dataclasses import asdict, replace
from datetime import datetime

import pytest

from app.trader.report import parse_report
from tests.trader import test_report_fixtures as closed
from tests.trader.conftest import fixture_bytes

OPEN_TICKET = 424402022


@pytest.fixture(scope="module")
def open_html():
    return parse_report(fixture_bytes("scenario_fxpro_demo_open.html"))


@pytest.fixture(scope="module")
def open_xlsx():
    return parse_report(fixture_bytes("scenario_fxpro_demo_open.xlsx"))


@pytest.fixture(params=["open_html", "open_xlsx"])
def open_report(request):
    return request.getfixturevalue(request.param)


def test_counts(open_report):
    assert len(open_report.positions) == 31
    assert len(open_report.open_positions) == 1
    assert len(open_report.working_orders) == 1
    assert len(open_report.orders) == 67
    assert len(open_report.deals) == 65
    assert len(open_report.balance_operations) == 1
    assert open_report.issues == []


@pytest.mark.parametrize("fact", closed.FACTS, ids=[f["code"] for f in closed.FACTS])
def test_closed_positions_still_match_the_facts(open_report, fact):
    closed.test_facts(open_report, fact)


def test_open_position(open_report):
    (position,) = open_report.open_positions
    assert (position.ticket, position.symbol, position.side) == (OPEN_TICKET, "GOLD", "buy")
    assert (position.volume, position.open_price) == (0.01, 3694.40)
    assert (position.sl, position.tp) == (3690.0, 3705.0)
    assert (position.initial_sl, position.initial_tp) == (3690.0, 3705.0)
    assert (position.sl_status, position.sl_locks_profit) == ("unchanged", False)
    assert position.open_time == datetime(2026, 12, 17, 23, 39, 31)
    assert position.comment == "open1"
    assert position.is_gold
    assert position.entry_deals == (389362152,)


def test_open_position_is_not_a_closed_one(open_report):
    assert OPEN_TICKET not in [p.ticket for p in open_report.positions]
    (order,) = [o for o in open_report.orders if o.ticket == OPEN_TICKET]
    assert (order.state, order.sl, order.tp, order.comment) == ("filled", 3690.0, 3705.0, "open1")
    linked = [t for p in open_report.positions for t in p.entry_deals + p.exit_deals]
    linked += open_report.open_positions[0].entry_deals
    assert sorted(linked) == sorted(d.ticket for d in open_report.deals if d.symbol)


def test_working_order(open_report):
    (order,) = open_report.working_orders
    assert (order.ticket, order.symbol, order.type) == (424403662, "GOLD", "buy limit")
    assert (order.volume_requested, order.volume_filled) == (0.01, 0.0)
    assert (order.price, order.sl, order.tp) == (3675.0, None, None)
    assert (order.state, order.comment) == ("placed", "pend1")
    assert order.open_time == datetime(2026, 12, 17, 23, 42, 16)
    assert order.ticket not in [o.ticket for o in open_report.orders]


def test_html_and_xlsx_agree(open_html, open_xlsx):
    """All but what moves with the market: the two files were exported seconds apart."""

    def bare(records, **ignored):
        return [replace(r, raw_cells=(), **ignored) for r in records]

    assert bare(open_html.positions, comment=None) == bare(open_xlsx.positions, comment=None)
    for name in ("orders", "deals", "balance_operations"):
        assert bare(getattr(open_html, name)) == bare(getattr(open_xlsx, name))
    moving = {"current_price": None, "profit": None}
    assert bare(open_html.open_positions, **moving) == bare(open_xlsx.open_positions, **moving)
    assert bare(open_html.working_orders, current_price=None) == bare(
        open_xlsx.working_orders, current_price=None
    )
    assert replace(open_html.header, report_date_local=None) == replace(
        open_xlsx.header, report_date_local=None
    )
    market = dict.fromkeys(("floating_pl", "equity", "free_margin", "margin_level_pct"))
    assert replace(open_html.summary, **market) == replace(open_xlsx.summary, **market)
    assert open_html.issues == open_xlsx.issues


def test_margin_level_is_a_percentage(open_report):
    summary = open_report.summary
    expected = summary.equity / summary.margin * 100
    assert summary.margin_level_pct == pytest.approx(expected, abs=0.01)


def test_identity_is_never_kept(open_report):
    for text in (repr(open_report), str(asdict(open_report))):
        assert "Test Trader" not in text
        assert "100000001" not in text
