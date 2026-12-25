"""Per-trade chart data (component 2a): one entry per gold position, and a short list of the
non-gold ones."""

from datetime import datetime

from app.trader.analysis.serialize import plain, utc_text
from app.trader.context.models import AFTER, AT_ENTRY, TradeContext
from app.trader.ledger import Ledger
from app.trader.report.models import Deal, OpenPosition
from app.trader.rules.context import Context, Trade

CLOSE_REASONS = {
    "sl": "stop",
    "tp": "target",
    "stop_out": "stop_out",
    "manual_or_unknown": "manual",
    "close_by": "close_by",
}
CHANGED = "changed during the trade, time unknown"


def _utc(ctx: Context, when: datetime | None) -> datetime | None:
    return ctx.entry_utc(when) if when else None


def _deals(ctx: Context, tickets, deals: dict[int, Deal]) -> list[dict]:
    out = []
    for ticket in tickets:
        d = deals.get(ticket)
        if d is None:
            continue
        out.append(
            {
                "deal": d.ticket,
                "time_utc": utc_text(_utc(ctx, d.time)),
                "time_report": plain(d.time),
                "price": d.price,
                "volume": d.volume,
            }
        )
    return out


def _level(initial, final, status, entry_utc, exit_utc, is_open) -> dict:
    """A stop or target: its first price over the whole trade, and a changed one dashed, ending
    at the exit with an unknown start."""
    if status == "initial_unknown":
        initial = None
    first = None
    if initial is not None:
        first = {"price": initial, "from_utc": utc_text(entry_utc), "to_utc": utc_text(exit_utc)}
    last = None
    if final is not None and final != initial:
        last = {
            "price": final,
            "from": "unknown",
            "to_utc": utc_text(exit_utc),
            "dashed": True,
            "note": CHANGED if initial is not None else "only the final level is known",
        }
    return {"initial": first, "final": last, "to_open_position": is_open}


def _offset(ctx: Context, ledger: Ledger, t: Trade) -> dict:
    day = t.entry_time.date()
    period = next((p for p in ledger.time_offsets if p.start <= day < p.end), None)
    if period is not None and period.offset is not None:
        return {"status": "resolved", "offset_hours": period.offset, "reason": None}
    reason = (
        period.note if period is not None and period.note else "no offset estimate for this date"
    )
    return {"status": "unresolved", "offset_hours": None, "reason": reason}


def trade_entry(
    t: Trade, tc: TradeContext, ctx: Context, ledger: Ledger, rule_ids: list[str],
    windows: dict[str, str | None], deals: dict[int, Deal],
) -> dict:  # fmt: skip
    p = t.position
    is_open = isinstance(p, OpenPosition)
    entry_utc, exit_utc = _utc(ctx, t.entry_time), _utc(ctx, t.close_time)
    offset = _offset(ctx, ledger, t)
    entries = _deals(ctx, p.entry_deals, deals) or [
        {
            "deal": None,
            "time_utc": utc_text(entry_utc),
            "time_report": plain(t.entry_time),
            "price": p.open_price,
            "volume": p.volume,
        }
    ]
    exits = [] if is_open else _deals(ctx, p.exit_deals, deals)
    if not is_open and not exits and p.close_time is not None:
        exits = [
            {
                "deal": None,
                "time_utc": utc_text(exit_utc),
                "time_report": plain(p.close_time),
                "price": p.close_price,
                "volume": p.volume,
            }
        ]
    entry_quality = {"value": None, "status": "model_not_available_milestone_2"}
    return {
        "position": t.ticket,
        "side": t.side,
        "symbol": p.symbol,
        "volume": p.volume,
        "close_reason": None if is_open else CLOSE_REASONS[t.close_reason],
        "is_open": is_open,
        "entries": entries,
        "exits": exits,
        "stop": _level(p.initial_sl, p.final_sl, p.sl_status, entry_utc, exit_utc, is_open),
        "target": _level(
            p.initial_tp,
            getattr(p, "final_tp", getattr(p, "tp", None)),
            p.sl_status,
            entry_utc,
            exit_utc,
            is_open,
        ),  # fmt: skip
        "timeframes": {
            "display": tc.display_timeframe,
            "higher": tc.higher_timeframes[0],
            "basis": tc.timeframe_basis,
        },
        "candle_windows": windows,
        "offset": offset,
        "price_badge": tc.price_badge,
        "rule_references": rule_ids,
        "at_entry": {
            "grade": tc.grade,
            "grade_notes": tc.grade_notes,
            "results": plain([r for r in tc.results]),
            "statuses": plain([s for s in tc.statuses if s.rule in AT_ENTRY]),
            "entry_quality": entry_quality,
        },
        "after_the_trade": {
            "notes": plain(tc.notes),
            "statuses": plain([s for s in tc.statuses if s.rule in AFTER]),
            "outcome_path": tc.outcome_path,
        },
    }


def other_symbols(ctx: Context) -> list[dict]:
    """Non-gold positions: symbol, times and realised result; no chart, no rules."""
    out = []
    wanted = set(ctx.excluded)
    for p in [*ctx.report.positions, *ctx.report.open_positions]:
        if p.ticket in wanted:
            is_open = isinstance(p, OpenPosition)
            net = None if is_open else p.net_pnl
            out.append(
                {
                    "position": p.ticket,
                    "symbol": p.symbol,
                    "opened_report": plain(p.open_time),
                    "closed_report": None if is_open else plain(p.close_time),
                    "is_open": is_open,
                    "realised_net": net,
                    "floating": plain(p.profit) if is_open else None,
                }
            )
    return sorted(out, key=lambda r: (r["opened_report"] or "", r["position"]))
