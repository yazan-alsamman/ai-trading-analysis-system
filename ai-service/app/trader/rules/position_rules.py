"""M01-M05: each trade's own stop, target and risk."""

from app.trader.ledger import Level
from app.trader.rules.context import Context, Outcome, on
from app.trader.rules.models import Severity


def stops(context: Context) -> list[Outcome]:
    """M01 (never a stop) and M02 (stop added after entry)."""
    never, added = Outcome("M01"), Outcome("M02")
    for t in context.trades:
        status = t.position.sl_status
        if status == "initial_unknown":
            added.status("not_assessable_initial_unknown", (t.ticket,), "the stop at entry")
            never.qualifying.add(t.ticket)
            if t.position.final_sl is None and t.close_reason != "sl":
                never.hit(context, on(t), {"stop": Level.I}, "objective_error")
                never.hits[-1].message = context.config.messages["M01_initial_unknown"]
            continue
        # a final stop proves there was one, whatever the opening order says
        if t.position.final_sl is None and (status is None or not t.stop_known):
            for outcome in (never, added):
                outcome.status("insufficient_evidence", (t.ticket,), "the stop at entry and now")
            continue
        if status is None:
            never.qualifying.add(t.ticket)
            added.status("insufficient_evidence", (t.ticket,), "the stop at entry")
            continue
        never.qualifying.add(t.ticket)
        added.qualifying.add(t.ticket)
        levels = {"stop": t.level}
        by_stop = t.close_reason == "sl"
        if status == "none" and not by_stop:
            never.hit(context, on(t), levels, "objective_error")
        if status == "added_after_entry" or (status == "none" and by_stop):
            added.hit(context, on(t), levels, "risk_warning")
    return [never, added]


def risk_size(context: Context) -> Outcome:
    """M03: risk at entry as a share of equity."""
    outcome = Outcome("M03")
    limits = context.config.rules
    bands = (
        (limits["m03_critical_pct"], Severity.CRITICAL, "objective_error"),
        (limits["m03_high_pct"], Severity.HIGH, "objective_error"),
        (limits["m03_medium_pct"], Severity.MEDIUM, "risk_warning"),
    )
    for t in context.trades:
        percent = t.risk.risk_pct
        if percent.value is None:
            if t.risk.status == "not_assessable_non_usd":
                outcome.status("not_assessable_non_usd", (t.ticket,))
            elif t.risk.risk_stop.value is None:
                outcome.status("insufficient_evidence", (t.ticket,), "a stop loss")
            elif t.risk.status == "stop_in_profit":
                outcome.status(
                    "insufficient_evidence", (t.ticket,), "a stop on the loss side of entry"
                )
            elif t.risk.status == "awaiting_floating_pnl":
                outcome.status("pending_prices", (t.ticket,), "floating profit of open trades")
            else:
                outcome.status("insufficient_evidence", (t.ticket,), "equity and contract size")
            continue
        outcome.qualifying.add(t.ticket)
        for threshold, band, kind in bands:
            if percent.value > threshold:
                outcome.hit(
                    context,
                    on(t),
                    {"risk_pct": percent.level},
                    kind,
                    measured=percent.value,
                    threshold=threshold,
                    band=band,
                )
                break
    return outcome


def reward_to_risk(context: Context) -> Outcome:
    """M04: planned reward-to-risk below the minimum."""
    outcome = Outcome("M04")
    minimum = context.config.rules["m04_min_rr"]
    for t in context.trades:
        ratio = t.risk.planned_rr
        unknown_start = t.position.sl_status == "initial_unknown"
        if ratio.value is None and unknown_start and t.position.final_tp is not None:
            outcome.status("insufficient_evidence", (t.ticket,), "a stop on the loss side of entry")
            continue
        if ratio.value is None:
            if t.position.initial_tp is not None:
                outcome.status("insufficient_evidence", (t.ticket,), "a stop loss at entry")
            continue
        outcome.qualifying.add(t.ticket)
        if ratio.value < minimum:
            outcome.hit(
                context,
                on(t),
                {"planned_rr": ratio.level},
                "risk_warning",
                measured=ratio.value,
                threshold=minimum,
            )
    return outcome


def targets(context: Context) -> Outcome:
    """M05: never a take profit."""
    outcome = Outcome("M05")
    for t in context.trades:
        has_target = t.position.final_tp if t.close_time else t.position.tp
        if t.position.sl_status == "initial_unknown":
            outcome.qualifying.add(t.ticket)
            if has_target is None and t.close_reason != "tp":
                outcome.hit(context, on(t), {"target": Level.I}, "info")
            continue
        if has_target is None and not t.target_known:
            outcome.status("insufficient_evidence", (t.ticket,), "the target at entry and now")
            continue
        outcome.qualifying.add(t.ticket)
        if has_target is None and t.position.initial_tp is None and t.close_reason != "tp":
            outcome.hit(context, on(t), {"target": t.level}, "info")
    return outcome
