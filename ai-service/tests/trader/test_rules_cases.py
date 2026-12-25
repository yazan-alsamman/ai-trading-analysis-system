"""Each rule on made-up trades, severity, and the stop-in-profit fix."""

from datetime import timedelta

import pytest

from app.trader.ledger import Level, build_ledger
from app.trader.rules import Severity
from app.trader.rules.context import Outcome
from app.trader.rules.models import RuleResult, Scope
from app.trader.rules.severity import cap, settle
from tests.trader.synthetic import (
    CONFIG,
    START,
    T,
    at,
    evaluate,
    hit_positions,
    hits,
    report,
    run,
    statuses,
)

DAY = 24 * 60
HOUR = 60


def spaced(count, start=0, gap=120, **kwargs):
    """Winning trades far enough apart to trigger nothing."""
    return [T(start + i * gap, start + i * gap + 5, pnl=1.0, **kwargs) for i in range(count)]


# --- the ledger: a stop on the profit side ----------------------------------------------------


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_a_stop_beyond_the_entry_is_not_a_risk(side):
    beyond = 3710.0 if side == "buy" else 3690.0
    parsed = report([T(0, 5, pnl=12.0, side=side, sl=None, final_sl=beyond)])
    (risk,) = build_ledger(parsed, CONFIG).risks
    assert risk.status == "stop_in_profit"
    assert (risk.risk_amount_usd.value, risk.risk_pct.value) == (None, None)
    assert risk.equity.value == 10_000.0
    result = evaluate(parsed)
    assert hits(result, "M03") == [] and hit_positions(result, "M02") == [1]
    assert statuses(result, "M03")[0].status == "insufficient_evidence"


# --- M01 to M05 ----------------------------------------------------------------------------------


def test_no_stop_and_no_target():
    result = run([T(0, 5, sl=None, tp=None)])
    assert hit_positions(result, "M01") == [1] and hit_positions(result, "M05") == [1]
    assert hits(result, "M02") == []


@pytest.mark.parametrize("trade", [T(0, 5, sl=None, by="sl"), T(0, 5, sl=None, final_sl=3695.0)])
def test_a_later_stop_is_m02_not_m01(trade):
    result = run([trade])
    assert hits(result, "M01") == [] and hit_positions(result, "M02") == [1]


def test_closed_by_target_is_not_m05():
    assert hits(run([T(0, 5, pnl=20.0, tp=None, by="tp")]), "M05") == []


@pytest.mark.parametrize(
    "lots, band, kind",
    [
        (0.2, None, None),  # exactly 2%: not above
        (0.3, Severity.MEDIUM, "risk_warning"),
        (0.6, Severity.HIGH, "objective_error"),
        (1.1, Severity.CRITICAL, "objective_error"),
    ],
)
def test_risk_bands(lots, band, kind):
    # a 10.00 stop on 10 000: 0.1 lots is 1% of equity
    result = run([T(0, 5, lots=lots)])
    assert [(r.band, r.kind) for r in hits(result, "M03")] == ([(band, kind)] if band else [])


def test_risk_while_another_gold_trade_is_open_waits_for_prices():
    result = run([T(0, 50), T(1, 40, lots=1.0, entry=3705.0, sl=3695.0)])
    assert hits(result, "M03") == []
    assert [(s.status, s.positions) for s in statuses(result, "M03")] == [("pending_prices", (2,))]


def test_low_reward_to_risk():
    result = run([T(0, 5, tp=3705.0), T(100, 105, tp=3710.0)])
    assert hit_positions(result, "M04") == [1]


# --- M06, M07 --------------------------------------------------------------------------------


def test_a_busy_day_and_the_export_day_left_out():
    trades = [t for day in range(3) for t in spaced(2, start=day * DAY)]
    trades += spaced(7, start=3 * DAY, gap=30)
    trades += spaced(20, start=4 * DAY, gap=20)  # the day the report was exported
    result = run(trades, exported=at(4 * DAY + 800))
    (hit,) = hits(result, "M06")
    assert hit.scope.day == (START + timedelta(days=3)).date()
    assert (hit.measured, hit.threshold, hit.provisional) == (7, 6.0, True)
    assert len(hit.scope.positions) == 7


