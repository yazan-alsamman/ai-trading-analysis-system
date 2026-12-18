"""``evaluate_context``: component 2b. Pure; candles are read only through ``CandleSource``."""

from datetime import timedelta

from app.context import at_entry
from app.context.after import hindsight, outcome_path, path_gap
from app.context.at_entry import ABOVE, SpreadHistory, display_timeframe
from app.context.frames import Frames
from app.context.indicators import trend
from app.context.models import (
    AFTER,
    AT_ENTRY,
    ContextReport,
    ContextStatus,
    TradeContext,
)
from app.ledger import Ledger, Level, RulesConfig
from app.market.candles import CandleSource
from app.report.models import ParsedReport
from app.rules.context import Trade, build_context

MINUTE = timedelta(minutes=1)


def _hold(t: Trade, context) -> timedelta:
    end = t.close_time
    if end is None:
        times = [d.time for d in context.report.deals if d.time is not None]
        end = context.report.header.report_date_local or (max(times) if times else t.entry_time)
    return max(end - t.entry_time, timedelta(0))


def _badge(t: Trade, frames: Frames, entry_utc, tolerance: float):
    """The fill against the FxPro bar of its minute: sells the bid range, buys bid + spread."""
    minute = entry_utc.replace(second=0, microsecond=0)
    bars = frames.m1(minute, minute + MINUTE)
    if not bars or t.entry_price is None:
        return "no_bar", None
    bar = bars[0]
    spread = bar.spread if t.side == "buy" else 0.0
    inside = bar.low + spread - tolerance <= t.entry_price <= bar.high + spread + tolerance
    return ("ok" if inside else "fill_outside_fxpro_range"), bar


def status(trade: TradeContext, rules, code, needed="") -> None:
    trade.statuses += [ContextStatus(r, trade.ticket, code, needed) for r in rules]


def _outcome_path(t: Trade, frames: Frames, entry_utc, exit_utc) -> dict:
    """How far price went for and against the trade while it was open (hindsight)."""
    if exit_utc is None or t.net is None:
        return {"status": "not_assessable_open_position"}
    if t.entry_price is None:
        return {"status": "not_assessable_no_entry_price"}
    entry_minute = entry_utc.replace(second=0, microsecond=0)
    exit_minute = exit_utc.replace(second=0, microsecond=0)
    path = frames.m1(entry_minute + MINUTE, exit_minute)
    gap = path_gap(entry_minute, exit_minute, path)
    if gap:
        return {"status": gap}
    return {"status": "ok", **outcome_path(t, path, t.risk.risk_stop)}


def evaluate_context(
    report: ParsedReport, ledger: Ledger, candles: CandleSource, config: RulesConfig
) -> ContextReport:
    context = build_context(report, ledger, config)
    s = config.context
    frames = Frames(candles, config.market["reference_timezone"], s)
    spreads = SpreadHistory(frames, s)
    out: list[TradeContext] = []
    for t in context.trades:
        display = display_timeframe(_hold(t, context), s)
        higher = ABOVE[display]
        entry_utc = context.entry_utc(t.entry_time)
        trade = TradeContext(t.ticket, display, "inferred", higher, "C", [], None)
        out.append(trade)

        if entry_utc is None:
            trade.grade_notes.append("the time offset is unresolved")
            status(
                trade, AT_ENTRY + AFTER, "unavailable_offset_unresolved", "a resolved time offset"
            )
            continue

        # bars closed at entry, for the display timeframe and the two above it
        bars = {
            tf: frames.closed_bars(tf, entry_utc, s["warmup_bars"]) for tf in (display, *higher)
        }
        for tf, found in bars.items():
            trade.grade_notes += at_entry.completeness(tf, found, s)
        around = timedelta(minutes=s["no_candles_minutes"])
        if not frames.m1(entry_utc - around, entry_utc + around):
            # the warm-up bars may all be old: the candle file may simply end before this trade
            trade.grade_notes.append(f"no candles within {s['no_candles_minutes']} minutes")
        trade.grade = "B" if not trade.grade_notes else "C"
        trade.price_badge, _ = _badge(t, frames, entry_utc, config.market["offset_price_tolerance"])
        badge = trade.price_badge

        # C01-C04 need grade B: the indicators need all their bars
        if trade.grade == "C":
            status(
                trade, ("C01", "C02", "C03", "C04"), "insufficient_context_grade", "grade B bars"
            )
        else:
            trends = {tf: trend(bars[tf], s) for tf in higher}
            if None in trends.values():
                status(
                    trade, ("C01",), "insufficient_context_grade", "enough bars for the indicators"
                )
            else:
                found = at_entry.against_trend(t, context, trends, display, higher, badge)
                trade.results += [found] if found else []
            found, code = at_entry.stop_distance(t, context, bars[display], display, badge)
            if code:
                status(trade, ("C02", "C03"), code)
            trade.results += [found] if found else []
            found = at_entry.extended_move(t, context, bars[display], display, badge)
            trade.results += [found] if found else []

        # C05: the entry minute's own lowest spread against its usual top level for the hour
        minute = entry_utc.replace(second=0, microsecond=0)
        entry_bars = frames.m1(minute, minute + MINUTE)
        if not entry_bars or entry_bars[0].spread <= 0:
            status(trade, ("C05",), "not_assessable_no_spread")
        else:
            top, days = spreads.top(entry_utc)
            if top is None:
                status(
                    trade,
                    ("C05",),
                    "insufficient_evidence",
                    f"{s['c05_min_days']} trading days of spreads",
                )
            elif entry_bars[0].spread > top:
                trade.results.append(
                    at_entry._result(
                        "C05",
                        t,
                        context,
                        {"spread": Level.R, "entry": t.level},
                        badge,
                        measured=entry_bars[0].spread,
                        threshold=top,
                        days=days,
                        note=at_entry.SPREAD_NOTE,
                    )  # fmt: skip
                )

        exit_utc = context.entry_utc(t.close_time) if t.close_time else None
        trade.outcome_path = _outcome_path(t, frames, entry_utc, exit_utc)
        notes, codes = hindsight(t, context, frames, entry_utc, exit_utc, t.risk.risk_stop)
        trade.notes += notes
        for rule, code in codes.items():
            status(trade, (rule,), code)
    return ContextReport(config.version, out)
