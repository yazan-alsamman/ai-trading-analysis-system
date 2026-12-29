"""The profile of a whole file and of each calendar month in it. Pure."""

from app.trader.ledger import Ledger, RulesConfig
from app.trader.profile import labels
from app.trader.profile.models import Profile, Window
from app.trader.report.models import ParsedReport
from app.trader.rules import RuleReport
from app.trader.rules.context import Context, build_context
from app.trader.rules.sequence_rules import complete_days

TOGETHER = ("excessive_risk", "overtrading", "escalation_after_losses")
HIT_RULES = ("M01", "M06", "M09", "M10", "M11", "M12")


def _window(name: str, context: Context, rules: RuleReport, month: tuple | None) -> Window:
    """``month``: (year, month) in report time; None: the whole file. A trade belongs to the
    month of its entry."""

    def inside(when) -> bool:
        return month is None or (when.year, when.month) == month

    trades = [t for t in context.trades if inside(t.entry_time)]
    tickets = {t.ticket for t in trades}
    closed_at = {t.ticket: t.close_time for t in context.trades}
    days = {day: found for day, found in complete_days(context).items() if inside(day)}

    def falls_in(hit) -> bool:
        if hit.rule == "M06":
            return inside(hit.scope.day)
        if hit.rule == "M12":  # by its stop-out, whenever the trades were opened
            return inside(max(closed_at[t] for t in hit.scope.positions))
        return any(t in tickets for t in hit.scope.positions)

    hits = {rule: [] for rule in HIT_RULES}
    for hit in rules.results:
        if hit.rule in hits and falls_in(hit):
            hits[hit.rule].append(hit)

    view = labels.View(context, rules, trades, days, hits)
    found = {
        label.name: label
        for label in (
            labels.excessive_risk(view),
            labels.overtrading(view),
            labels.escalation_after_losses(view),
            labels.stop_out_redeposit_cycle(view),
            labels.disposition_pattern(view),
            labels.unstructured_trading(view),
        )
    }
    found["disciplined"] = labels.disciplined(view, found)
    notes = []
    if all(found[n].status == "shown" for n in TOGETHER):
        notes.append("Excessive risk, overtrading and escalation after losses appear together.")
    return Window(name, len(trades), labels.style(view), found, notes)


def build_profile(
    report: ParsedReport,
    ledger: Ledger,
    rule_report: RuleReport,
    config: RulesConfig,
    context: Context | None = None,
) -> Profile:
    """``context``: the shared trades of this report, if the caller has built them already."""
    context = context or build_context(report, ledger, config)
    months = sorted({(t.entry_time.year, t.entry_time.month) for t in context.trades})
    return Profile(
        config.version,
        _window("all", context, rule_report, None),
        [_window(f"{y}-{m:02d}", context, rule_report, (y, m)) for y, m in months],
        context.issues,
    )
