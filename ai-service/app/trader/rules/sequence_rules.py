"""M06-M13: how the entries follow each other and the results before them."""

from datetime import date, datetime, timedelta
from statistics import median, quantiles

from app.trader.ledger import Level
from app.trader.market.schedule import trading_minutes
from app.trader.rules.context import Context, Outcome, Trade, on
from app.trader.rules.models import Scope, Severity

EPSILON = 1e-9


def complete_days(context: Context) -> dict[date, list[Trade]]:
    """The entries of each day that was over when the report was made."""
    days: dict[date, list[Trade]] = {}
    for t in context.trades:
        days.setdefault(t.entry_time.date(), []).append(t)
    # The export day may not be over. Without a report date, assume it is that day.
    times = [d.time for d in context.report.deals if d.time is not None]
    exported = context.report.header.report_date_local
    if times and (exported is None or exported.date() == max(times).date()):
        days.pop(max(times).date(), None)
    return days


def daily_count(context: Context) -> Outcome:
    """M06: entries in a day far above the trader's own median."""
    outcome = Outcome("M06")
    multiple = context.config.rules["m06_median_multiple"]
    days = complete_days(context)
    if not days:
        outcome.status("insufficient_evidence", (), "at least one complete day with entries")
        return outcome

    usual = median(len(trades) for trades in days.values())
    for day, trades in sorted(days.items()):
        outcome.qualifying.update(t.ticket for t in trades)
        if len(trades) > multiple * usual:
            outcome.hit(
                context,
                Scope("day", tuple(t.ticket for t in trades), day),
                {f"position {t.ticket}": t.level for t in trades},
                "behavioural_warning",
                measured=len(trades),
                threshold=multiple * usual,
                provisional=True,
                multiple=multiple,
                median=usual,
            )
    return outcome


def bursts(context: Context) -> Outcome:
    """M07: many entries in a short window; overlapping windows are one burst."""
    outcome = Outcome("M07")
    minimum = context.config.rules["m07_min_entries"]
    minutes = context.config.rules["m07_window_minutes"]
    trades, window = context.trades, timedelta(minutes=minutes)
    outcome.qualifying.update(t.ticket for t in trades)

    spans: list[list[int]] = []  # [first, last] indexes
    end = 0
    for start, first in enumerate(trades):
        while end < len(trades) and trades[end].entry_time - first.entry_time <= window:
            end += 1
        if end - start >= minimum:
            if spans and start <= spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], end - 1)
            else:
                spans.append([start, end - 1])
    for first, last in spans:
        burst = trades[first : last + 1]
        outcome.hit(
            context,
            Scope("burst", tuple(t.ticket for t in burst)),
            {f"position {t.ticket}": t.level for t in burst},
            "behavioural_warning",
            measured=len(burst),
            threshold=minimum,
            minutes=minutes,
        )
    return outcome


def news(context: Context) -> Outcome:
    """M08: an entry within a few minutes of a scheduled High-impact US release (both ends
    included). Needs the entry in UTC, so a resolved offset (timestamp grade B), and the
    calendar's coverage; without either it says so instead of guessing."""
    outcome = Outcome("M08")
    minutes = context.config.rules["m08_window_minutes"]
    calendar = context.calendar
    for t in context.trades:
        when = context.entry_utc(t.entry_time)
        if when is None:
            outcome.status("unavailable_offset_unresolved", (t.ticket,), "a resolved time offset")
            continue
        if calendar is None or not calendar.covers(when):
            outcome.status(
                "unavailable_no_calendar_coverage", (t.ticket,), "a calendar for the date"
            )
            continue
        outcome.qualifying.add(t.ticket)
        for event in calendar.near(when, minutes, importance="High"):
            gap = (when - event.time_utc).total_seconds() / 60  # negative: before the release
            outcome.hit(
                context,
                on(t),
                {"entry": t.level, "offset": Level.R, "calendar": Level.P},
                "context_warning",
                measured=gap,
                threshold=minutes,
                event_code=event.code,
                event_name=event.name,
                event_time_utc=event.time_utc,
                calendar_version=calendar.version,
                direction="before" if gap < 0 else "after",
            )
    return outcome


