"""The normalisation layer the rules read. Pure: a parsed report and a config in, a ledger out."""

from app.trader.ledger.balance import balance_chain, computed_chain
from app.trader.ledger.cashflows import cash_flows
from app.trader.ledger.config import RulesConfig
from app.trader.ledger.contracts import contract_sizes
from app.trader.ledger.models import Ledger
from app.trader.ledger.risk import position_risks
from app.trader.market import Market
from app.trader.report.models import Issue, ParsedReport


def build_ledger(report: ParsedReport, config: RulesConfig, market: Market | None = None) -> Ledger:
    """Without ``market`` nothing that needs a price is valued."""
    if report.balance_reported:
        chain, issues = balance_chain(report.deals, report.summary.balance, config)
    else:
        chain, issues = computed_chain(report.deals, config)
    flows, flow_issues = cash_flows(report.deals, chain, config)
    issues += flow_issues

    # In another account currency, profit / price move is not the contract size.
    sizes, reconciled = {}, set()
    if report.header.currency == "USD":
        sizes, reconciled, size_issues = contract_sizes(report.positions, report.deals, config)
        issues += size_issues
    else:
        message = "Not a USD account: risk and equity values are not assessed."
        issues.append(Issue("not_assessable_non_usd", "info", None, None, message))

    risks = position_risks(report, chain, sizes, reconciled, config, market)
    offsets = market.offsets.periods if market else []
    if market:
        issues += market.source.issues
    return Ledger(config.version, flows, sizes, chain, risks, issues, offsets)
