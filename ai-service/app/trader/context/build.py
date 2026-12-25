"""``evaluate_context``: component 2b. Pure; candles are read only through ``CandleSource``."""

from datetime import datetime, timedelta

from app.trader.context import at_entry
from app.trader.context.after import hindsight, outcome_path, path_gap
from app.trader.context.at_entry import ABOVE, SpreadHistory, display_timeframe
from app.trader.context.frames import Frames
from app.trader.context.indicators import trend
from app.trader.context.models import (
    AFTER,
    AT_ENTRY,
    ContextReport,
    ContextStatus,
    TradeContext,
)
from app.trader.ledger import Ledger, Level, RulesConfig
from app.trader.market.candles import CandleSource
from app.trader.market.schedule import trading_minutes
from app.trader.report.models import ParsedReport
from app.trader.rules.context import Context, Trade, build_context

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
        # past the end of the data is missing data; a minute inside it with no bar is a closure
        return ("no_candles" if frames.beyond_coverage(minute + MINUTE) else "no_bar"), None
    bar = bars[0]
    spread = bar.spread if t.side == "buy" else 0.0
    inside = bar.low + spread - tolerance <= t.entry_price <= bar.high + spread + tolerance
    return ("ok" if inside else "fill_outside_fxpro_range"), bar


def missing_before_entry(frames: Frames, entry_utc: datetime, s: dict, market: dict) -> bool:
    """Whether the candles right before an entry are missing (not merely a closed market).

    Missing when EITHER the source ends before the entry minute (a), OR the last closed M1 bar
    is older than ``max_bar_age_minutes`` TRADING minutes (b) and the source has no bar in the
    entry minute (so nothing shows the gap was a closure). Daily break and weekend are not
    trading time; a holiday gap after which bars are back by the entry minute is a closure.
    (The older rule "no bar within 30 minutes either side" is gone: it looked at bars after
    the entry and (a)+(b) cover what it caught.)"""
    minute = entry_utc.replace(second=0, microsecond=0)
    bounds = frames.source.bounds()
    if bounds is not None and bounds[1] < minute:
        return True  # (a)
    last = frames.previous_m1(minute)
    if last is None:
        return bounds is not None  # nothing before the entry in the look-back
    if trading_minutes(last.time + MINUTE, minute, market) <= s["max_bar_age_minutes"]:
        return False
    # KNOWN LIMITATION: a hole inside open hours that ends exactly at the entry minute (a bar is
    # there) is read as a market closure, because a holiday or early close looks the same.
    # To revisit with the team's live feed, which can tell the two apart.
    return not frames.m1(minute, minute + MINUTE)  # (b)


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
    if frames.beyond_coverage(exit_minute):  # the path stops where the data ends
        return {"status": "not_assessable_no_candles"}
    return {"status": "ok", **outcome_path(t, path, t.risk.risk_stop)}


def evaluate_context(
    report: ParsedReport,
    ledger: Ledger,
    candles: CandleSource,
    config: RulesConfig,
    context: Context | None = None,
) -> ContextReport:
    """``context``: the shared trades of this report, if the caller has built them already."""
    context = context or build_context(report, ledger, config)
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
        if missing_before_entry(frames, entry_utc, s, config.market):
            trade.grade_notes.append("candles missing before entry")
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
        if not entry_bars and frames.beyond_coverage(minute + MINUTE):
            status(trade, ("C05",), "not_assessable_no_candles")
        elif not entry_bars or entry_bars[0].spread <= 0:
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