def bigger_after_loss(context: Context) -> Outcome:
    """M09: the first entry after a losing close is soon and much bigger."""
    outcome = Outcome("M09")
    ratio = context.config.rules["m09_lot_ratio"]
    window = timedelta(minutes=context.config.rules["m09_window_minutes"])
    found: dict[int, tuple[float, Trade, Trade]] = {}  # entry ticket -> the largest increase
    for loser in context.closes():
        if loser.net >= 0:
            continue
        entry = context.first_entry_after(loser.close_time)
        if entry is None or entry.entry_time - loser.close_time > window:
            continue
        outcome.qualifying.add(entry.ticket)
        times = entry.lots / loser.lots
        if times >= ratio - EPSILON and times > found.get(entry.ticket, (0,))[0]:
            found[entry.ticket] = (times, entry, loser)
    for times, entry, loser in found.values():
        outcome.hit(
            context,
            on(entry),
            {"entry": entry.level, "losing trade": loser.level},
            "behavioural_warning",
            measured=times,
            threshold=ratio,
            losing_position=loser.ticket,
        )
    return outcome


def doubling_chain(context: Context) -> Outcome:
    """M10: size up, entry after entry, each time after a loss."""
    outcome = Outcome("M10")
    minimum = context.config.rules["m10_min_chain"]
    closes = context.closes()
    chain: list[Trade] = []
    previous: Trade | None = None
    for t in context.trades:
        outcome.qualifying.add(t.ticket)
        before = [c for c in closes if c.close_time < t.entry_time]
        increase = (
            previous is not None
            and t.lots > previous.lots + EPSILON
            and bool(before)
            and before[-1].net < 0
        )
        chain = [*chain, t] if increase else []
        if len(chain) >= minimum:
            outcome.hit(
                context,
                on(t),
                {f"position {c.ticket}": c.level for c in chain},
                "objective_error",
                measured=len(chain),
                threshold=minimum,
                chain=tuple(c.ticket for c in chain),
            )
        previous = t
    return outcome


def after_losing_streak(context: Context) -> Outcome:
    """M11: after several losses in a row, a hurried or bigger next entry."""
    outcome = Outcome("M11")
    needed = context.config.rules["m11_losing_streak"]
    percentile = context.config.rules["m11_gap_percentile"]
    closes = context.closes()
    following = [(c, context.first_entry_after(c.close_time)) for c in closes]
    gaps = [(e.entry_time - c.close_time).total_seconds() for c, e in following if e]
    if not gaps:
        return outcome
    usual_fast = (
        quantiles(gaps, n=100, method="inclusive")[percentile - 1] if len(gaps) > 1 else gaps[0]
    )

    streak = 0
    after: dict[int, tuple[Trade, Trade, int]] = {}  # entry ticket -> the latest loss before it
    for close, entry in following:
        streak = streak + 1 if close.net < 0 else 0
        if streak >= needed and entry:
            after[entry.ticket] = (entry, close, streak)
    limit = timedelta(hours=context.config.rules["m11_max_gap_hours"])
    for entry, loser, length in after.values():
        outcome.qualifying.add(entry.ticket)
        gap = (entry.entry_time - loser.close_time).total_seconds()
        # an entry after an overnight or weekend pause is not an impulsive reaction
        if gap > limit.total_seconds():
            continue
        closed = _closure_between(context, loser.close_time, entry.entry_time)
        if closed:
            continue
        faster, bigger = gap < usual_fast, entry.lots > loser.lots + EPSILON
        if faster or bigger:
            outcome.hit(
                context,
                on(entry),
                {"entry": entry.level, "losing trade": loser.level},
                "behavioural_warning",
                measured=length,
                threshold=needed,
                gap_seconds=gap,
                fast_gap_seconds=usual_fast,
                faster=faster,
                bigger=bigger,
                max_gap_hours=context.config.rules["m11_max_gap_hours"],
                closure_checked=closed is not None,
            )
    return outcome


def _closure_between(context: Context, start: datetime, end: datetime) -> bool | None:
    """Whether a scheduled closure (the daily break or the weekend) lies between two report
    times; None when that cannot be told (no resolved clock offset: only the time limit applies)."""
    first, last = context.entry_utc(start), context.entry_utc(end)
    if first is None or last is None:
        return None
    minutes = (last - first) / timedelta(minutes=1)
    return trading_minutes(first, last, context.config.market) < int(minutes)


