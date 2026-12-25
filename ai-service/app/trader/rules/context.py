"""The gold trades the rules read, and what one rule returns before severity is settled."""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from app.trader.ledger import Ledger, Level, PositionRisk, RulesConfig
from app.trader.news import Calendar
from app.trader.report.models import Issue, OpenPosition, ParsedReport, Position
from app.trader.rules.models import Kind, RuleResult, RuleStatus, Scope, Severity, StatusCode


@dataclass
class Trade:
    position: Position | OpenPosition
    risk: PositionRisk
    ticket: int
    side: str
    lots: float
    entry_time: datetime
    entry_price: float | None
    level: Level  # of the position's own record
    close_time: datetime | None  # None: still open
    close_reason: str | None
    net: float | None  # None: open, or a money cell is missing
    stop_known: bool  # the opening order and the stop cells are in the report
    target_known: bool
    pair_partner: int | None = None  # the other position of a Close By pair
    pair_net: float | None = None  # the pair's net result (the positions' own are arbitrary)


@dataclass
class Context:
    report: ParsedReport
    ledger: Ledger
    config: RulesConfig
    trades: list[Trade]  # by entry time, then ticket
    excluded: list[int]  # non-gold positions
    issues: list[Issue] = field(default_factory=list)
    calendar: Calendar | None = None

    def entry_utc(self, entry_time: datetime) -> datetime | None:
        """A report time as UTC, by the offset estimated for its period; None if unresolved."""
        for period in self.ledger.time_offsets:
            if period.offset is not None and period.start <= entry_time.date() < period.end:
                return entry_time - timedelta(hours=period.offset)
        return None

    def closes(self) -> list[Trade]:
        """Closed trades with a known result, by close time, then ticket. A Close By pair is ONE
        outcome: its lower ticket, carrying the pair's net result, at the pair's close time."""
        done, seen = [], set()
        by_ticket = {t.ticket: t for t in self.trades}
        for t in self.trades:
            if t.close_time is None or t.net is None or t.ticket in seen:
                continue
            partner = by_ticket.get(t.pair_partner)
            if t.pair_partner is not None and partner is not None and t.pair_net is not None:
                seen.update({t.ticket, partner.ticket})
                first = min(t, partner, key=lambda x: x.ticket)
                done.append(replace(first, net=t.pair_net))
            else:
                done.append(t)
        return sorted(done, key=lambda t: (t.close_time, t.ticket))

    def first_entry_after(self, when: datetime) -> Trade | None:
        return next((t for t in self.trades if t.entry_time > when), None)


def build_context(
    report: ParsedReport, ledger: Ledger, config: RulesConfig, calendar: Calendar | None = None
) -> Context:
    risks = {r.ticket: r for r in ledger.risks}
    orders = {o.ticket: o for o in report.orders}
    trades, excluded, issues = [], [], []
    sections = (("Positions", report.positions), ("Open Positions", report.open_positions))
    for section, positions in sections:
        for row, p in enumerate(positions, 1):
            if p.symbol is not None and not p.is_gold:
                if p.ticket is not None:
                    excluded.append(p.ticket)
                continue
            if None in (p.ticket, p.symbol, p.side, p.volume, p.open_time):
                message = "A position with missing cells was not evaluated."
                issues.append(Issue("position_not_evaluated", "warning", section, row, message))
                continue
            risk = risks[p.ticket]
            price, level = risk.entry_price.value, risk.entry_price.level
            if price is None:
                price, level = p.open_price, Level.P
            is_open = isinstance(p, OpenPosition)
            order = orders.get(p.ticket)
            missing = p.missing_fields + (order.missing_fields if order else ())
            trades.append(
                Trade(
                    position=p,
                    risk=risk,
                    ticket=p.ticket,
                    side=p.side,
                    lots=p.volume,
                    entry_time=p.open_time,
                    entry_price=price,
                    level=level,
                    close_time=None if is_open else p.close_time,
                    close_reason=None if is_open else p.close_reason,
                    net=None if is_open else p.net_pnl,
                    stop_known=order is not None and "sl" not in missing,
                    target_known=order is not None and "tp" not in missing,
                    pair_partner=getattr(p, "close_by_partner", None),
                    pair_net=getattr(p, "pair_net_pnl", None),
                )
            )
    trades.sort(key=lambda t: (t.entry_time, t.ticket))
    return Context(report, ledger, config, trades, excluded, issues, calendar)


@dataclass
class Outcome:
    """One rule's hits (severity not yet capped), statuses and the trades it could judge."""

    rule: str
    hits: list[RuleResult] = field(default_factory=list)
    statuses: list[RuleStatus] = field(default_factory=list)
    qualifying: set[int] = field(default_factory=set)

    def status(self, status: StatusCode, positions: tuple[int, ...], needed: str = "") -> None:
        self.statuses.append(RuleStatus(self.rule, status, positions, needed))

    def hit(
        self,
        context: Context,
        scope: Scope,
        levels: dict[str, Level],
        kind: Kind,
        *,
        measured: float | None = None,
        threshold: float | None = None,
        band: Severity | None = None,
        provisional: bool = False,
        **details,
    ) -> None:
        if band is None:
            band = Severity[context.config.severity[self.rule].upper()]
        message = context.config.messages[self.rule].format(
            measured=measured, threshold=threshold, day=scope.day, **details
        )
        self.hits.append(
            RuleResult(
                rule=self.rule,
                config_version=context.config.version,
                scope=scope,
                measured=measured,
                threshold=threshold,
                band=band,
                severity=band,
                kind=kind,
                levels=levels,
                message=message,
                provisional=provisional,
                details=details,
            )
        )


def on(*trades: Trade) -> Scope:
    return Scope("position", tuple(t.ticket for t in trades))
