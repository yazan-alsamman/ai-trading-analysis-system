"""The design's labels, each over the trades of one time window."""

from dataclasses import dataclass, replace
from datetime import date
from statistics import median, quantiles

from app.trader.ledger import Level
from app.trader.profile import stats
from app.trader.profile.evidence import label, metric, not_assessable
from app.trader.profile.models import Label, Metric
from app.trader.rules import RuleReport, RuleResult
from app.trader.rules.context import Context, Trade
from app.trader.rules.disposition import manual_closes, measure


@dataclass
class View:
    """One window: its trades (by entry), complete days, and the rule hits that fall in it."""

    context: Context  # the whole file's: what came before the window still counts
    rules: RuleReport
    trades: list[Trade]
    days: dict[date, list[Trade]]
    hits: dict[str, list[RuleResult]]

    @property
    def settings(self) -> dict:
        return self.context.config.profile

    @property
    def usd(self) -> bool:
        return self.context.report.header.currency == "USD"


def _levels(trades: list[Trade]) -> list[Level]:
    return [t.level for t in trades]


def _days(trades: list[Trade]) -> list[date]:
    """The report day of each trade's entry: the block a bootstrap keeps together."""
    return [t.entry_time.date() for t in trades]


def _n_days(trades: list[Trade]) -> int:
    return len(set(_days(trades)))


def _share(
    view: View,
    name: str,
    count: int,
    n: int,
    minimum: int,
    decide,
    *,
    flags: list[bool] | None = None,
    days: list[date] | None = None,
    **kwargs,
) -> Metric:
    """A share; ``decide(share, interval)`` is the condition.

    Over trades (``flags`` with each trade's report ``days``): the interval is a day-block
    bootstrap, and the Wilson interval stays as a reference in the details. Over days (no flags):
    Wilson, since the days are the units."""
    value = count / n if n else None
    wilson = stats.wilson(count, n, view.settings["confidence"]) if n else None
    interval, basis = wilson, "wilson over days"
    if flags is not None and n:
        interval, clustered = stats.share_interval(flags, days, view.settings)
        basis = "day-block bootstrap" if clustered else "not day-clustered"
    details = kwargs.setdefault("details", {})
    details.update({"count": count, "wilson": wilson, "interval_basis": basis})
    return metric(
        name,
        n,
        minimum,
        view.settings,
        value=value,
        interval=interval,
        met=decide(value, interval) if n else None,
        **kwargs,
    )


# --- style --------------------------------------------------------------------------------------


def style(view: View) -> Label:
    s = view.settings
    closed = [t for t in view.trades if t.close_time is not None]
    minutes = [(t.close_time - t.entry_time).total_seconds() / 60 for t in closed]

    def kind(held: float) -> str:
        if held < s["scalper_minutes"]:
            return "scalper"
        return "intraday" if held < s["intraday_hours"] * 60 else "swing"

    shares = {
        k: sum(kind(m) == k for m in minutes) / len(minutes) if minutes else 0.0
        for k in ("scalper", "intraday", "swing")
    }
    holding = metric(
        "median holding minutes",
        len(closed),
        s["min_trades"],
        s,
        unit="closed trades",
        excluded=len(view.trades) - len(closed),
        levels=_levels(closed),
        value=median(minutes) if minutes else None,
        interval=stats.median_interval(minutes, s, _days(closed)) if minutes else None,
        met=True,
        n_effective=_n_days(closed),
    )
    primary = None if holding.value is None else kind(holding.value)
    return label(
        "style",
        [holding],
        lambda: True,
        value=primary,
        interval=holding.interval,
        details={"shares": shares, "median_minutes": holding.value},
    )


# --- risk measures ------------------------------------------------------------------------------


def _defined_risk(view: View) -> list[Trade]:
    return [t for t in view.trades if t.risk.risk_pct.value is not None]


