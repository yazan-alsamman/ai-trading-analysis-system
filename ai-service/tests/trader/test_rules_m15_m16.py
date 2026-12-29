"""M15 total open risk at entry and M16 hedge lock."""

from dataclasses import replace
from datetime import date

import pytest

from app.trader.ledger import Level, build_ledger
from app.trader.market import Market, MemorySource
from app.trader.rules import Severity, evaluate_rules
from tests.trader.synthetic import CONFIG, T, at, hit_positions, hits, report, statuses
from tests.trader.test_market import OffsetEstimate, OffsetPeriod, bar

DISTANCE = {1: 10.0, 2: 20.0, 4: 40.0, 6: 60.0}  # price distance for 0.1 lots on 10,000: 1% = 10


def risked(percent, **kwargs):
    """A 300-minute gold trade whose stop puts about ``percent`` % of 10,000 at risk."""
    values = {"entry": 3700.0, "sl": 3700.0 - 10 * percent, "tp": None, "open": 0, "close": 300}
    return T(**(values | kwargs))


def priced(trades, bid=3700.0, edit=None):
    parsed = report(trades)
    if edit:
        parsed = edit(parsed)
    bars = [bar(at(m), bid) for m in range(-3, 420)]
    period = OffsetPeriod(
        "all", date(2000, 1, 1), date(2100, 1, 1), "resolved", 0, 20, 20, 1.0, None, 0, "high", "B"
    )
    market = Market(MemorySource(bars, CONFIG.market), OffsetEstimate([period]), 10)
    ledger = build_ledger(parsed, CONFIG, market)
    return evaluate_rules(parsed, ledger, CONFIG)


def stack(*percents, **kwargs):
    return [risked(p, open=i * 10, **kwargs) for i, p in enumerate(percents)]


# --- M15 ----------------------------------------------------------------------------------------


def test_three_positions_at_two_percent_make_six_percent_medium():
    result = priced(stack(2, 2, 2))
    (hit,) = hits(result, "M15")
    assert hit.scope.positions == (3,) and hit.band == Severity.MEDIUM
    assert hit.kind == "risk_warning" and hit.threshold == 5.0
    assert hit.measured == pytest.approx(6.0, abs=0.1)
    assert [p["position"] for p in hit.details["positions"]] == [1, 2, 3]
    assert hit.details["equity"] == pytest.approx(10_000, abs=5)
    assert hit.details["total_usd"] == pytest.approx(600.0, abs=0.01)
    assert hits(result, "M03") == []  # none is above 2% alone


@pytest.mark.parametrize(
    "percents, band, kind",
    [((4, 4), Severity.MEDIUM, "risk_warning"),
     ((4, 4, 4), Severity.HIGH, "objective_error"),
     ((4, 4, 4, 4, 4, 4), Severity.CRITICAL, "objective_error")],
)  # fmt: skip
def test_the_bands_and_the_kind(percents, band, kind):
    result = priced(stack(*percents))
    last = [h for h in hits(result, "M15") if h.scope.positions == (len(percents),)]
    assert [(h.band, h.kind) for h in last] == [(band, kind)]


def test_the_total_must_exceed_the_band_and_two_positions_are_needed():
    assert hits(priced(stack(2, 2)), "M15") == []  # 4%
    assert hits(priced(stack(6)), "M15") == [] and statuses(priced(stack(6)), "M15") == []


def test_a_new_trade_already_above_the_band_alone_is_left_to_m03():
    result = priced(stack(1, 6))  # 7% in total, but the new trade's own 6% is above 5%
    assert hits(result, "M15") == []
    assert hit_positions(result, "M03") == [2]


def test_a_small_trade_added_to_a_big_one_does_raise_the_total():
    result = priced(stack(6, 1))  # the new trade's own 1% is below the band; the total is 7%
    assert hit_positions(result, "M15") == [2] and hit_positions(result, "M03") == [1]


def test_opposite_positions_are_summed_and_the_note_says_so():
    trades = [risked(2, open=0), risked(2, open=10, side="sell", sl=3720.0),
              risked(2, open=20)]  # fmt: skip
    (hit,) = hits(priced(trades), "M15")
    assert hit.details["opposite_added"] and "added together" in hit.message
    assert hit.measured == pytest.approx(6.0, abs=0.1)


def test_a_stop_that_moved_makes_it_estimated():
    trades = stack(2, 2, 2)
    trades[0] = replace(trades[0], final_sl=3670.0)  # widened, when unknown
    (hit,) = hits(priced(trades), "M15")
    assert hit.levels["stop of 1"] == Level.I
    assert hit.estimated and hit.severity <= Severity.LOW and hit.band == Severity.MEDIUM
    (clean,) = hits(priced(stack(2, 2, 2)), "M15")
    assert not clean.estimated


