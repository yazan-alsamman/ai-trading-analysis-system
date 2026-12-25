"""Classifies balance operations and pairs declined withdrawals with their reversals."""

from datetime import timedelta

from app.trader.ledger.config import RulesConfig
from app.trader.ledger.evidence import UNKNOWN, Level, Value
from app.trader.ledger.models import BalanceChain, CashFlow
from app.trader.report.models import Deal, Issue

INCOMING = ("wallet_transfer_in", "external_deposit", "withdrawal_reversal")
OUTGOING = ("wallet_transfer_out", "external_withdrawal")


def classify(deal_type: str | None, comment: str, config: RulesConfig) -> str:
    for rule in config.categories:
        if deal_type in rule.deal_types or any(p.search(comment) for p in rule.patterns):
            return rule.name
    return "unknown"


def _pair_reversals(flows: list[CashFlow], config: RulesConfig) -> None:
    window = timedelta(days=config.reversal_window_days)
    # a stable sort: rows of the same second keep the report's order
    ordered = sorted((f for f in flows if f.time is not None), key=lambda f: f.time)
    for index, reversal in enumerate(ordered):
        if reversal.category != "withdrawal_reversal" or reversal.amount.value is None:
            continue
        for earlier in reversed(ordered[:index]):
            if reversal.time - earlier.time > window:
                break
            if (
                earlier.category in OUTGOING
                and not earlier.cancelled
                and earlier.amount.value is not None
                and round(abs(earlier.amount.value), 2) == round(abs(reversal.amount.value), 2)
            ):
                earlier.cancelled = reversal.cancelled = True
                earlier.paired_with, reversal.paired_with = reversal.deal, earlier.deal
                break


def cash_flows(
    deals: list[Deal], chain: BalanceChain, config: RulesConfig
) -> tuple[list[CashFlow], list[Issue]]:
    flows: list[CashFlow] = []
    rows: list[int] = []
    for index, (deal, row) in enumerate(zip(deals, chain.rows, strict=True), 1):
        if deal.symbol != "":
            continue
        category = classify(deal.type, deal.comment or "", config)
        # as good as the balance check on its row; without one, only as reported
        level = Level.P if chain.status == "not_applicable" else row.balance.level
        amount = UNKNOWN if deal.profit is None else Value(deal.profit, level)
        flows.append(
            CashFlow(
                deal=deal.ticket,
                time=deal.time,
                category=category,
                category_level=Level.U if category == "unknown" else Level.D,
                amount=amount,
                comment=deal.comment or "",
                config_version=config.version,
            )
        )
        rows.append(index)
    _pair_reversals(flows, config)

    issues: list[Issue] = []
    for row, flow in zip(rows, flows, strict=True):

        def report(code: str, message: str, row: int = row) -> None:
            issues.append(Issue(code, "warning", "Deals", row, message))

        if flow.category == "unknown":
            report("cash_flow_unknown", "A balance operation could not be classified.")
        if flow.category == "withdrawal_reversal" and not flow.cancelled:
            report("reversal_unmatched", "A withdrawal reversal has no matching withdrawal.")
        value = flow.amount.value
        if value is not None and (
            (flow.category in INCOMING and value < 0) or (flow.category in OUTGOING and value > 0)
        ):
            report("cash_flow_sign", "The amount's sign does not fit the comment's category.")
    return flows, issues