def _median_risk(view: View, name: str, limit: float, above: bool) -> Metric:
    """``above``: the interval's lower bound exceeds the limit; else the median is within it."""
    s = view.settings
    if not view.usd:
        return not_assessable(name, "not a USD account")
    trades = _defined_risk(view)
    values = [t.risk.risk_pct.value for t in trades]
    interval, met, details = None, None, {}
    if values:
        interval = stats.median_interval(values, s, _days(trades))
        met = interval[0] > limit if above else median(values) <= limit
        quarters = quantiles(values, n=4, method="inclusive") if len(values) > 1 else values * 3
        top = sorted(trades, key=lambda t: (-t.risk.risk_pct.value, t.ticket))[: s["examples"]]
        details = {
            "quartiles": (quarters[0], quarters[2]),
            "range": (min(values), max(values)),
            "highest": [(t.ticket, t.risk.risk_pct.value) for t in top],
        }
    return metric(
        name,
        len(trades),
        s["min_trades"],
        s,
        unit="trades with defined risk",
        excluded=len(view.trades) - len(trades),
        levels=[t.risk.risk_pct.level for t in trades],
        value=median(values) if values else None,
        interval=interval,
        met=met,
        details=details,
        n_effective=_n_days(trades),
    )


def _risk_variation(view: View, name: str, limit: float, above: bool) -> Metric:
    s = view.settings
    if not view.usd:
        return not_assessable(name, "not a USD account")
    trades = _defined_risk(view)
    value = stats.variation([t.risk.risk_pct.value for t in trades])
    return metric(
        name,
        len(trades),
        s["min_trades"],
        s,
        unit="trades with defined risk",
        excluded=len(view.trades) - len(trades),
        levels=[t.risk.risk_pct.level for t in trades],
        value=value,
        met=None if value is None else (value > limit if above else value <= limit),
        n_effective=_n_days(trades),
    )


def excessive_risk(view: View) -> Label:
    s = view.settings
    middle = _median_risk(view, "median risk %", s["risk_median_pct"], above=True)

    name = "share above the high-risk level"
    if view.usd:
        trades = _defined_risk(view)
        over = [t.risk.risk_pct.value > s["risk_high_pct"] for t in trades]
        high = _share(
            view,
            name,
            sum(over),
            len(trades),
            s["min_trades"],
            lambda _, interval: interval[0] >= s["risk_high_share"],
            flags=over,
            days=_days(trades),
            unit="trades with defined risk",
            excluded=len(view.trades) - len(trades),
            levels=[t.risk.risk_pct.level for t in trades],
            n_effective=_n_days(trades),
        )
    else:
        high = not_assessable(name, "not a USD account")

    unjudged = {
        ticket
        for status in view.rules.statuses
        if status.rule == "M01" and status.status == "insufficient_evidence"
        for ticket in status.positions
    }
    judged = [t for t in view.trades if t.ticket not in unjudged]
    levels = _levels(judged) + [lv for h in view.hits["M01"] for lv in h.levels.values()]
    if any(t.position.sl_status == "initial_unknown" for t in judged):
        levels.append(Level.I)  # "no stop" then rests on the stop at closing
    hit_m01 = {t for h in view.hits["M01"] for t in h.scope.positions}
    no_stop = _share(
        view,
        "share without any stop (M01)",
        len(view.hits["M01"]),
        len(judged),
        s["min_trades"],
        lambda _, interval: interval[0] >= s["no_stop_share"],
        flags=[t.ticket in hit_m01 for t in judged],
        days=_days(judged),
        excluded=len(view.trades) - len(judged),
        levels=levels,
        n_effective=_n_days(judged),
    )
    return label(
        "excessive_risk",
        [middle, high, no_stop],
        at_least=1,
        value=middle.value,
        interval=middle.interval,
    )


# --- overtrading --------------------------------------------------------------------------------


