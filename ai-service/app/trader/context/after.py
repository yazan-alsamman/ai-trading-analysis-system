"""A01 and A02: what price did after the trade. Hindsight only: these are notes, never mistakes.

In-trade path: M1 bars opening strictly after the entry minute and strictly before the exit
minute. A01 looks at bars opening strictly after the exit minute. Buys are valued on the bid,
sells on the ask (bid + the bar's lowest spread).
"""

from datetime import datetime, timedelta

from app.trader.context.frames import Frames
from app.trader.context.models import HindsightNote
from app.trader.ledger import Level, Value
from app.trader.rules.context import Trade
from app.trader.rules.severity import is_estimated

MINUTE = timedelta(minutes=1)


def _minute(when: datetime) -> datetime:
    return when.replace(second=0, microsecond=0)


def _note(rule, t: Trade, context, outcome, levels, **fields) -> HindsightNote:
    return HindsightNote(
        rule, t.ticket, outcome, levels, is_estimated(levels),
        context.config.messages[rule].format(**fields), fields,
    )  # fmt: skip


def _favourable(t: Trade, bar) -> float:
    """The best price of a bar for the trade: bid high for a buy, ask low for a sell."""
    return bar.high if t.side == "buy" else bar.low + bar.spread


def _adverse(t: Trade, bar) -> float:
    return bar.low if t.side == "buy" else bar.high + bar.spread


def outcome_path(t: Trade, path: list, stop: Value) -> dict:
    """The best and worst the trade was while open, over the M1 bars of its path; in R when the
    stop is known and not at the entry."""
    sign = 1 if t.side == "buy" else -1
    best = max(sign * (_favourable(t, b) - t.entry_price) for b in path)
    worst = max(-sign * (_adverse(t, b) - t.entry_price) for b in path)
    result = {"bars": len(path), "mfe": round(max(best, 0.0), 5), "mae": round(max(worst, 0.0), 5)}
    risk = abs(t.entry_price - stop.value) if stop.value is not None else 0.0
    result["risk"] = round(risk, 5) if risk else None
    result["mfe_r"] = round(result["mfe"] / risk, 4) if risk else None
    result["mae_r"] = round(result["mae"] / risk, 4) if risk else None
    return result


def path_gap(entry_minute: datetime, exit_minute: datetime, path: list) -> str | None:
    """Why the M1 path between the entry minute and the exit minute (both excluded) is empty.

    "too_short": no whole minute lies between them, so no bar could exist. "no_candles": at least
    one whole minute lies between them but the candle source has no bar there. The two are never
    confused: the first is a property of the trade, the second of the data."""
    if path:
        return None
    if exit_minute - entry_minute <= MINUTE:
        return "not_assessable_too_short"
    return "not_assessable_no_candles"


def hindsight(
    t: Trade, context, frames: Frames, entry_utc: datetime, exit_utc: datetime | None, stop: Value
) -> tuple[list[HindsightNote], dict[str, str]]:
    """(notes, {rule: status code}) for A01 and A02."""
    notes: list[HindsightNote] = []
    status: dict[str, str] = {}
    if exit_utc is None or t.net is None:
        return notes, {"A01": "not_assessable_open_position", "A02": "not_assessable_open_position"}
    if t.close_reason == "close_by":  # the result of one position of a pair is an allocation
        return notes, {"A01": "not_assessable_close_by", "A02": "not_assessable_close_by"}
    if stop.value is None:
        return notes, {"A01": "not_assessable_no_stop", "A02": "not_assessable_no_stop"}
    if t.entry_price is None:
        return notes, {
            "A01": "not_assessable_no_entry_price",
            "A02": "not_assessable_no_entry_price",
        }
    s = context.config.context
    entry_minute, exit_minute = _minute(entry_utc), _minute(exit_utc)
    path = frames.m1(entry_minute + MINUTE, exit_minute)
    gap = path_gap(entry_minute, exit_minute, path)
    if gap:
        return notes, {"A01": gap, "A02": gap}

    sign = 1 if t.side == "buy" else -1
    risk = abs(t.entry_price - stop.value)
    levels = {"entry": t.level, "stop": stop.level, "path": Level.R}

    # A02: up at least 1R at best, closed at a loss. A path that stops where the data ends can
    # only prove "yes" (a lower bound of the best); it never proves "not triggered".
    best = max(sign * (_favourable(t, b) - t.entry_price) for b in path)
    triggered = t.net < 0 and risk and best >= s["a02_min_mfe_r"] * risk
    if triggered:
        notes.append(
            _note("A02", t, context, "found", levels, measured=best / risk, mfe=best, risk=risk)
        )
    elif t.net < 0 and frames.beyond_coverage(exit_minute):
        status["A02"] = "not_assessable_no_candles"

    # A01: closed by hand at a net profit, then price reached the original target before the stop
    p = t.position
    if t.close_reason == "manual_or_unknown" and t.net > 0 and p.close_price is not None and risk:
        target, target_level = p.initial_tp, levels["entry"]
        if p.sl_status == "initial_unknown":
            target, target_level = p.final_tp, Level.I
        if target is None:
            target, target_level = p.close_price + sign * s["a01_no_target_r"] * risk, Level.D
        if sign * (target - p.close_price) > 0:
            window = max(
                s["a01_window_factor"] * (exit_utc - entry_utc),
                timedelta(minutes=s["a01_window_min_minutes"]),
            )
            after = frames.m1(exit_minute + MINUTE, exit_utc + window)
            resolved = False
            for bar in after:
                reached = sign * (_favourable(t, bar) - target) >= 0
                stopped = sign * (_adverse(t, bar) - stop.value) <= 0
                if not (reached or stopped):
                    continue
                resolved = True  # the target or the stop came first: a real answer
                if reached and stopped:
                    outcome = "ambiguous"
                elif reached:
                    outcome = "found"
                else:
                    break
                found_levels = {**levels, "target": target_level}
                minutes = (bar.time - exit_minute) / MINUTE
                notes.append(
                    _note(
                        "A01",
                        t,
                        context,
                        outcome,
                        found_levels,
                        minutes=window / MINUTE,
                        reached_after=minutes,
                        target=target,
                    )  # fmt: skip
                )
                break
            if not resolved and frames.beyond_coverage(exit_utc + window):
                # nothing reached, but the window runs past the end of the data: not "no"
                status["A01"] = "not_assessable_no_candles"
    return notes, status
