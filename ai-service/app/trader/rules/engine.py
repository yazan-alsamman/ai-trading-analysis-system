"""Rules M01-M14 on the gold positions. Pure: report, ledger and config in, results out."""

from app.trader.ledger import Ledger, Level, RulesConfig
from app.trader.news import Calendar
from app.trader.report.models import ParsedReport
from app.trader.rules import position_rules, sequence_rules
from app.trader.rules.context import Context, build_context
from app.trader.rules.disposition import disposition
from app.trader.rules.models import RuleReport, RuleStatus, StopNote
from app.trader.rules.severity import settle

CHANGES = {
    "widened": "moved further away",
    "tightened": "moved closer",
    "removed": "removed",
    "added_after_entry": "added after entry",
}


def _stop_notes(context: Context) -> list[StopNote]:
    template = context.config.messages["stop_change"]
    return [
        StopNote(
            t.ticket,
            t.position.sl_status,
            Level.I,
            template.format(direction=CHANGES[t.position.sl_status]),
        )
        for t in context.trades
        if t.position.sl_status in CHANGES
    ]


def evaluate_rules(
    report: ParsedReport,
    ledger: Ledger,
    config: RulesConfig,
    calendar: Calendar | None = None,
    context: Context | None = None,
) -> RuleReport:
    """``calendar``: the economic calendar for M08; without one M08 has no coverage.
    ``context``: the trades already built from the same report, ledger and config (the analysis
    builds them once and shares them; nothing here changes them)."""
    context = context or build_context(report, ledger, config, calendar)
    outcomes = [
        *position_rules.stops(context),
        position_rules.risk_size(context),
        position_rules.reward_to_risk(context),
        position_rules.targets(context),
        sequence_rules.daily_count(context),
        sequence_rules.bursts(context),
        sequence_rules.news(context),
        sequence_rules.bigger_after_loss(context),
        sequence_rules.doubling_chain(context),
        sequence_rules.after_losing_streak(context),
        sequence_rules.redeposit_after_stop_out(context),
        sequence_rules.adding_to_a_loser(context),
        disposition(context),
        sequence_rules.total_open_risk(context),
        sequence_rules.hedge_lock(context),
    ]
    results = settle(outcomes, config.severity)
    statuses = [RuleStatus("*", "excluded_non_gold", (ticket,)) for ticket in context.excluded]
    statuses += [status for outcome in outcomes for status in outcome.statuses]
    return RuleReport(
        config_version=config.version,
        timestamp_grade=config.rules["timestamp_grade"],
        results=results,
        statuses=statuses,
        stop_notes=_stop_notes(context),
        issues=context.issues,
        calendar_version=calendar.version if calendar else None,
    )
