"""Every label on made-up traders: shown, not shown, too little evidence, not assessable."""

from dataclasses import replace
from datetime import timedelta

import pytest

from app.trader.ledger import Level, build_ledger
from app.trader.market import OffsetPeriod
from app.trader.profile import build_profile
from app.trader.rules import evaluate_rules
from tests.trader.synthetic import CONFIG, START, T, report

DAY = 1440


def profile_of(parsed, config=CONFIG, grade=None):
    ledger = build_ledger(parsed, config)
    rules = evaluate_rules(parsed, ledger, config)
    if grade:
        rules = replace(rules, timestamp_grade=grade)
    return build_profile(parsed, ledger, rules, config)


def profile(trades, **kwargs):
    return profile_of(report(trades, **kwargs))


def steady(count=40, *, held=30.0, start=0, **changes):
    """One trade a day at 1% risk, winners and losers in turn, all closed by hand."""
    return [
        T(start + i * DAY, start + i * DAY + held, pnl=2.0 if i % 2 else -1.5, **changes)
        for i in range(count)
    ]


def unknown_at_entry(trades):
    """As a source with only the stops at closing would give them."""
    parsed = report(trades)
    for p in parsed.positions:
        p.sl_status, p.initial_sl, p.initial_tp = "initial_unknown", None, None
    return profile_of(parsed)


def part(label, name):
    (found,) = [m for m in label.metrics if m.name.startswith(name)]
    return found


# --- style --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "held, style", [(4, "scalper"), (5, "intraday"), (DAY - 1, "intraday"), (DAY, "swing")]
)
def test_style_is_that_of_the_median_holding_time(held, style):
    trades = [T(i * 3 * DAY, i * 3 * DAY + held) for i in range(20)]
    found = profile(trades).style
    assert (found.status, found.value) == ("shown", style)
    assert found.details["shares"][style] == 1.0 and found.interval == (held, held)


def test_style_with_too_few_trades():
    limited = profile(steady(10)).style
    assert (limited.status, limited.evidence) == ("insufficient_evidence", "limited")
    assert limited.value == "intraday"  # shown as limited evidence, not a label
    none = profile(steady(9)).style
    assert (none.evidence, none.value, none.interval) == ("insufficient", None, None)
    assert none.missing == ["median holding minutes: needs 11 more closed trades"]


# --- excessive risk -----------------------------------------------------------------------------


def test_a_steady_trader_is_disciplined_and_nothing_else():
    labels = profile(steady()).labels
    statuses = {name: label.status for name, label in labels.items()}
    assert statuses.pop("disciplined") == "shown"
    assert set(statuses.values()) == {"not_shown"}
    assert not labels["disciplined"].estimated


@pytest.mark.parametrize(
    "trades, met",
    [
        (steady(sl=3670.0), "median risk %"),  # 3%
        (steady(20) + steady(20, start=20 * DAY, sl=3640.0), "share above"),  # half at 6%
        (steady(15, sl=None) + steady(25, start=15 * DAY), "share without any stop"),
    ],
    ids=["median", "high-risk share", "no stop"],
)
def test_excessive_risk_by_any_of_three(trades, met):
    label = profile(trades).labels["excessive_risk"]
    assert label.status == "shown"
    assert part(label, met).met
    assert len(part(label, "median risk %").details["highest"]) == 3


def test_a_trader_with_no_stops_at_all_is_excessive_by_the_no_stop_share():
    label = profile(steady(sl=None)).labels["excessive_risk"]
    assert (label.status, label.evidence) == ("shown", "sufficient")
    assert label.decided_by == ["share without any stop (M01)"]
    assert "median risk %: needs 20 more trades with defined risk" in label.missing
    assert part(label, "median risk %").excluded == 40


def test_excessive_risk_is_not_shown_only_if_every_measure_is_judged():
    label = profile(steady()).labels["excessive_risk"]
    assert label.status == "not_shown" and len(label.decided_by) == 3
    # stops already past the entry: no risk to measure, and the no-stop share is not met
    label = profile(steady(sl=3710.0)).labels["excessive_risk"]
    assert (label.status, label.decided_by) == ("insufficient_evidence", [])


def test_risk_from_stops_at_closing_is_estimated():
    label = unknown_at_entry(steady(sl=3670.0)).labels["excessive_risk"]
    assert (label.status, label.level, label.estimated) == ("shown", Level.I, True)


# --- overtrading --------------------------------------------------------------------------------


def busy_days(heavy, light):
    days = [5] * heavy + [1] * light
    return [
        T(day * DAY + i * 60, day * DAY + i * 60 + 10)
        for day, count in enumerate(days)
        for i in range(count)
    ]


def test_overtrading():
    label = profile(busy_days(11, 13)).labels["overtrading"]
    assert label.status == "shown" and label.value == pytest.approx(11 / 24)
    assert label.interval[0] >= 0.25
    assert profile(busy_days(10, 14)).labels["overtrading"].status == "not_shown"


