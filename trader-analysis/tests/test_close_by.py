"""Close By (hedge accounts) and netting reversals, on made-up rows. No real report has one yet."""

from datetime import datetime

from app.report.linking import link
from app.report.models import Deal, Order, Position
from app.report.profiles import MT5_EN

T0, T1 = datetime(2026, 12, 18, 10, 0), datetime(2026, 12, 18, 10, 30)


def position(ticket, side, volume, entry, exit_, profit, close=T1):
    return Position(
        ticket, "GOLD", side, volume, T0, entry, close, exit_, None, None, 0.0, 0.0, profit
    )


def order(ticket, side, volume):
    return Order(ticket, "GOLD", side, volume, volume, None, None, None, T0, T0, "filled", "")


def deal(ticket, kind, direction, volume, price, order_, profit=0.0, when=T0):
    return Deal(ticket, when, "GOLD", kind, direction, volume, price, order_, 0.0, 0.0, 0.0,
                profit, 0.0, "")  # fmt: skip


def hedge(*, closing_order=900):
    """A buy at 3000.0 and a sell at 3000.5, closed against each other (0.10 lots)."""
    positions = [
        position(1, "buy", 0.10, 3000.0, 3000.5, 5.0),
        position(2, "sell", 0.10, 3000.5, 3000.0, 5.0),
    ]
    orders = [order(1, "buy", 0.10), order(2, "sell", 0.10)]
    deals = [
        deal(10, "buy", "in", 0.10, 3000.0, 1),
        deal(11, "sell", "in", 0.10, 3000.5, 2),
        deal(12, "sell", "out_by", 0.10, 3000.5, closing_order, 5.0, T1),
        deal(13, "buy", "out_by", 0.10, 3000.0, closing_order, 5.0, T1),
    ]
    return positions, orders, deals


def test_the_report_words_map_to_the_canonical_directions():
    assert MT5_EN.words["out by"] == "out_by" and MT5_EN.words["in/out"] == "in_out"


def test_a_close_by_links_its_deals_to_both_positions_and_pairs_them():
    positions, orders, deals = hedge()
    issues = link(positions, [], orders, deals, {"GOLD": 0.01}, MT5_EN)
    first, second = positions
    assert first.exit_deals == (12,) and second.exit_deals == (13,)
    assert first.entry_deals == (10,) and second.entry_deals == (11,)
    assert (first.close_by_order, second.close_by_order) == (900, 900)
    assert (first.close_by_partner, second.close_by_partner) == (2, 1)
    assert first.close_reason == second.close_reason == "manual_or_unknown"
    assert [i.code for i in issues] == []  # profit and commission add up, nothing ambiguous


def test_a_partial_close_by_leaves_the_rest_to_a_normal_exit():
    positions, orders, deals = hedge()
    positions[0].volume = 0.16
    deals[0].volume = orders[0].volume_requested = orders[0].volume_filled = 0.16
    deals[2].volume = 0.10  # the close-by took 0.10 of the 0.16
    deals.append(deal(14, "sell", "out", 0.06, 3001.0, 901, 6.0, T1))
    positions[0].close_price = (3000.5 * 0.10 + 3001.0 * 0.06) / 0.16
    positions[0].profit = 11.0
    link(positions, [], orders, deals, {"GOLD": 0.01}, MT5_EN)
    assert positions[0].exit_deals == (12, 14)
    assert positions[0].close_by_order == 900 and positions[0].close_by_partner == 2


def test_a_close_by_order_that_links_more_than_two_positions_is_a_warning():
    positions, orders, deals = hedge()
    positions.append(position(3, "buy", 0.10, 3000.0, 3000.5, 5.0))
    orders.append(order(3, "buy", 0.10))
    deals += [
        deal(15, "buy", "in", 0.10, 3000.0, 3),
        deal(16, "sell", "out_by", 0.10, 3000.5, 900, 5.0, T1),
    ]
    issues = link(positions, [], orders, deals, {"GOLD": 0.01}, MT5_EN)
    codes = [i.code for i in issues]
    assert codes.count("close_by_ambiguous") >= 1
    assert all(p.close_by_partner is None for p in positions)  # no guessing a partner


def test_an_out_by_deal_that_matches_no_position_is_a_warning():
    positions, orders, deals = hedge()
    deals.append(deal(17, "sell", "out_by", 0.05, 2999.0, 901, 1.0, T1))
    issues = link(positions, [], orders, deals, {"GOLD": 0.01}, MT5_EN)
    assert "close_by_ambiguous" in [i.code for i in issues]
    assert (positions[0].close_by_partner, positions[1].close_by_partner) == (2, 1)


def test_a_netting_reversal_is_accepted_with_a_warning():
    positions = [position(1, "buy", 0.10, 3000.0, 3001.0, 10.0)]
    orders = [order(1, "buy", 0.10)]
    deals = [
        deal(10, "buy", "in", 0.10, 3000.0, 1),
        deal(11, "sell", "in_out", 0.10, 3001.0, 2, 10.0, T1),
    ]
    issues = link(positions, [], orders, deals, {"GOLD": 0.01}, MT5_EN)
    assert positions[0].exit_deals == (11,)
    assert "netting_reversal" in [i.code for i in issues]