def _flagged_days(view: View, name: str, decide) -> Metric:
    flagged = {h.scope.day for h in view.hits["M06"]}
    return _share(
        view,
        name,
        len(flagged),
        len(view.days),
        view.settings["min_active_days"],
        decide,
        unit="complete active days",
        levels=_levels([t for trades in view.days.values() for t in trades]),
        details={"days": sorted(flagged)},
        basis="day",
        n_effective=len(view.days),
    )


def overtrading(view: View) -> Label:
    share = view.settings["overtrading_day_share"]
    days = _flagged_days(view, "share of days flagged by M06", lambda _, i: i[0] >= share)
    return label("overtrading", [days], lambda: days.met, value=days.value, interval=days.interval)


# --- escalation after losses --------------------------------------------------------------------


def escalation_after_losses(view: View) -> Label:
    s = view.settings
    names = ("seconds to the next entry", "next size / this size")
    if view.rules.timestamp_grade not in ("A", "B"):
        why = "times are not precise enough"
        return label("escalation_after_losses", [not_assessable(n, why) for n in names], bool)

    inside = {t.ticket for t in view.trades}
    unresolved = [p for p in view.context.ledger.time_offsets if p.timestamp_grade == "C"]

    def imprecise(*times) -> bool:
        """A time whose offset period is unresolved (grade C): its gaps cannot be trusted."""
        return any(p.start <= when.date() < p.end for p in unresolved for when in times)

    episodes = []  # (closed trade, the next gold entry)
    excluded = 0  # episodes left out for a grade C time
    for closed in view.context.closes():
        entry = view.context.first_entry_after(closed.close_time)
        if entry is not None and entry.ticket in inside and closed.net != 0:
            if imprecise(closed.close_time, entry.entry_time):
                excluded += 1
            else:
                episodes.append((closed, entry))
    losses = [(c, e) for c, e in episodes if c.net < 0]
    wins = [(c, e) for c, e in episodes if c.net > 0]
    n, minimum = min(len(losses), len(wins)), s["min_episodes"]
    missing = (
        f"needs {max(minimum - len(losses), 0)} more loss and "
        f"{max(minimum - len(wins), 0)} more win episodes"
    )

    def compare(name: str, of, escalates) -> Metric:
        after_loss = [of(c, e) for c, e in losses]
        after_win = [of(c, e) for c, e in wins]
        value, interval, met, details = None, None, None, {}
        if after_loss and after_win:
            value = median(after_loss) - median(after_win)
            interval = stats.difference_interval(
                after_loss,
                after_win,
                s,
                [c.close_time.date() for c, _ in losses],
                [c.close_time.date() for c, _ in wins],
            )
            met = escalates(interval)
            details = {
                "after_loss": median(after_loss),
                "after_win": median(after_win),
                "loss_episodes": len(losses),
                "win_episodes": len(wins),
            }
        return metric(
            name,
            n,
            minimum,
            s,
            unit="episodes of each kind",
            excluded=excluded,
            levels=[t.level for pair in episodes for t in pair],
            value=value,
            interval=interval,
            met=met,
            missing=missing,
            details=details,
            basis="episode",
            n_effective=len({c.close_time.date() for c, _ in episodes}),
        )

    def gap(closed: Trade, entry: Trade) -> float:
        return (entry.entry_time - closed.close_time).total_seconds()

    sooner = compare(names[0], gap, lambda i: i[1] < 0)
    larger = compare(names[1], lambda c, e: e.lots / c.lots, lambda i: i[0] > 0)

    hits = len(view.hits["M09"]) + len(view.hits["M11"])
    flagged = {t for rule in ("M09", "M11") for h in view.hits[rule] for t in h.scope.positions}
    examples = [(c.ticket, e.ticket) for c, e in losses if e.ticket in flagged]
    return label(
        "escalation_after_losses",
        [sooner, larger],
        lambda: (sooner.met or larger.met) and hits >= s["escalation_min_hits"],
        value=larger.value,
        interval=larger.interval,
        details={"m09_m11_hits": hits, "examples": examples[: s["examples"]]},
    )


