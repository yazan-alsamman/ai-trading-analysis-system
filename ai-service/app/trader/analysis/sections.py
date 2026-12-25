"""The report's sections that do not draw anything: header, input summary, data quality, rules,
daily metrics, profile and the list of what could not be assessed."""

from collections import Counter
from datetime import datetime

from app.trader.analysis.serialize import plain, utc_text
from app.trader.analysis.versions import PARSER_VERSION, SCHEMA_VERSION
from app.trader.ledger import Ledger, RulesConfig
from app.trader.ledger.risk import floating_pnl
from app.trader.market import Market
from app.trader.news import Calendar
from app.trader.profile.models import Profile
from app.trader.report.models import Issue, ParsedReport
from app.trader.rules import RuleReport
from app.trader.rules.context import Context

MILESTONE_2 = {"value": None, "reason": "milestone 2"}


def header(generated_at: datetime, config: RulesConfig, calendar, sources) -> dict:
    return {
        "report_schema_version": SCHEMA_VERSION,
        "generated_at": utc_text(generated_at),
        "versions": {
            "parser": PARSER_VERSION,
            "rules_config": config.version,
            "calendar": calendar_version(calendar),
            "candle_source": sources.describe(),
        },
        "feature_set": MILESTONE_2,
        "label_definition": MILESTONE_2,
        "model": MILESTONE_2,
    }


def calendar_version(calendar: Calendar | None) -> dict | None:
    if calendar is None:
        return None
    return {
        "version": calendar.version,
        "coverage_from": calendar.coverage_from.isoformat(),
        "coverage_to": calendar.coverage_to.isoformat(),
    }


PORTAL_SOURCE = "broker_portal_export"


def input_summary(report: ParsedReport, source_format: str | None) -> dict:
    h = report.header
    portal = report.source == PORTAL_SOURCE  # the internal test path, not a product input
    times = sorted(d.time for d in report.deals if d.time is not None)
    return {
        "report_format": PORTAL_SOURCE if portal else source_format,
        "language_profile": None if portal else report.profile,
        "broker_company": h.company,
        "server": h.server,
        "period": {
            "first_deal": plain(times[0]) if times else None,
            "last_deal": plain(times[-1]) if times else None,
            "basis": "report server time, as written",
        },
        "currency": h.currency,
        "account_type": h.account_type,
        "margin_mode": h.margin_mode,
        "account_masked": h.account_masked,
        "counts": {
            "positions_closed": len(report.positions),
            "positions_open": len(report.open_positions),
            "orders": len(report.orders),
            "deals": len(report.deals),
            "balance_rows": len(report.balance_operations),
            "working_orders": len(report.working_orders),
        },
    }


def _issue(issue: Issue) -> dict:
    return {
        "code": issue.code,
        "severity": issue.severity,
        "section": issue.section,
        "row": issue.row,
        "message": issue.message,
    }


def data_quality(
    report: ParsedReport, ledger: Ledger, rules: RuleReport, context, trades: list[dict], sources
) -> dict:
    issues = [*report.issues, *ledger.issues, *rules.issues]
    chain = ledger.balance
    grades = Counter(t["offset"]["status"] for t in trades)
    contexts = Counter(t["at_entry"]["grade"] for t in trades)
    flow_categories = Counter(f.category for f in ledger.cash_flows)
    return {
        "issues": [_issue(i) for i in issues],
        "time_offsets": plain(ledger.time_offsets),
        "timestamp_grades": {
            "B": grades.get("resolved", 0),
            "C": grades.get("unresolved", 0),
            "basis": "B: the report's time offset is resolved from its own fills; C: unresolved",
        },
        "context_grades": {"B": contexts.get("B", 0), "C": contexts.get("C", 0)},
        "price_badges": dict(sorted(Counter(t["price_badge"] for t in trades).items(), key=str)),
        "balance_chain": {
            "status": chain.status,
            "ok": chain.ok,
            "anchor": plain(chain.anchor),
            "final": plain(chain.final),
        },
        "contract_sizes": plain([ledger.contract_sizes[s] for s in sorted(ledger.contract_sizes)]),
        "cash_flow_categories": dict(sorted(flow_categories.items())),
        "excluded": {
            "non_gold_positions": len(context.excluded),
            "positions_not_evaluated": sum(
                i.code == "position_not_evaluated" for i in context.issues
            ),
            "trades_without_resolved_offset": grades.get("unresolved", 0),
            "reasons": {
                "non_gold_positions": "gold positions only for rules; non-gold kept for equity",
                "positions_not_evaluated": "a position with missing cells",
                "trades_without_resolved_offset": "listed, not drawn: no chart data",
            },
        },
        "candle_source": sources.describe(),
    }


def rules_section(rules: RuleReport) -> tuple[dict, dict[int, list[str]]]:
    """The rules block, and the ids of the results that hit each position."""
    results, by_position = [], {}
    counter: Counter = Counter()
    for result in rules.results:
        counter[result.rule] += 1
        ident = f"{result.rule}#{counter[result.rule]}"
        results.append({"id": ident, **plain(result)})
        for ticket in result.scope.positions:
            by_position.setdefault(ticket, []).append(ident)
    block = {
        "config_version": rules.config_version,
        "timestamp_grade": rules.timestamp_grade,
        "calendar_version": rules.calendar_version,
        "results": results,
        "statuses": plain(rules.statuses),
        "stop_notes": plain(rules.stop_notes),
    }
    return block, by_position