@pytest.mark.parametrize("days, evidence", [(12, "limited"), (9, "insufficient")])
def test_overtrading_needs_twenty_active_days(days, evidence):
    label = profile(busy_days(0, days)).labels["overtrading"]
    assert (label.status, label.evidence) == ("insufficient_evidence", evidence)
    assert label.missing == [
        f"share of days flagged by M06: needs {20 - days} more complete active days"
    ]


# --- escalation after losses --------------------------------------------------------------------


def chasing(pairs, *, gap=5, lots=0.2, per_day=1, stop=3690.0):
    """A loss, then ``gap`` minutes after it a winner of ``lots``."""
    trades = []
    for i in range(pairs):
        start = (i // per_day) * DAY + (i % per_day) * 180
        trades.append(T(start, start + 30, pnl=-1.0, sl=stop))
        again = start + 30 + gap
        trades.append(T(again, again + 30, pnl=2.0, lots=lots, sl=stop))
    return trades


def test_escalation_after_losses():
    label = profile(chasing(20)).labels["escalation_after_losses"]
    assert label.status == "shown"
    gap = part(label, "seconds")
    assert gap.details["after_loss"] == 300 and gap.interval[1] < 0
    size = part(label, "next size")
    assert size.details["after_loss"] == 2.0 and size.interval[0] > 0
    assert label.details["m09_m11_hits"] >= 2 and label.details["examples"][0] == (1, 2)


def test_a_difference_without_two_rule_hits_is_not_shown():
    label = profile(chasing(20, gap=120, lots=0.1)).labels["escalation_after_losses"]
    assert part(label, "seconds").met and label.details["m09_m11_hits"] == 0
    assert label.status == "not_shown"


@pytest.mark.parametrize("pairs, evidence", [(10, "limited"), (7, "insufficient")])
def test_escalation_needs_both_kinds_of_episode(pairs, evidence):
    label = profile(chasing(pairs)).labels["escalation_after_losses"]
    assert (label.status, label.evidence) == ("insufficient_evidence", evidence)
    assert f"needs {15 - pairs} more loss and {16 - pairs} more win" in label.missing[0]


def test_escalation_is_not_assessable_with_coarse_times():
    found = profile_of(report(chasing(20)), grade="C")
    assert found.labels["escalation_after_losses"].status == "not_assessable"
    assert found.labels["disciplined"].status != "shown"


def unresolved_from(days: int) -> OffsetPeriod:
    """A grade C period from the report's day ``days`` on."""
    first = START.date() + timedelta(days=days)
    return OffsetPeriod(
        "test", first, first + timedelta(days=365), "unresolved", None, 12, 3, 0.25, 2, 3,
        "none", "C", note="no offset clearly beats the others",
    )  # fmt: skip


def escalation_with(period):
    parsed = report(chasing(20))
    ledger = build_ledger(parsed, CONFIG)
    ledger.time_offsets = [period] if period else []
    rules = evaluate_rules(parsed, ledger, CONFIG)
    return build_profile(parsed, ledger, rules, CONFIG).labels["escalation_after_losses"]


def test_entries_with_an_unresolved_offset_are_left_out_of_escalation():
    whole = escalation_with(None)
    some = escalation_with(unresolved_from(15))
    assert part(whole, "seconds").excluded == 0
    left_out = part(some, "seconds").excluded
    assert left_out > 0
    # every episode is either judged or counted as excluded
    all_episodes = lambda label: (  # noqa: E731
        part(label, "seconds").details["loss_episodes"]
        + part(label, "seconds").details["win_episodes"]
    )
    assert all_episodes(some) + left_out == all_episodes(whole)


def test_escalation_with_only_unresolved_entries_has_no_evidence():
    label = escalation_with(unresolved_from(0))
    gap = part(label, "seconds")
    assert (gap.n, gap.evidence) == (0, "insufficient") and gap.excluded > 0
    assert label.status == "insufficient_evidence"


# --- stop-out and re-deposit --------------------------------------------------------------------


def blown(times):
    trades = [T(i * 10 * DAY, i * 10 * DAY + 5, pnl=-5.0, by="so") for i in range(times)]
    cash = [(i * 10 * DAY + 60, 500.0, "Deposit") for i in range(times)]
    return trades, cash


def test_two_cycles_are_shown_and_listed():
    trades, cash = blown(2)
    label = profile(trades, cash=cash).labels["stop_out_redeposit_cycle"]
    assert (label.status, label.value) == ("shown", 2)
    first = label.details["cycles"][0]
    assert (first["stop_out_amount"], first["redeposit_amount"]) == (-50.0, 500.0)
    assert first["type"] == "external_deposit"
    trades, cash = blown(1)
    assert profile(trades, cash=cash).labels["stop_out_redeposit_cycle"].status == "not_shown"


def test_cycles_need_complete_balance_rows():
    trades, cash = blown(2)
    parsed = report(trades, cash=cash)
    parsed.deals[-1].balance += 100
    found = profile_of(parsed)
    assert found.labels["stop_out_redeposit_cycle"].status == "not_assessable"
    assert "balance" in found.labels["stop_out_redeposit_cycle"].missing[0]


# --- disposition --------------------------------------------------------------------------------


def closes(each, *, win=1.0, loss=-4.0, win_held=10, loss_held=60):
    trades = []
    for i in range(each):
        start = 2 * i * DAY
        trades.append(T(start, start + win_held, pnl=win))
        trades.append(T(start + DAY, start + DAY + loss_held, pnl=loss))
    return trades


def test_disposition_needs_both_parts():
    label = profile(closes(20)).labels["disposition_pattern"]
    assert label.status == "shown" and label.value == 6.0
    only_time = profile(closes(20, win=5.0)).labels["disposition_pattern"]
    assert only_time.status == "not_shown" and part(only_time, "loss / win").met


@pytest.mark.parametrize("each, evidence", [(10, "limited"), (7, "insufficient")])
def test_disposition_with_too_few_closes(each, evidence):
    label = profile(closes(each)).labels["disposition_pattern"]
    assert (label.status, label.evidence) == ("insufficient_evidence", evidence)
    assert f"needs {15 - each} more winning and {15 - each} more losing" in label.missing[0]


# --- unstructured -------------------------------------------------------------------------------


def test_unstructured_trading():
    # half without a stop; of the rest, a few risk fifteen times the others
    trades = steady(20, sl=None) + steady(17, start=20 * DAY) + steady(3, start=37 * DAY, sl=3550.0)
    label = profile(trades).labels["unstructured_trading"]
    assert part(label, "CV of risk").met and part(label, "share with a stop").met
    assert (label.status, label.value) == ("shown", 2)


def test_unstructured_with_too_little_and_without_stops_at_entry():
    few = profile(steady(5)).labels["unstructured_trading"]
    assert (few.status, few.evidence) == ("insufficient_evidence", "insufficient")
    # neither of the other two is met, so the unassessable one cannot make two
    label = unknown_at_entry(steady()).labels["unstructured_trading"]
    assert part(label, "share with a stop").evidence == "not_assessable"
    assert label.status == "not_shown"
    assert any("not in this source" in missing for missing in label.missing)


def test_unstructured_with_one_measure_missing():
    varied = steady(37) + steady(3, start=37 * DAY, sl=3550.0)  # CV of risk is met
    one = unknown_at_entry(varied).labels["unstructured_trading"]
    assert part(one, "CV of risk").met and one.status == "insufficient_evidence"
    sized = [replace(t, lots=1.5 if i % 10 == 0 else 0.1) for i, t in enumerate(varied)]
    two = unknown_at_entry(sized).labels["unstructured_trading"]
    assert (two.status, two.value) == ("shown", 2)
    assert two.decided_by == ["CV of risk %", "size unrelated to equity (CV of lots)"]


# --- disciplined --------------------------------------------------------------------------------


def test_disciplined_not_shown_when_risk_varies():
    trades = steady(20, sl=3695.0) + steady(20, start=20 * DAY, sl=3680.0)  # 0.5% and 2%
    label = profile(trades).labels["disciplined"]
    assert label.status == "not_shown" and not part(label, "CV of risk").met


def test_disciplined_needs_all_its_parts():
    label = profile(steady(12)).labels["disciplined"]
    assert label.status == "insufficient_evidence" and label.missing


def test_disciplined_is_suppressed_by_any_other_label():
    trades, cash = blown(2)
    found = profile(steady(start=30 * DAY) + trades, cash=cash).labels["disciplined"]
    assert found.status == "suppressed"
    assert found.details["suppressed_by"] == ["stop_out_redeposit_cycle"]
    assert "CV of risk %" in found.details["conditions_met"]


# --- windows and co-existence -------------------------------------------------------------------


def test_each_month_has_its_own_sufficiency():
    found = profile(steady(45))  # March, then 16 days of April
    assert [w.name for w in found.months] == ["2026-03", "2026-04"]
    march, april = found.months
    assert (march.trades, april.trades) == (30, 15)
    assert march.style.status == "shown"
    assert april.style.evidence == "limited"
    assert found.overall.trades == 45


def test_the_three_that_appear_together_are_said():
    heavy = chasing(44, per_day=4, stop=3640.0)  # 11 days of 8 entries
    light = [replace(t, open=t.open + 11 * DAY, close=t.close + 11 * DAY)
             for t in chasing(13, stop=3640.0)]  # fmt: skip
    found = profile(heavy + light).overall
    for name in ("excessive_risk", "overtrading", "escalation_after_losses"):
        assert found.labels[name].status == "shown", name
    assert len(found.notes) == 1 and "together" in found.notes[0]
    assert profile(steady()).overall.notes == []