# --- stop-out and re-deposit --------------------------------------------------------------------


def _incomplete_balance(view: View) -> str:
    """Empty if the balance rows can be taken as complete; else what is wrong."""
    if view.context.ledger.balance.status == "mismatch":
        return "needs complete balance rows (the rebuilt balance does not match the report)"
    return ""


def stop_out_redeposit_cycle(view: View) -> Label:
    s = view.settings
    name = "stop-out and re-deposit cycles (M12)"
    problem = _incomplete_balance(view)
    flows = {f.deal: f for f in view.context.ledger.cash_flows}
    by_ticket = {t.ticket: t for t in view.context.trades}
    cycles = []
    for hit in view.hits["M12"]:
        closed = [by_ticket[t] for t in hit.scope.positions]
        deposit = flows[hit.details["deposit_deal"]]
        cycles.append(
            {
                "stop_out": max(t.close_time for t in closed),
                "stop_out_amount": round(sum(t.net or 0.0 for t in closed), 2),
                "redeposit": deposit.time,
                "redeposit_amount": deposit.amount.value,
                "type": deposit.category,
            }
        )
    if problem:
        found = not_assessable(name, problem, unit="cycles")
    else:
        levels = [lv for h in view.hits["M12"] for lv in h.levels.values()]
        # a count of events, not a sample: what the file holds is all there is
        found = metric(
            name,
            len(cycles),
            0,
            s,
            unit="cycles",
            levels=levels or _levels(view.trades),
            value=len(cycles),
            met=len(cycles) >= s["cycle_min"],
        )
    verified = view.context.ledger.balance.status == "matched"
    return label(
        "stop_out_redeposit_cycle",
        [found],
        lambda: found.met,
        value=found.value,
        details={"cycles": cycles, "balance_verified": verified},
    )


# --- disposition --------------------------------------------------------------------------------


def disposition_pattern(view: View) -> Label:
    rules, s = view.context.config.rules, view.settings
    inside = {t.ticket for t in view.trades}
    context = replace(view.context, trades=[t for t in view.context.trades if t.ticket in inside])
    wins, losses = manual_closes(context)
    found = measure(wins, losses, rules) if wins and losses else {}
    need_wins, need_losses = rules["m14_min_wins"], rules["m14_min_losses"]
    # one count for two minimums (equal by default): the scarcer kind against the larger one
    minimum = max(need_wins, need_losses)
    n = min(len(wins), len(losses))
    missing = (
        f"needs {max(need_wins - len(wins), 0)} more winning and "
        f"{max(need_losses - len(losses), 0)} more losing manual closes"
    )
    parts = [
        metric(
            name,
            n,
            minimum,
            s,
            unit="manual closes of each kind",
            excluded=len(view.trades) - len(wins) - len(losses),
            levels=_levels(wins + losses),
            value=found.get(value),
            interval=found.get(interval) if interval else None,
            met=found.get(met),
            missing=missing,
            details={"wins": len(wins), "losses": len(losses), "unit": found.get("unit")},
            n_effective=_n_days(wins + losses),
        )
        for name, value, interval, met in (
            ("loss / win holding time", "holding_ratio", "interval", "held_longer"),
            ("average win / average loss", "win_to_loss", None, "smaller_wins"),
        )
    ]
    return label(
        "disposition_pattern",
        parts,
        lambda: all(p.met for p in parts),
        value=parts[0].value,
        interval=parts[0].interval,
    )


# --- stop usage, unstructured, disciplined ------------------------------------------------------