def _equity_at(when: datetime, ctx: Context, market: Market | None, ledger: Ledger) -> dict:
    """The account's equity at a moment: the balance then, plus what the open gold positions
    were worth if there were any (level R), or a status when that cannot be known."""
    chain = ledger.balance
    before = [r for r in chain.rows if r.time is not None and r.time < when]
    base = before[-1].balance if before else chain.anchor
    if ctx.report.header.currency != "USD":
        return {"status": "not_assessable_non_usd", "equity": None, "level": None}
    if base.value is None:
        return {"status": "equity_unknown", "equity": None, "level": None}
    positions = [*ctx.report.positions, *ctx.report.open_positions]
    open_then = [
        p
        for p in positions
        if p.open_time is not None
        and p.open_time < when
        and (getattr(p, "close_time", None) is None or p.close_time > when)
    ]
    gold = [p for p in open_then if p.is_gold]
    if not open_then:
        return {"status": "ok", "equity": base.value, "level": base.level.name}
    quote = market.quote(when) if market and gold else None
    floating = None
    if gold and quote:
        deals = {d.ticket: (i, d) for i, d in enumerate(ctx.report.deals) if d.ticket is not None}
        floating = floating_pnl(gold, when, deals, ledger.contract_sizes, quote)
    if gold and floating is None:
        return {"status": "awaiting_floating_pnl", "equity": None, "level": None}
    equity = base.value + (floating or 0.0)
    level = "R" if gold else base.level.name
    if len(open_then) > len(gold):  # non-gold open: no prices for them
        return {"status": "estimated_non_gold_open", "equity": equity, "level": "E"}
    return {"status": "ok", "equity": equity, "level": level}


def daily_metrics(ctx: Context, market: Market | None, ledger: Ledger) -> dict:
    """Per report server day: gold entries, realised net result and the loss as a share of the
    capital exposed that day: equity at the start of the day plus external inflows during it (the
    design text says start equity only; see the config note)."""
    days: dict = {}
    for t in ctx.trades:
        days.setdefault(t.entry_time.date(), {"entries": 0, "net": 0.0, "closed": 0})[
            "entries"
        ] += 1
        if t.close_time is not None and t.net is not None:
            day = days.setdefault(t.close_time.date(), {"entries": 0, "net": 0.0, "closed": 0})
            day["net"] += t.net
            day["closed"] += 1
    rows = []
    for day in sorted(days):
        found = days[day]
        equity = _equity_at(datetime(day.year, day.month, day.day), ctx, market, ledger)
        net = round(found["net"], 2)
        inflows = round(
            sum(
                f.amount.value or 0.0
                for f in ledger.cash_flows
                if f.counts_as_redeposit and f.time is not None and f.time.date() == day
            ),
            2,
        )
        loss, denominator, loss_status = None, None, "ok"
        if equity["equity"] is None:
            loss_status = "equity_unavailable"
        else:
            denominator = round(equity["equity"] + inflows, 2)
            if denominator <= 0:
                loss_status = "denominator_not_positive"
            else:
                loss = round(max(0.0, -net) / denominator * 100, 4)
        rows.append(
            {
                "day": day.isoformat(),
                "entries": found["entries"],
                "closed_trades": found["closed"],
                "realised_net": net,
                "equity_at_start": {
                    "value": None if equity["equity"] is None else round(equity["equity"], 2),
                    "level": equity["level"],
                    "status": equity["status"],
                },
                "inflows_during_day": inflows,
                "loss_denominator": denominator,
                "loss_status": loss_status,
                "realised_loss_pct": loss,
            }
        )
    return {
        "basis": "gold positions; days are report server days; loss % is of start-of-day equity "
        "plus external inflows during the day",
        "provisional": True,
        "days": rows,
    }


def profile_section(profile: Profile) -> dict:
    """The profile as is, plus which unit each measure's minimum counts. Observations within a
    report day are not independent, so intervals resample whole days and every measure also
    reports ``n_effective`` (distinct days). The minimum counts days only where the design's unit
    is the day (the share of flagged days); elsewhere it stays the trade (or episode)."""
    block = plain(profile)
    units: dict[str, str] = {}
    for window in (profile.overall, *profile.months):
        for name, label in [("style", window.style), *window.labels.items()]:
            for metric in label.metrics:
                units[f"{name}: {metric.name}"] = metric.unit_basis
    block["evidence_units"] = dict(sorted(units.items()))
    return block


def insufficient_evidence(profile: Profile, rules: RuleReport, context_report) -> list[dict]:
    """Everything that could not be assessed, with what it needs. Rule and context statuses are
    grouped (one line per rule, status and need, with the number of positions)."""
    items = []
    for window in (profile.overall, *profile.months):
        windows_labels = [("style", window.style), *window.labels.items()]
        for name, label in windows_labels:
            if label.status in ("insufficient_evidence", "not_assessable"):
                items.append(
                    {
                        "source": "profile",
                        "window": window.name,
                        "item": name,
                        "status": label.status,
                        "needed": label.missing,
                    }
                )
            for metric in label.metrics:
                if metric.evidence in ("insufficient", "not_assessable"):
                    items.append(
                        {
                            "source": "profile",
                            "window": window.name,
                            "item": f"{name}: {metric.name}",
                            "status": metric.evidence,
                            "needed": [metric.missing] if metric.missing else [],
                        }
                    )
    grouped: Counter = Counter()
    for s in rules.statuses:
        grouped["rules", s.rule, s.status, s.needed] += 1
    if context_report is not None:
        for s in context_report.statuses:
            grouped["context", s.rule, s.status, s.needed] += 1
    for (source, rule, status, needed), count in sorted(grouped.items()):
        items.append(
            {
                "source": source,
                "window": "all",
                "item": rule,
                "status": status,
                "needed": [needed] if needed else [],
                "positions": count,
            }
        )
    return items
