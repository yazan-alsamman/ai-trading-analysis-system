"""Cash flows and the balance chain on made-up deals the fixtures do not contain."""

from datetime import datetime, timedelta

import pytest

from app.trader.ledger import Level, derived, load_config, weakest
from app.trader.ledger.balance import balance_chain
from app.trader.ledger.cashflows import cash_flows, classify
from app.trader.report.models import Deal

CONFIG = load_config()
START = datetime(2026, 1, 1, 12, 0)


def operations(*rows):
    """Balance deals from (day, amount, comment[, type]), with a matching Balance column."""
    deals, balance = [], 0.0
    for number, (day, amount, comment, *kind) in enumerate(rows, 1):
        deal_type = kind[0] if kind else "balance"
        if classify(deal_type, comment, CONFIG) != "credit_or_bonus":
            balance += amount
        deals.append(
            Deal(
                ticket=number, time=START + timedelta(days=day), symbol="", type=deal_type,
                direction="", volume=None, price=None, order=None, commission=0.0, fee=0.0,
                swap=0.0, profit=amount, balance=balance, comment=comment,
            )
        )  # fmt: skip
    return deals


def flows_of(*rows):
    deals = operations(*rows)
    chain, chain_issues = balance_chain(deals, deals[-1].balance, CONFIG)
    assert chain_issues == []
    flows, issues = cash_flows(deals, chain, CONFIG)
    return flows, [i.code for i in issues], chain


@pytest.mark.parametrize(
    "comment, category",
    [
        ("From 12345 USD Wallet", "wallet_transfer_in"),
        ("Deposit from #123", "wallet_transfer_in"),
        ("Deposit from #[redacted]", "wallet_transfer_in"),
        ("From [redacted] USD Wallet", "wallet_transfer_in"),
        ("Deposit", "external_deposit"),
        ("DEPOSIT card", "external_deposit"),
        ("User with ID 00000000-0000-0000", "external_deposit"),
        ("Declined withdrawal(money back)", "withdrawal_reversal"),
        ("To 12345 USD Wallet", "wallet_transfer_out"),
        ("Withdrawal", "external_withdrawal"),
        ("Credit in", "credit_or_bonus"),
        ("Deposit bonus", "credit_or_bonus"),
        ("Adjustment 7", "unknown"),
        ("", "unknown"),
    ],
)
def test_categories(comment, category):
    assert classify("balance", comment, CONFIG) == category


@pytest.mark.parametrize("deal_type", ["credit", "bonus"])
def test_credit_by_deal_type_whatever_the_comment(deal_type):
    assert classify(deal_type, "Deposit", CONFIG) == "credit_or_bonus"


def test_a_declined_withdrawal_cancels_out():
    flows, issues, chain = flows_of(
        (0, 500.0, "Deposit"),
        (1, -100.0, "Withdrawal"),
        (2, -100.0, "To 12345 USD Wallet"),
        (3, 100.0, "Declined withdrawal(money back)"),
    )
    assert issues == []
    assert [f.cancelled for f in flows] == [False, False, True, True]  # the most recent one
    assert (flows[2].paired_with, flows[3].paired_with) == (4, 3)
    assert [f.counts_as_withdrawal for f in flows] == [False, True, False, False]
    assert [f.counts_as_redeposit for f in flows] == [True, False, False, False]
    assert chain.final.value == 400.0


@pytest.mark.parametrize(
    "rows",
    [
        [(0, 100.0, "Declined withdrawal(money back)")],
        [(0, -100.0, "Withdrawal"), (31, 100.0, "Declined withdrawal(money back)")],
        [(0, -100.0, "Withdrawal"), (1, 90.0, "Declined withdrawal(money back)")],
        [(1, 100.0, "Declined withdrawal(money back)"), (2, -100.0, "Withdrawal")],
    ],
    ids=["nothing", "older-than-30-days", "other-amount", "withdrawal-after"],
)
def test_an_unmatched_reversal_is_an_issue_and_not_a_deposit(rows):
    flows, issues, _ = flows_of(*rows)
    assert issues == ["reversal_unmatched"]
    assert not any(f.cancelled or f.counts_as_redeposit for f in flows)


def test_reversal_on_the_thirtieth_day_still_pairs():
    flows, issues, _ = flows_of(
        (0, -100.0, "Withdrawal"), (30, 100.0, "Declined withdrawal(money back)")
    )
    assert issues == [] and all(f.cancelled for f in flows)


def test_one_withdrawal_takes_one_reversal():
    _, issues, _ = flows_of(
        (0, -100.0, "Withdrawal"),
        (1, 100.0, "Declined withdrawal(money back)"),
        (2, 100.0, "Declined withdrawal(money back)"),
    )
    assert issues == ["reversal_unmatched"]


def test_credit_is_not_in_the_balance():
    flows, issues, chain = flows_of((0, 500.0, "Deposit"), (1, 50.0, "Welcome", "credit"))
    assert issues == [] and chain.ok
    assert chain.final.value == 500.0
    assert not flows[1].in_balance and not flows[1].counts_as_redeposit
    assert flows[1].amount.value == 50.0


def test_unknown_is_marked_and_reported():
    flows, issues, _ = flows_of((0, 5.0, "Adjustment"))
    assert issues == ["cash_flow_unknown"]
    assert (flows[0].category, flows[0].category_level) == ("unknown", Level.U)


def test_a_balance_break_is_reported_once_and_lowers_the_level():
    deals = operations((0, 500.0, "Deposit"), (1, 10.0, "Deposit"), (2, 10.0, "Deposit"))
    deals[1].balance += 3  # a change the deals do not explain
    deals[2].balance += 3
    chain, issues = balance_chain(deals, deals[-1].balance, CONFIG)
    assert [(i.code, i.row) for i in issues] == [("balance_mismatch", 2)]
    assert [r.balance.level for r in chain.rows] == [Level.C, Level.P, Level.P]
    assert not chain.ok and chain.final.level == Level.P


def test_a_summary_that_disagrees_is_reported():
    chain, issues = balance_chain(operations((0, 500.0, "Deposit")), 499.0, CONFIG)
    assert [i.code for i in issues] == ["balance_summary_mismatch"]
    assert chain.final.level == Level.P


def test_weakest_input_wins():
    assert weakest(Level.C, Level.P) == Level.P
    assert derived(Level.C, Level.C) == Level.D
    assert derived(Level.C, Level.I) == Level.I
    assert derived(Level.U, Level.C) == Level.U