def _stop_at_entry(view: View, name: str, decide) -> Metric:
    """Trades with a stop at entry, over those where that is known."""
    known, stopped, not_in_source = [], 0, 0
    for t in view.trades:
        status = t.position.sl_status
        if status == "initial_unknown":
            not_in_source += 1
        elif t.position.initial_sl is not None:
            known.append(t)
            stopped += 1
        elif status in ("none", "added_after_entry") and t.stop_known:
            known.append(t)
    if not_in_source and not known:
        why = "the stop at entry is not in this source"
        return not_assessable(name, why, excluded=not_in_source)
    return _share(
        view,
        name,
        stopped,
        len(known),
        view.settings["min_trades"],
        decide,
        flags=[t.position.initial_sl is not None for t in known],
        days=_days(known),
        excluded=len(view.trades) - len(known),
        levels=_levels(known),
        n_effective=_n_days(known),
    )


def _size_unrelated_to_equity(view: View) -> Metric:
    s = view.settings
    name = "size unrelated to equity (CV of lots)"
    if not view.usd:
        return not_assessable(name, "not a USD account")
    trades = [t for t in view.trades if (t.risk.equity.value or 0) > 0]
    lots = stats.variation([t.lots for t in trades])
    equity = stats.variation([t.risk.equity.value for t in trades])
    met = None
    if lots is not None and equity is not None:
        met = lots > s["unstructured_lots_cv"] and equity < s["unstructured_equity_cv"]
    return metric(
        name,
        len(trades),
        s["min_trades"],
        s,
        unit="trades with known equity",
        excluded=len(view.trades) - len(trades),
        levels=[t.risk.equity.level for t in trades] + _levels(trades),
        value=lots,
        met=met,
        details={"cv_lots": lots, "cv_equity": equity},
        n_effective=_n_days(trades),
    )


def unstructured_trading(view: View) -> Label:
    s = view.settings
    low, high = s["stop_usage_low"], s["stop_usage_high"]
    parts = [
        _risk_variation(view, "CV of risk %", s["unstructured_risk_cv"], above=True),
        _stop_at_entry(
            view, "share with a stop at entry", lambda _, i: low <= i[0] and i[1] <= high
        ),
        _size_unrelated_to_equity(view),
    ]
    count = sum(bool(p.met) for p in parts)
    return label("unstructured_trading", parts, at_least=s["unstructured_min"], value=count)


def disciplined(view: View, others: dict[str, Label]) -> Label:
    """Every condition must be judged and met; any other behaviour label suppresses it."""
    s = view.settings
    share, lower = s["disciplined_stop_share"], s["disciplined_stop_lower"]
    stops = _stop_at_entry(
        view, "share with a stop at entry", lambda v, i: v >= share and i[0] >= lower
    )
    risk = _median_risk(view, "median risk %", s["disciplined_median_risk_pct"], above=False)
    spread = _risk_variation(view, "CV of risk %", s["disciplined_risk_cv"], above=False)

    name, problem = "no M10 or M12 hit", _incomplete_balance(view)
    if problem:
        chains = not_assessable(name, problem)
    else:
        count = len(view.hits["M10"]) + len(view.hits["M12"])
        chains = metric(
            name,
            len(view.trades),
            s["min_trades"],
            s,
            levels=_levels(view.trades),
            value=count,
            met=count == 0,
            n_effective=_n_days(view.trades),
        )

    limit = s["disciplined_flagged_days"]
    days = _flagged_days(view, "share of days flagged by M06", lambda v, _: v < limit)

    def absent(name: str, other: str) -> Metric:
        source = others[other]
        judged = source.evidence == "sufficient"
        return replace(
            source.metrics[0],
            name=name,
            evidence=source.evidence,
            level=source.level,
            met=source.status == "not_shown" if judged else None,
            missing="; ".join(source.missing),
        )

    parts = [
        stops,
        risk,
        spread,
        chains,
        days,
        absent("no escalation after losses", "escalation_after_losses"),
        absent("no disposition pattern", "disposition_pattern"),
    ]
    result = label(
        "disciplined",
        parts,
        lambda: all(p.met for p in parts),
        details={"conditions_met": [p.name for p in parts if p.met]},
    )
    shown = [name for name, other in others.items() if other.status == "shown"]
    if shown:
        result.status = "suppressed"
        result.details["suppressed_by"] = shown
    return result