def test_six_entries_are_not_above_three_times_two():
    trades = [t for day in range(3) for t in spaced(2, start=day * DAY)]
    assert hits(run(trades + spaced(6, start=3 * DAY, gap=30)), "M06") == []


def test_only_the_export_day_is_not_enough():
    result = run(spaced(3), exported=at(600))
    assert statuses(result, "M06")[0].status == "insufficient_evidence"


def test_bursts_merge_and_need_five_entries():
    four = [T(i, i + 0.5) for i in range(4)]
    assert hits(run(four), "M07") == []
    eight = [T(i * 2, i * 2 + 0.5) for i in range(8)]  # windows 0-10, 2-12, 4-14 overlap
    (hit,) = hits(run(eight + [T(100, 101)]), "M07")
    assert hit.scope.kind == "burst" and hit.scope.positions == tuple(range(1, 9))


# --- M09, M10, M11 ---------------------------------------------------------------------------


@pytest.mark.parametrize("wait, expected", [(60, [2]), (61, [])])
def test_bigger_entry_within_the_hour_after_a_loss(wait, expected):
    result = run([T(0, 5), T(5 + wait, 100, lots=0.15)])
    assert hit_positions(result, "M09") == expected


def test_only_the_first_entry_after_the_loss_counts():
    result = run([T(0, 5), T(10, 15, pnl=1.0), T(20, 25, lots=0.5)])
    assert hit_positions(result, "M09") == []


def test_a_chain_of_three_hits_the_third_increase_only():
    lots = [0.1, 0.2, 0.3, 0.4]
    result = run([T(i * 100, i * 100 + 5, lots=size) for i, size in enumerate(lots)])
    (hit,) = hits(result, "M10")
    assert hit.scope.positions == (4,) and hit.measured == 3
    assert hit.details["chain"] == (2, 3, 4)


def test_a_win_breaks_the_chain():
    trades = [T(0, 5), T(100, 105, lots=0.2), T(200, 205, lots=0.3, pnl=1.0)]
    assert hits(run(trades + [T(300, 305, lots=0.4), T(400, 405, lots=0.5)]), "M10") == []


def test_after_three_losses_a_bigger_or_hurried_entry():
    calm = spaced(6, gap=100)  # gaps of 95 minutes set the trader's habit
    losses = [T(1000 + i * 100, 1005 + i * 100) for i in range(3)]
    bigger = run(calm + losses + [T(1300, 1305, lots=0.2)])
    assert hit_positions(bigger, "M11") == [10]
    hurried = run(calm + losses + [T(1206, 1210)])
    assert hit_positions(hurried, "M11") == [10]
    patient = run(calm + losses + [T(1400, 1405)])
    assert hits(patient, "M11") == []


# --- M12 -------------------------------------------------------------------------------------


def stop_out(start):
    return T(start, start + 5, by="so")


@pytest.mark.parametrize("comment", ["Deposit", "Deposit from #123", "From 5 USD Wallet"])
@pytest.mark.parametrize("hours, expected", [(1, [1]), (72, [1]), (73, [])])
def test_redeposit_after_a_stop_out(comment, hours, expected):
    result = run([stop_out(0)], cash=[(5 + hours * HOUR, 500.0, comment)])
    assert hit_positions(result, "M12") == expected


def test_a_reversed_withdrawal_is_not_a_redeposit():
    cash = [(-30, -500.0, "Withdrawal"), (100, 500.0, "Declined withdrawal(money back)")]
    assert hits(run([stop_out(0)], cash=cash), "M12") == []


