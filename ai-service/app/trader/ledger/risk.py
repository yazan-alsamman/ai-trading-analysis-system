"""Risk at entry of each gold position, closed or open."""

from app.trader.ledger.config import RulesConfig
from app.trader.ledger.evidence import UNKNOWN, Level, Value, derived, weakest
from app.trader.ledger.models import BalanceChain, ContractSize, PositionRisk
from app.trader.market import Market, Quote
from app.trader.report.models import Deal, OpenPosition, ParsedReport, Position


def _open_before(entry: Position | OpenPosition, others: list) -> list:
    """Positions opened before this one (same second: a lower ticket) and closed after it."""
    found = []
    for other in others:
        if other is entry or other.open_time is None:
            continue
        earlier = other.open_time < entry.open_time or (
            other.open_time == entry.open_time
            and None not in (other.ticket, entry.ticket)
            and other.ticket < entry.ticket
        )
        closed = getattr(other, "close_time", None)  # open positions have none
        if earlier and (closed is None or closed > entry.open_time):
            found.append(other)
    return found


def floating_pnl(
    others: list, when, deals: dict, sizes: dict[str, ContractSize], quote: Quote
) -> float | None:
    """What the gold positions open at ``when`` were worth then: a buy closes at the bid, a sell
    at the ask. None if one of them cannot be valued."""
    total = 0.0
    for o in others:
        size = sizes.get(o.symbol)
        if None in (o.open_price, o.volume, o.side) or not size:
            return None
        closed = sum(
            deal.volume or 0.0
            for _, deal in (deals[t] for t in getattr(o, "exit_deals", ()) if t in deals)
            if deal.time is not None and deal.time <= when
        )
        move = quote.bid - o.open_price if o.side == "buy" else o.open_price - quote.ask
        total += move * (o.volume - closed) * size.size.value
    return round(total, 2)


def position_risks(
    report: ParsedReport,
    chain: BalanceChain,
    sizes: dict[str, ContractSize],
    reconciled: set[int],
    config: RulesConfig,
    market: Market | None = None,
) -> list[PositionRisk]:
    deals: dict[int, tuple[int, Deal]] = {
        d.ticket: (index, d) for index, d in enumerate(report.deals) if d.ticket is not None
    }
    everything = [*report.positions, *report.open_positions]
    usd = report.header.currency == "USD"

    def risk_of(p: Position | OpenPosition, is_open: bool) -> PositionRisk:
        others = [] if p.open_time is None else _open_before(p, everything)
        result = PositionRisk(
            ticket=p.ticket,
            symbol=p.symbol,
            is_open=is_open,
            status="unknown",
            entry_price=UNKNOWN,
            risk_stop=UNKNOWN,
            risk_amount_usd=UNKNOWN,
            equity=UNKNOWN,
            risk_pct=UNKNOWN,
            planned_rr=UNKNOWN,
            open_at_entry=tuple(o.ticket for o in others),
            config_version=config.version,
        )
        if not p.is_gold:
            result.status = "not_gold"
            return result

        entries = [deals[t] for t in p.entry_deals if t in deals]
        first_row = min((index for index, _ in entries), default=None)

        # The position is confirmed if the balance holds at its entry deal and, once closed,
        # its profit follows from its prices.
        level = Level.P
        if first_row is not None and chain.rows[first_row].balance.level == Level.C:
            level = Level.C if is_open or p.ticket in reconciled else Level.P

        if entries and all(d.price is not None and d.volume for _, d in entries):
            volume = sum(d.volume for _, d in entries)
            price = sum(d.price * d.volume for _, d in entries) / volume
            result.entry_price = Value(round(price, 8), level)

        if p.initial_sl is not None:
            result.risk_stop = Value(p.initial_sl, level)
        elif p.sl_status in ("added_after_entry", "initial_unknown") and p.final_sl is not None:
            result.risk_stop = Value(p.final_sl, Level.I)

        entry, stop = result.entry_price, result.risk_stop
        planned_stop, planned_target, basis = p.initial_sl, p.initial_tp, level
        if p.sl_status == "initial_unknown":
            # only the levels at closing are known; a stop already in profit plans nothing
            target = p.tp if is_open else p.final_tp
            planned_stop, planned_target, basis = p.final_sl, target, Level.I
            if None not in (planned_stop, entry.value) and (
                (1 if p.side == "buy" else -1) * (planned_stop - entry.value) > 0
            ):
                planned_stop = None
        if None not in (planned_stop, planned_target, entry.value):
            distance = abs(entry.value - planned_stop)
            if distance:
                ratio = abs(planned_target - entry.value) / distance
                result.planned_rr = Value(ratio, derived(entry.level, basis))

        if not usd:
            result.status = "not_assessable_non_usd"
            return result

        # A stop beyond the entry locks a gain: there is no amount at risk to measure.
        direction = 1 if p.side == "buy" else -1
        in_profit = None not in (p.side, entry.value, stop.value) and (
            direction * (stop.value - entry.value) > 0
        )
        size = sizes.get(p.symbol)
        if (
            not in_profit
            and size
            and p.volume is not None
            and None not in (entry.value, stop.value)
        ):
            amount = abs(entry.value - stop.value) * p.volume * size.size.value
            result.risk_amount_usd = Value(
                round(amount, 8), derived(entry.level, stop.level, size.size.level)
            )

        if in_profit:
            result.status = "stop_in_profit"
        if first_row is None or p.open_time is None:
            return result
        if market:
            result.quote = market.quote(p.open_time)
        gold = [o for o in others if o.is_gold]
        floating = None
        if gold and result.quote:
            floating = floating_pnl(gold, p.open_time, deals, sizes, result.quote)
        if gold and floating is None:
            if not in_profit:
                result.status = "awaiting_floating_pnl"  # needs prices; never guessed
            return result
        base = chain.anchor if first_row == 0 else chain.rows[first_row - 1].balance
        if base.value is None:
            return result
        equity, level = base.value, base.level
        if floating is not None:
            result.floating_usd = Value(floating, Level.R)
            equity, level = equity + floating, weakest(Level.R, level)
        non_gold = len(others) > len(gold)  # no prices for them: their floating is left out
        if non_gold:
            level = weakest(Level.E, level)
        result.equity = Value(equity, level)
        if not in_profit:
            result.status = "estimated_non_gold_open" if non_gold else "ok"

        risk = result.risk_amount_usd
        if risk.value is not None and result.equity.value > 0:
            percent = risk.value / result.equity.value * 100
            result.risk_pct = Value(percent, derived(risk.level, result.equity.level))
        return result

    return [risk_of(p, False) for p in report.positions] + [
        risk_of(p, True) for p in report.open_positions
    ]
