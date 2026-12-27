"""M13 (adding to a loser): the cases the line-by-line audit checked, one test each.

M13 reads only side, entry price, entry time and close time of the gold trades the rules see. It
never reads volume, exit deals or P&L, which is why partial closes and Close By P&L allocation
cannot change it.
"""

from dataclasses import replace

from app.trader.ledger import build_ledger
from app.trader.report.models import OpenPosition
from app.trader.rules import evaluate_rules
from tests.trader.synthetic import CONFIG, T, at, hit_positions, hits, report, statuses


def rules_of(parsed):
    return evaluate_rules(parsed, build_ledger(parsed, CONFIG), CONFIG)


def pair(parsed, first=0, second=1):
    """Make two positions a Close By pair (their own profits are an arbitrary allocation)."""
    a, b = parsed.positions[first], parsed.positions[second]
    for p in (a, b):
        p.close_reason, p.close_by_order, p.pnl_allocation = "close_by", 900, "arbitrary_close_by"
        p.pair_net_pnl = 0.0
    a.close_by_partner, b.close_by_partner = b.ticket, a.ticket
    return parsed


def test_buy_lower_and_sell_higher_mean_the_open_position_is_losing():
    # a buy opened at 3700 is losing when price is lower; a sell opened at 3700 when it is higher
    assert hit_positions(rules_of(report([T(0, 50), T(5, 40, entry=3699.99)])), "M13") == [2]
    low = T(0, 50, side="sell"), T(5, 40, side="sell", entry=3700.01)
    assert hit_positions(rules_of(report(list(low))), "M13") == [2]
    # and the opposite way is never a hit
    assert hits(rules_of(report([T(0, 50), T(5, 40, entry=3700.01)])), "M13") == []
    assert hits(rules_of(report([T(0, 50, side="sell"),
                                 T(5, 40, side="sell", entry=3699.99)])), "M13") == []  # fmt: skip


def test_a_position_closed_at_the_second_of_the_new_entry_is_not_open():
    parsed = report([T(0, 30), T(30, 40, entry=3699.0)])
    assert hits(rules_of(parsed), "M13") == []
    just_before = report([T(0, 30.02), T(30, 40, entry=3699.0)])  # closes 1.2 s later
    assert hit_positions(rules_of(just_before), "M13") == [2]


def test_in_the_same_second_the_lower_ticket_is_the_earlier_position():
    parsed = report([T(0, 50), T(0, 40, entry=3699.0)])
    assert hit_positions(rules_of(parsed), "M13") == [2]
    reversed_prices = report([T(0, 50, entry=3699.0), T(0, 40)])  # the better fill is later
    assert hits(rules_of(reversed_prices), "M13") == []


def test_every_losing_earlier_position_is_named_and_a_better_one_is_not():
    trades = [T(0, 90, entry=3702.0), T(1, 90, entry=3698.0), T(2, 90, entry=3700.0)]
    (hit,) = [h for h in hits(rules_of(report(trades)), "M13") if h.scope.positions == (3,)]
    assert hit.details["earlier"] == (1,)  # 3700 is below 3702 only; 3698 is below 3700


def test_a_non_gold_position_is_never_compared():
    parsed = report([T(0, 50), T(5, 40, entry=3700.0)])
    eur = replace(parsed.positions[0], ticket=77, symbol="EURUSD", open_price=1.2)
    parsed.positions.append(eur)  # a buy open at a "higher" price than the gold entry
    result = rules_of(parsed)
    assert hits(result, "M13") == [] and 77 not in [
        t for s in statuses(result, "M13") for t in s.positions
    ]


def test_while_a_close_by_pair_is_open_its_buy_leg_counts_and_its_sell_leg_does_not():
    parsed = pair(report([T(0, 30), T(5, 30, side="sell"), T(10, 20, entry=3699.0)]))
    (hit,) = hits(rules_of(parsed), "M13")
    assert hit.scope.positions == (3,) and hit.details["earlier"] == (1,)
    # the pair's own profit allocation (0.40 on one leg, 0.00 on the other) plays no part
    parsed.positions[0].profit, parsed.positions[1].profit = 0.0, 0.4
    assert hit_positions(rules_of(parsed), "M13") == [3]


def test_after_a_close_by_pair_has_closed_it_is_not_open():
    parsed = pair(report([T(0, 30), T(5, 30, side="sell"), T(40, 50, entry=3699.0)]))
    assert hits(rules_of(parsed), "M13") == []


def test_a_partial_close_keeps_the_position_open_until_its_last_exit():
    parsed = report([T(0, 60), T(20, 50, entry=3699.0)])
    first = parsed.positions[0]
    first.exit_deals = (first.exit_deals[0], first.exit_deals[0] + 1)  # two exit deals
    first.volume = 0.05  # and a smaller volume left: neither is read by M13
    assert hit_positions(rules_of(parsed), "M13") == [2]  # still open at minute 20


def test_an_open_position_counts_as_open():
    parsed = report([T(10, 50, entry=3699.0)])
    parsed.open_positions.append(
        OpenPosition(
            9,
            "GOLD",
            "buy",
            0.1,
            at(0),
            3700.0,
            3690.0,
            3720.0,
            3699.0,
            0.0,
            -10.0,
            "",
        )  # fmt: skip
    )
    result = rules_of(parsed)
    assert [h.details["earlier"] for h in hits(result, "M13")] == [(9,)]


def test_a_missing_price_is_insufficient_evidence_not_a_hit():
    parsed = report([T(0, 50), T(5, 40)])
    parsed.positions[0].open_price = None
    for deal in parsed.deals:  # and the fill itself is not in the Deals section either
        if deal.order == 1 and deal.direction == "in":
            deal.price = None
    result = rules_of(parsed)
    assert hits(result, "M13") == []
    assert [(s.status, s.positions) for s in statuses(result, "M13")] == [
        ("insufficient_evidence", (2,))
    ]


def test_a_pending_order_fill_is_judged_by_its_fill_price_and_fill_time():
    # an order placed at 3701 (before the first position) filled at 3698.5 at minute 10
    parsed = report([T(0, 50), T(10, 40, entry=3698.5)])
    second = parsed.positions[1]
    second.opened_by, second.order_placed_time = "buy limit", at(-20)
    assert hit_positions(rules_of(parsed), "M13") == [2]  # judged at the fill (minute 10)