def test_stop_outs_together_are_one_cycle_and_the_third_cycle_is_critical():
    trades = [stop_out(0), stop_out(1), stop_out(10 * DAY), stop_out(20 * DAY)]
    cash = [(day * DAY + 60, 500.0, "Deposit") for day in (0, 10, 20)]
    found = hits(run(trades, cash=cash), "M12")
    assert [(r.details["cycle"], len(r.scope.positions)) for r in found] == [(1, 2), (2, 1), (3, 1)]
    assert [r.severity for r in found] == [Severity.HIGH, Severity.HIGH, Severity.CRITICAL]
    assert {r.kind for r in found} == {"objective_error"}


def test_stop_outs_two_seconds_apart_are_one_cycle():
    trades = [T(0, 5, by="so"), T(1, 5 + 2 / 60, by="so")]
    (hit,) = hits(run(trades, cash=[(60, 500.0, "Deposit")]), "M12")
    assert hit.scope.positions == (1, 2) and hit.details["cycle"] == 1


@pytest.mark.parametrize("apart, events", [(10, 1), (11, 2)])
def test_a_stop_out_event_ends_after_ten_quiet_minutes(apart, events):
    trades = [T(0, 5, by="so"), T(1, 5 + apart, by="so")]
    found = hits(run(trades, cash=[(60, 500.0, "Deposit")]), "M12")
    assert [r.details["cycle"] for r in found] == list(range(1, events + 1))


def test_the_window_runs_from_the_events_last_close():
    trades = [T(0, 5, by="so"), T(1, 14, by="so")]
    cash = [(14 + 72 * HOUR, 500.0, "Deposit")]
    assert hit_positions(run(trades, cash=cash), "M12") == [1, 2]


# --- M13 -------------------------------------------------------------------------------------


@pytest.mark.parametrize("side, step", [("buy", -1.0), ("sell", 1.0)])
def test_adding_to_a_loser(side, step):
    first = T(0, 50, side=side, sl=None)
    second = T(1, 40, side=side, sl=None, entry=3700.0 + step)
    (hit,) = hits(run([first, second]), "M13")
    assert hit.scope.positions == (2,) and hit.levels["fills"] == Level.D
    assert not hit.estimated


@pytest.mark.parametrize("side, step", [("buy", 1.0), ("sell", -1.0)])
def test_a_better_fill_is_never_a_hit_nor_a_status(side, step):
    result = run([T(0, 50, side=side), T(1, 40, side=side, entry=3700.0 + step)])
    assert hits(result, "M13") == [] and statuses(result, "M13") == []


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_the_same_price_is_neither_a_hit_nor_a_status(side):
    result = run([T(0, 50, side=side), T(1, 40, side=side)])
    assert hits(result, "M13") == [] and statuses(result, "M13") == []


def test_the_other_direction_or_a_closed_trade_is_not_adding():
    result = run([T(0, 50), T(1, 40, side="sell"), T(60, 70, entry=3699.0)])
    assert hits(result, "M13") == [] and statuses(result, "M13") == []


def test_non_usd_account():
    result = run([T(0, 50), T(1, 40, entry=3699.0)], currency="EUR")
    assert [s.status for s in statuses(result, "M13")] == ["not_assessable_non_usd"]
    assert {s.status for s in statuses(result, "M03")} == {"not_assessable_non_usd"}


# --- M14 -------------------------------------------------------------------------------------


def manual(wins, losses, win_minutes, loss_minutes, win_move=10.0, loss_move=-10.0):
    out = [T(i * 200, i * 200 + win_minutes + i % 3, pnl=win_move) for i in range(wins)]
    start = wins * 200
    out += [
        T(start + i * 200, start + i * 200 + loss_minutes + i % 3, pnl=loss_move)
        for i in range(losses)
    ]
    return out


def test_losses_held_longer():
    trades = manual(15, 15, win_minutes=10, loss_minutes=60)
    (hit,) = hits(run(trades), "M14")
    assert hit.scope.kind == "trader" and hit.details["held_longer"]
    assert hit.details["holding_ratio_lower_bound"] > 1 and not hit.details["smaller_wins"]
    assert run(trades).results == run(trades).results  # the bootstrap is seeded