def _stop_out_events(trades: list[Trade], gap: timedelta) -> list[list[Trade]]:
    """Stop-out closes, each within ``gap`` of the one before it, are one event."""
    stopped = sorted(
        (t for t in trades if t.close_reason == "stop_out" and t.close_time),
        key=lambda t: (t.close_time, t.ticket),
    )
    events: list[list[Trade]] = []
    for t in stopped:
        if events and t.close_time - events[-1][-1].close_time <= gap:
            events[-1].append(t)
        else:
            events.append([t])
    return events


def redeposit_after_stop_out(context: Context) -> Outcome:
    """M12: money added soon after a stop-out event. Every event so followed is one cycle."""
    outcome = Outcome("M12")
    hours = context.config.rules["m12_redeposit_hours"]
    critical = context.config.rules["m12_critical_cycle"]
    gap = timedelta(minutes=context.config.rules["m12_event_gap_minutes"])
    outcome.qualifying.update(t.ticket for t in context.trades if t.close_time is not None)
    deposits = sorted(
        (f for f in context.ledger.cash_flows if f.counts_as_redeposit and f.time),
        key=lambda f: f.time,
    )
    cycle = 0
    for event in _stop_out_events(context.trades, gap):
        last = event[-1].close_time
        deposit = next(
            (f for f in deposits if timedelta(0) <= f.time - last <= timedelta(hours=hours)), None
        )
        if deposit is None:
            continue
        cycle += 1
        base = Severity[context.config.severity["M12"].upper()]
        outcome.hit(
            context,
            on(*event),
            {
                **{f"position {t.ticket}": t.level for t in event},
                "deposit": deposit.amount.level,
                "deposit category": deposit.category_level,
            },
            "objective_error",
            measured=(deposit.time - last).total_seconds() / 3600,
            threshold=hours,
            band=Severity.CRITICAL if cycle >= critical else base,
            cycle=cycle,
            deposit_deal=deposit.deal,
        )
    return outcome


def adding_to_a_loser(context: Context) -> Outcome:
    """M13: a second trade the same way after price moved against the first one.

    The fills decide, and only a strictly worse fill is a hit (buy: the new ask below the old
    entry; sell: the new bid above it). A better or equal fill is never one, whatever the last
    candle suggests: the gap is within broker and spread differences. At the same price the old
    trade is down by the spread alone, as every trade is just after entry.
    """
    outcome = Outcome("M13")
    usd = context.report.header.currency == "USD"
    for index, t in enumerate(context.trades):
        # trades are in entry order, so those before this one were opened before it
        older = [
            o
            for o in context.trades[:index]
            if o.side == t.side and (o.close_time is None or o.close_time > t.entry_time)
        ]
        if not older:
            continue
        if not usd:
            outcome.status("not_assessable_non_usd", (t.ticket,))
            continue
        direction = 1 if t.side == "buy" else -1
        # how far the new fill is in each older trade's favour; None: a price is missing
        gains = [
            (
                o,
                None
                if t.entry_price is None or o.entry_price is None
                else round(direction * (t.entry_price - o.entry_price), 8),
            )
            for o in older
        ]
        losing = [o for o, gain in gains if gain is not None and gain < 0]
        if losing:
            outcome.qualifying.add(t.ticket)
            outcome.hit(
                context,
                on(t),
                {
                    "fills": Level.D,
                    "entry": t.level,
                    **{f"position {o.ticket}": o.level for o in losing},
                },
                "risk_warning",
                earlier=tuple(o.ticket for o in losing),
                decided_by="fills",
            )
        elif any(gain is None for _, gain in gains):
            outcome.status("insufficient_evidence", (t.ticket,), "the entry prices of both trades")
        else:
            outcome.qualifying.add(t.ticket)
    return outcome


CHANGED_STOPS = ("widened", "tightened", "removed")  # the stop moved during the trade's life


