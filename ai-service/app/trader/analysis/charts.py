"""The embedded candle windows: for each trade, its display timeframe and the one above it, as
merged ranges around the trades (overlapping windows are stored once)."""

from datetime import datetime, timedelta

from app.trader.analysis.serialize import utc_text
from app.trader.context.frames import EPOCH, MINUTES, Frames
from app.trader.context.models import TradeContext
from app.trader.rules.context import Context, Trade

ROLES = ("display", "higher")


def step_of(tf: str) -> timedelta:
    return timedelta(minutes=MINUTES[tf])


def _range(t: Trade, ctx: Context, tf: str, s: dict) -> tuple[datetime, datetime] | None:
    entry = ctx.entry_utc(t.entry_time)
    if entry is None:
        return None
    exit_utc = ctx.entry_utc(t.close_time) if t.close_time else None
    if exit_utc is None:  # open: to the report's own time if it has one, else a little past entry
        stamp = ctx.report.header.report_date_local
        exit_utc = ctx.entry_utc(stamp) if stamp and stamp > t.entry_time else entry
    step = step_of(tf)
    return entry - s["chart_pad_before_bars"] * step, exit_utc + s["chart_pad_after_bars"] * step


def build_windows(
    ctx: Context, contexts: dict[int, TradeContext], frames: Frames, s: dict
) -> tuple[list[dict], dict[tuple[int, str], str | None]]:
    """(windows, {(ticket, role): window id or None}). A trade whose offset is unresolved has no
    window."""
    wanted: dict[str, list[tuple[datetime, datetime, int, str]]] = {}
    for t in ctx.trades:
        tc = contexts[t.ticket]
        tfs = {"display": tc.display_timeframe, "higher": tc.higher_timeframes[0]}
        for role, tf in tfs.items():
            span = _range(t, ctx, tf, s)
            if span:
                wanted.setdefault(tf, []).append((*span, t.ticket, role))

    windows: list[dict] = []
    refs: dict[tuple[int, str], str | None] = {
        (t.ticket, r): None for t in ctx.trades for r in ROLES
    }
    for tf in sorted(wanted, key=lambda name: MINUTES[name]):
        longest = s["chart_max_window_bars"] * step_of(tf)
        groups: list[list] = []
        for item in sorted(wanted[tf], key=lambda i: (i[0], i[1], i[2], i[3])):
            if (
                groups
                and item[0] <= groups[-1][1]
                and max(item[1], groups[-1][1]) - groups[-1][0] <= longest
            ):
                groups[-1][1] = max(groups[-1][1], item[1])
                groups[-1][2].append(item)
            else:
                groups.append([item[0], item[1], [item]])
        for start, end, members in groups:
            truncated = end - start > longest
            if truncated:
                end = start + longest
            bars = frames.bars_between(tf, start, end)
            partial = frames.beyond_coverage(end)
            if not bars:
                continue
            ident = f"{tf}-{sum(w['timeframe'] == tf for w in windows) + 1:03d}"
            digits = s["price_digits"]
            windows.append(
                {
                    "id": ident,
                    "timeframe": tf,
                    "from_utc": utc_text(start),
                    "to_utc": utc_text(end),
                    "truncated": truncated,
                    "status": "partial_candles" if partial else "ok",
                    "bars": len(bars),
                    "t": [int((frames.to_utc(b.start) - EPOCH).total_seconds()) for b in bars],
                    "o": [round(b.open, digits) for b in bars],
                    "h": [round(b.high, digits) for b in bars],
                    "l": [round(b.low, digits) for b in bars],
                    "c": [round(b.close, digits) for b in bars],
                }
            )
            for _, _, ticket, role in members:
                refs[ticket, role] = ident
    return windows, refs


def candle_status(
    t: Trade, ctx: Context, tc: TradeContext, frames: Frames, refs: dict, s: dict
) -> str:
    """ "ok", "partial_candles" (the chart's range runs past the end of the data, so only the
    covered part is drawn), "no_candles" (nothing of it is covered) or "unresolved_offset"."""
    span = _range(t, ctx, tc.display_timeframe, s)
    if span is None:
        return "unresolved_offset"
    if refs[t.ticket, "display"] is None:
        return "no_candles"
    return "partial_candles" if frames.beyond_coverage(span[1]) else "ok"