@pytest.mark.parametrize("stop, unit", [(3690.0, "R"), (None, "account currency")])
def test_small_wins_large_losses(stop, unit):
    trades = manual(15, 15, 30, 30, win_move=5.0, loss_move=-10.0)
    for t in trades:
        t.sl = stop
    (hit,) = hits(run(trades), "M14")
    assert hit.details["smaller_wins"] and hit.details["unit"] == unit
    assert hit.measured == pytest.approx(0.5)


def test_balanced_trading_is_no_hit_and_no_status():
    result = run(manual(15, 15, 30, 30))
    assert hits(result, "M14") == [] and statuses(result, "M14") == []


def test_too_few_manual_closes():
    (status,) = statuses(run(manual(14, 15, 10, 60)), "M14")
    assert status.needed.startswith("1 more winning and 0 more losing")


# --- severity --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "levels, limit",
    [
        ((Level.C, Level.D), Severity.CRITICAL),
        ((Level.C, Level.P), Severity.CRITICAL),
        ((Level.C, Level.R), Severity.HIGH),
        ((Level.D, Level.E), Severity.LOW),
        ((Level.I,), Severity.LOW),
    ],
)
def test_evidence_cap(levels, limit):
    assert cap({str(i): level for i, level in enumerate(levels)}) == limit


def outcome(rule, band, tickets, qualifying, level=Level.C, kind="objective_error"):
    results = [
        RuleResult(
            rule, "rules_v1", Scope("position", (t,)), None, None, band, band,
            kind, {"x": level}, "m",
        )
        for t in tickets
    ]  # fmt: skip
    return Outcome(rule, results, [], set(qualifying))


def settled(*outcomes):
    return settle(list(outcomes), CONFIG.severity)


FOUR = [1, 2, 3, 4]


@pytest.mark.parametrize(
    "rule, hit, qualifying, raised",
    [
        ("M07", FOUR, 20, True),  # exactly 20% of exactly 20
        ("M07", FOUR, 21, False),  # under 20%
        ("M07", FOUR, 19, False),  # too few qualifying trades, whatever the share
        ("M12", FOUR, 20, False),  # escalates by cycle instead
    ],
)
def test_aggravation_by_share(rule, hit, qualifying, raised):
    results = settled(outcome(rule, Severity.MEDIUM, hit, range(1, qualifying + 1)))
    expected = (Severity.HIGH, True) if raised else (Severity.MEDIUM, False)
    assert {(r.severity, r.aggravated) for r in results} == {expected}
    assert {r.band for r in results} == {Severity.MEDIUM}


def test_info_rules_are_never_aggravated():
    (hit,) = settled(outcome("M05", Severity.INFO, [1], [1], kind="info"))
    (common,) = settled(outcome("M05", Severity.INFO, [1], range(1, 2), kind="info"))
    many = settled(outcome("M05", Severity.INFO, range(1, 21), range(1, 21), kind="info"))
    assert {(r.severity, r.aggravated) for r in [hit, common, *many]} == {(Severity.INFO, False)}


def test_aggravation_by_two_risk_rules_on_one_trade():
    first, second = settled(
        outcome("M01", Severity.HIGH, [1], range(1, 100)),
        outcome("M03", Severity.MEDIUM, [1], range(1, 100)),
    )
    assert (first.severity, second.severity) == (Severity.CRITICAL, Severity.HIGH)
    assert first.aggravated and second.aggravated


def test_never_above_critical_and_the_cap_holds_after_aggravation():
    (top,) = settled(outcome("M03", Severity.CRITICAL, [1], [1]))
    assert (top.severity, top.aggravated) == (Severity.CRITICAL, False)
    everything = range(1, 21)
    capped = settled(outcome("M07", Severity.HIGH, everything, everything, level=Level.E))[0]
    assert (capped.severity, capped.aggravated) == (Severity.LOW, False)
    assert (capped.estimated, capped.kind) == (True, "risk_warning")
    read = settled(outcome("M07", Severity.HIGH, everything, everything, level=Level.R))[0]
    assert read.severity == Severity.HIGH