def total_open_risk(context: Context) -> Outcome:
    """M15: the risk of every gold position open at an entry, the new one included, over the
    equity at that entry. The initial stops are used. Opposite positions are summed too (the worst
    case: each stop can be hit in turn). Only from two open positions up, and never for a trade
    whose own risk alone is already above the same band (M03 covers that one)."""
    outcome = Outcome("M15")
    limits = context.config.rules
    bands = (
        (limits["m15_critical_pct"], Severity.CRITICAL, "objective_error"),
        (limits["m15_high_pct"], Severity.HIGH, "objective_error"),
        (limits["m15_medium_pct"], Severity.MEDIUM, "risk_warning"),
    )
    usd = context.report.header.currency == "USD"
    for index, t in enumerate(context.trades):
        older = [
            o for o in context.trades[:index] if o.close_time is None or o.close_time > t.entry_time
        ]
        group = [*older, t]
        if len(group) < limits["m15_min_open"]:
            continue  # a single position is M03's job
        tickets = tuple(o.ticket for o in group)
        if not usd:
            outcome.status("not_assessable_non_usd", (t.ticket,))
            continue
        no_stop = tuple(o.ticket for o in group if o.risk.risk_stop.value is None)
        if no_stop:
            outcome.status(
                "not_assessable_open_position_without_stop",
                no_stop,
                "a stop on every open position",
            )
            continue
        equity = t.risk.equity
        if equity.value is None or equity.value <= 0:
            if t.risk.status == "awaiting_floating_pnl":
                outcome.status("pending_prices", (t.ticket,), "floating profit of open trades")
            else:
                outcome.status("insufficient_evidence", (t.ticket,), "equity at entry")
            continue
        if any(o.risk.risk_amount_usd.value is None for o in group):
            outcome.status(
                "insufficient_evidence",
                tickets,
                "a stop on the loss side of entry for each position",
            )
            continue
        outcome.qualifying.add(t.ticket)
        total = sum(o.risk.risk_amount_usd.value for o in group)
        percent = total / equity.value * 100
        reached = next(((x, b, k) for x, b, k in bands if percent > x), None)
        if reached is None:
            continue
        threshold, band, kind = reached
        own = t.risk.risk_pct.value
        if own is not None and own > threshold:
            continue  # this trade alone is past the same band: M03 has it, never twice
        levels = {"equity": equity.level, "entry": t.level}
        for o in group:
            levels[f"risk of {o.ticket}"] = o.risk.risk_amount_usd.level
            if o is not t and o.position.sl_status in CHANGED_STOPS:
                levels[f"stop of {o.ticket}"] = Level.I  # moved since entry, when is unknown
        outcome.hit(
            context,
            on(t),
            levels,
            kind,
            measured=percent,
            threshold=threshold,
            band=band,
            count=len(group),
            total_usd=round(total, 2),
            equity=round(equity.value, 2),
            positions=[
                {
                    "position": o.ticket,
                    "side": o.side,
                    "risk_usd": round(o.risk.risk_amount_usd.value, 2),
                    "risk_pct": round(o.risk.risk_amount_usd.value / equity.value * 100, 4),
                }
                for o in group
            ],
            opposite_added=len({o.side for o in group}) > 1,
        )
    return outcome


def hedge_lock(context: Context) -> Outcome:
    """M16: an entry in the opposite direction while a gold position the other way is still open.
    Hedge accounts only. "Open" is opened before this entry (same second: the lower ticket
    first) and closed after it."""
    outcome = Outcome("M16")
    if context.report.header.margin_mode == "Netting":
        if context.trades:
            outcome.status("not_applicable_netting", tuple(t.ticket for t in context.trades))
        return outcome
    for index, t in enumerate(context.trades):
        open_now = [
            o for o in context.trades[:index] if o.close_time is None or o.close_time > t.entry_time
        ]
        outcome.qualifying.add(t.ticket)
        opposite = [o for o in open_now if o.side != t.side]
        if not opposite:
            continue
        sign = {"buy": 1, "sell": -1}
        net = sum(sign[o.side] * o.lots for o in [*open_now, t])
        overlaps = {}
        for o in opposite:
            ends = [x for x in (o.close_time, t.close_time) if x is not None]
            overlaps[o.ticket] = (
                round((min(ends) - t.entry_time).total_seconds() / 60, 2) if ends else None
            )
        known = [m for m in overlaps.values() if m is not None]
        together = f"{max(known):g} minutes" if known else "until the end of the report"
        outcome.hit(
            context,
            on(t),
            {"entry": t.level, **{f"position {o.ticket}": o.level for o in opposite}},
            "behavioural_warning",
            measured=round(net, 8),
            side=t.side,
            opposite=", ".join(str(o.ticket) for o in opposite),
            opposite_positions=[o.ticket for o in opposite],
            net=round(net, 8),
            together=together,
            together_minutes=overlaps,
        )
    return outcome
