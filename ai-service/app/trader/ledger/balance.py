"""Rebuilds the balance deal by deal and checks it against the report."""

from app.trader.ledger.cashflows import classify
from app.trader.ledger.config import RulesConfig
from app.trader.ledger.evidence import UNKNOWN, Level, Value
from app.trader.ledger.models import BalanceChain, BalanceRow
from app.trader.report.models import Deal, Issue


def _effect(deal: Deal, config: RulesConfig) -> float | None:
    """What the deal adds to the balance. Credit and bonus are tracked apart."""
    if deal.symbol == "" and classify(deal.type, deal.comment or "", config) == "credit_or_bonus":
        return 0.0
    parts = (deal.profit, deal.commission, deal.swap, deal.fee)
    return None if None in parts else sum(parts)


def balance_chain(
    deals: list[Deal], summary_balance: float, config: RulesConfig
) -> tuple[BalanceChain, list[Issue]]:
    tolerance = config.balance_tolerance + 1e-9
    issues: list[Issue] = []

    # The anchor is what the first row's Balance was before that row (0 for a whole history).
    anchor = UNKNOWN
    running: float | None = None
    if deals:
        first, effect = deals[0], _effect(deals[0], config)
        if first.balance is not None and effect is not None:
            running = round(first.balance - effect, 8)
    elif summary_balance is not None:
        running = summary_balance
    if running is not None:
        anchor = Value(running, Level.C)

    level = Level.C
    rows: list[BalanceRow] = []
    for index, deal in enumerate(deals, 1):
        effect = _effect(deal, config)
        rebuilt = None if running is None or effect is None else round(running + effect, 8)
        matches = (
            rebuilt is not None
            and deal.balance is not None
            and abs(rebuilt - deal.balance) <= tolerance
        )
        if not matches:
            level = Level.P
            message = "The rebuilt balance does not match the report's Balance."
            issues.append(Issue("balance_mismatch", "warning", "Deals", index, message))
        # carry on from the report's figure, so that each break is reported once
        running = rebuilt if matches or deal.balance is None else deal.balance
        value = UNKNOWN if running is None else Value(running, level)
        rows.append(BalanceRow(deal.ticket, deal.time, deal.balance, value))

    if running is None or abs(running - summary_balance) > tolerance:
        level = Level.P
        message = "The rebuilt balance does not match the summary Balance."
        issues.append(Issue("balance_summary_mismatch", "warning", None, None, message))
    final = UNKNOWN if running is None else Value(running, level)
    status = "mismatch" if issues else "matched"
    return BalanceChain(status, anchor, rows, final, not issues, config.version), issues


def computed_chain(deals: list[Deal], config: RulesConfig) -> tuple[BalanceChain, list[Issue]]:
    """For a source with no balance column: the deals carry a balance computed from 0, which is
    derived, and there is nothing to check it against."""
    rows = [
        BalanceRow(
            d.ticket, d.time, None, Value(d.balance, Level.D) if d.balance is not None else UNKNOWN
        )
        for d in deals
    ]
    anchor = Value(0.0, Level.D)
    final = rows[-1].balance if rows else anchor
    message = "Balance check not applicable (no reported balance)."
    issues = [Issue("balance_chain_not_applicable", "info", None, None, message)]
    return BalanceChain("not_applicable", anchor, rows, final, False, config.version), issues
