"""``analyse``: report bytes to the report JSON (schema v1). The function the analysis job
calls. Stateless and pure apart from reading the candle source it is given; the generation time
is passed in, so the same input gives the same output."""

from dataclasses import dataclass
from datetime import UTC, datetime

from app.analysis import charts, sections, trades
from app.analysis.serialize import plain
from app.context import evaluate_context
from app.context.frames import Frames
from app.ledger import RulesConfig, build_ledger
from app.market import CandleSource, build_market
from app.news import Calendar
from app.profile import build_profile
from app.report import ParsedReport, parse_report
from app.rules import evaluate_rules
from app.rules.context import build_context

CLOCK_METHOD = "server clock measured weekly from the daily gold reopen (18:00 New York)"


@dataclass
class Sources:
    """The outside data: candles (read only through the CandleSource interface) and the
    calendar. Either may be missing; what needs it then says so instead of guessing."""

    candles: CandleSource | None
    calendar: Calendar | None = None
    candle_source_name: str = "none"

    def describe(self) -> dict:
        clock = getattr(self.candles, "clock", None)
        return {
            "name": self.candle_source_name,
            "offset_table_method": CLOCK_METHOD if clock is not None else None,
            "offset_table_periods": len(clock.periods) if clock is not None else None,
            "offset_table_unexplained_changes": len(clock.unexplained)
            if clock is not None
            else None,
        }


class _NoCandles(CandleSource):
    def __init__(self, settings: dict) -> None:
        super().__init__(settings)

    def _read(self, start_utc, end_utc):
        return []


def analyse(
    file_bytes: bytes, sources: Sources, config: RulesConfig, generated_at: datetime | None = None
) -> dict:
    """Parse an official MT5 report (html or xlsx) and analyse it. Raises ReportParseError."""
    parsed = parse_report(file_bytes)
    fmt = "xlsx" if file_bytes[:2] == b"PK" else "html"
    return analyse_report(parsed, sources, config, generated_at, fmt)


def analyse_report(
    parsed: ParsedReport,
    sources: Sources,
    config: RulesConfig,
    generated_at: datetime | None = None,
    source_format: str | None = None,
) -> dict:
    """The same from an already parsed report (an internal entry point: tests, other tools)."""
    when = generated_at or datetime.now(UTC).replace(tzinfo=None)
    candles = sources.candles or _NoCandles(config.market)
    market = build_market(parsed, candles, config.market) if sources.candles else None
    ledger = build_ledger(parsed, config, market)
    rules = evaluate_rules(parsed, ledger, config, sources.calendar)
    profile = build_profile(parsed, ledger, rules, config)
    context_report = evaluate_context(parsed, ledger, candles, config)
    ctx = build_context(parsed, ledger, config, sources.calendar)

    contexts = {t.ticket: t for t in context_report.trades}
    frames = Frames(candles, config.market["reference_timezone"], config.context)
    windows, refs = charts.build_windows(ctx, contexts, frames, config.report)
    rules_block, rule_ids = sections.rules_section(rules)
    deals = {d.ticket: d for d in parsed.deals if d.ticket is not None}
    trade_list = [
        trades.trade_entry(
            t,
            contexts[t.ticket],
            ctx,
            ledger,
            rule_ids.get(t.ticket, []),
            {role: refs[t.ticket, role] for role in charts.ROLES},
            deals,
        )  # fmt: skip
        for t in ctx.trades
    ]
    for entry, t in zip(trade_list, ctx.trades, strict=True):
        entry["candle_status"] = charts.candle_status(
            t, ctx, contexts[t.ticket], frames, refs, config.report
        )
    return plain(
        {
            "header": sections.header(when, config, sources.calendar, sources),
            "input_summary": sections.input_summary(parsed, source_format),
            "data_quality": sections.data_quality(parsed, ledger, rules, ctx, trade_list, sources),
            "rules": rules_block,
            "daily_metrics": sections.daily_metrics(ctx, market, ledger),
            "profile": sections.profile_section(profile),
            "trades": trade_list,
            "other_symbols": trades.other_symbols(ctx),
            "candles": {"windows": windows},
            "insufficient_evidence": sections.insufficient_evidence(profile, rules, context_report),
        }
    )


def dumps(report: dict) -> str:
    """The report as compact, stable JSON text."""
    import json

    return json.dumps(report, separators=(",", ":"), ensure_ascii=False)