def test_an_open_position_without_a_stop_makes_it_not_assessable():
    trades = stack(2, 2, 2)
    trades[1] = replace(trades[1], sl=None)
    result = priced(trades)
    assert hits(result, "M15") == []
    found = [s for s in statuses(result, "M15") if s.status.endswith("without_stop")]
    assert found and all(2 in s.positions for s in found)
    assert hit_positions(result, "M01") == [2]  # M01 flags that position itself


# --- M16 ----------------------------------------------------------------------------------------


def test_an_opposite_entry_while_the_other_is_open_is_a_hedge_lock():
    trades = [risked(1, open=0, close=60), risked(1, open=10, side="sell", close=40, sl=3710.0)]
    result = priced(trades)
    (hit,) = hits(result, "M16")
    assert hit.scope.positions == (2,) and hit.band == Severity.MEDIUM
    assert hit.kind == "behavioural_warning"
    assert hit.details["opposite_positions"] == [1] and hit.details["net"] == 0.0
    assert hit.details["together_minutes"] == {1: 30.0}  # until the sell closed
    assert hit.details["side"] == "sell"


def test_net_lots_after_the_entry_count_every_open_gold_position():
    trades = [risked(1, open=0), risked(1, open=5), risked(1, open=10, side="sell", sl=3710.0)]
    (hit,) = hits(priced(trades), "M16")
    assert hit.details["net"] == pytest.approx(0.1)  # +0.1 +0.1 -0.1


@pytest.mark.parametrize(
    "second, count",
    [({"open": 10, "side": "buy"}, 0),                  # the same direction
     ({"open": 60, "side": "sell", "sl": 3710.0}, 0),   # opened as the first one closed
     ({"open": 59.9, "side": "sell", "sl": 3710.0}, 1)],  # just before it closed
)  # fmt: skip
def test_only_an_open_opposite_position_counts(second, count):
    trades = [risked(1, open=0, close=60), risked(1, close=100, **second)]
    assert len(hits(priced(trades), "M16")) == count


def test_in_the_same_second_the_lower_ticket_is_the_older_one():
    trades = [risked(1, open=0), risked(1, open=0, side="sell", sl=3710.0)]
    assert hit_positions(priced(trades), "M16") == [2]


def test_a_netting_account_is_not_applicable():
    def netting(parsed):
        return replace(parsed, header=replace(parsed.header, margin_mode="Netting"))

    trades = [risked(1, open=0), risked(1, open=10, side="sell", sl=3710.0)]
    result = priced(trades, edit=netting)
    assert hits(result, "M16") == []
    assert [s.status for s in statuses(result, "M16")] == ["not_applicable_netting"]


def test_the_two_rules_are_not_a_risk_pair_with_m03():
    assert "M15" not in CONFIG.severity["risk_rules"] and "M16" not in CONFIG.severity["risk_rules"]


# --- M11 time limit -------------------------------------------------------------------------
# Monday 2026-03-02, report time = UTC (offset 0): the daily break is 22:00-23:00 (minutes 780-840).


def streak_then(entry_minute, lots=0.2, with_clock=True):
    calm = [T(i * 100 - 1100, i * 100 - 1095, pnl=1.0) for i in range(6)]  # slow habit
    losses = [T(600 + i * 50, 605 + i * 50) for i in range(3)]  # the last one closes at 705
    trades = [*calm, *losses, T(entry_minute, entry_minute + 5, lots=lots)]
    return priced(trades) if with_clock else evaluate_rules_only(trades)


def evaluate_rules_only(trades):
    from tests.trader.synthetic import run

    return run(trades)


def test_a_size_increase_ten_minutes_after_the_streak_still_hits():
    hit_positions_ = hit_positions(streak_then(715), "M11")
    assert hit_positions_ == [10]
    (hit,) = hits(streak_then(715), "M11")
    assert hit.details["bigger"] and hit.details["closure_checked"]


def test_an_entry_the_next_morning_is_not_an_escalation():
    # 11 hours after the last losing close, a bigger size: not an impulsive reaction
    assert hits(streak_then(705 + 11 * 60), "M11") == []
    assert hits(streak_then(705 + 11 * 60, with_clock=False), "M11") == []


def test_the_limit_is_four_hours_included():
    # (without a clock: the 4 h limit alone; with one, the break at 22:00 would lie between)
    assert hit_positions(streak_then(705 + 240, with_clock=False), "M11") == [10]
    assert hits(streak_then(705 + 241, with_clock=False), "M11") == []


def test_a_size_increase_across_the_daily_break_does_not_hit():
    # last loss closes 705 (20:45); the entry at 845 (23:05) is 2 h 20 min later, past the break
    assert hits(streak_then(845), "M11") == []
    # the same entry just before the break, with no closure between, still hits
    assert hit_positions(streak_then(770), "M11") == [10]


def test_without_a_clock_only_the_hour_limit_applies():
    (hit,) = hits(streak_then(845, with_clock=False), "M11")
    assert hit.details["closure_checked"] is False
