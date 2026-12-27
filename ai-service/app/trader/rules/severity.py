"""Severity, in this order: magnitude band, evidence cap, aggravation, the cap again."""

from app.trader.ledger import Level, weakest
from app.trader.rules.context import Outcome
from app.trader.rules.models import RuleResult, Severity


def cap(levels: dict[str, Level]) -> Severity:
    """The highest severity the weakest input allows. C, P and D do not limit it."""
    worst = weakest(*levels.values()) if levels else Level.U
    if worst <= Level.D:
        return Severity.CRITICAL
    if worst == Level.R:
        return Severity.HIGH
    return Severity.LOW


def is_estimated(levels: dict[str, Level]) -> bool:
    return cap(levels) == Severity.LOW


def settle(outcomes: list[Outcome], settings: dict) -> list[RuleResult]:
    """``settings`` is the config's [severity] table."""
    risk_rules = settings["risk_rules"]
    hit_by: dict[int, set[str]] = {}  # position -> the risk rules that hit it
    for outcome in outcomes:
        if outcome.rule in risk_rules:
            for result in outcome.hits:
                for ticket in result.scope.positions:
                    hit_by.setdefault(ticket, set()).add(outcome.rule)

    results = []
    for outcome in outcomes:
        hit_tickets = {t for result in outcome.hits for t in result.scope.positions}
        # the repetition step needs enough trades to mean something
        judged = len(outcome.qualifying)
        common = (
            outcome.rule not in settings["no_repetition_rules"]
            and judged >= settings["aggravation_min_qualifying"]
            and len(hit_tickets & outcome.qualifying) / judged >= settings["aggravation_share"]
        )
        for result in outcome.hits:
            stacked = outcome.rule in risk_rules and any(
                len(hit_by[t]) >= 2 for t in result.scope.positions
            )
            limit = cap(result.levels)
            severity = min(result.band, limit)
            if (common or stacked) and result.kind != "info":
                raised = Severity(min(severity + 1, Severity.CRITICAL))
                result.aggravated = min(raised, limit) > severity
                severity = min(raised, limit)
            result.severity = Severity(severity)
            result.estimated = is_estimated(result.levels)
            if result.estimated and result.kind == "objective_error":
                result.kind = "risk_warning"  # not certain enough to call an error
            results.append(result)
    return results
