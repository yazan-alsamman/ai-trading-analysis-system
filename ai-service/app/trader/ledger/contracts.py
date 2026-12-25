"""Contract size per symbol, derived from the closed positions, and the profit recomputation."""

from collections import defaultdict
from math import floor, log10
from statistics import median

from app.trader.ledger.config import RulesConfig
from app.trader.ledger.evidence import Level, Value
from app.trader.ledger.models import ContractSize
from app.trader.report.models import Deal, Issue, Position


def _move(position: Position, deals: dict[int, Deal]) -> float | None:
    """The price move in the trade's favour. The Positions close price of a partial close is a
    rounded average, so the exit deals' own prices are used when they are linked."""
    if None in (position.side, position.open_price, position.close_price):
        return None
    exits = [deals[t] for t in position.exit_deals if t in deals]
    close = position.close_price
    if exits and all(d.price is not None and d.volume for d in exits):
        close = sum(d.price * d.volume for d in exits) / sum(d.volume for d in exits)
    move = round(close - position.open_price, 8)
    return move if position.side == "buy" else -move


def contract_sizes(
    positions: list[Position], deals: list[Deal], config: RulesConfig
) -> tuple[dict[str, ContractSize], set[int], list[Issue]]:
    """(sizes by symbol, tickets whose profit was recomputed successfully, issues)."""
    by_ticket = {d.ticket: d for d in deals if d.ticket is not None}
    samples: dict[str, list[float]] = defaultdict(list)
    usable = []
    for row, p in enumerate(positions, 1):
        if p.close_by_order is not None:
            continue  # a Close By position's own profit is an allocation: see _check_pairs
        move = _move(p, by_ticket)
        if move is None or p.symbol is None or p.profit is None or not p.volume:
            continue
        usable.append((row, p, move))
        if move:
            samples[p.symbol].append(p.profit / (move * p.volume))

    sizes: dict[str, ContractSize] = {}
    issues: list[Issue] = []
    for symbol, values in samples.items():
        middle = median(values)
        if middle <= 0:
            message = f"No sensible contract size for {symbol}."
            issues.append(Issue("contract_size_unusable", "warning", "Positions", None, message))
            continue
        digits = config.contract_size_digits - 1 - floor(log10(middle))
        sizes[symbol] = ContractSize(
            symbol, Value(round(middle, digits), Level.D), len(values), config.version
        )
        off = sum(abs(v / middle - 1) > config.contract_size_tolerance for v in values)
        if off:
            message = f"{off} position(s) of {symbol} imply a different contract size."
            issues.append(
                Issue("contract_size_disagreement", "warning", "Positions", None, message)
            )

    reconciled: set[int] = set()
    for row, p, move in usable:
        if p.symbol not in sizes:
            continue
        expected = move * p.volume * sizes[p.symbol].size.value
        if abs(expected - p.profit) <= config.profit_tolerance + 1e-9:
            if p.ticket is not None:
                reconciled.add(p.ticket)
        else:
            message = "The profit does not follow from the prices, volume and contract size."
            issues.append(Issue("profit_recompute_mismatch", "warning", "Positions", row, message))
    issues += _check_pairs(positions, by_ticket, sizes, config)
    return sizes, reconciled, issues


def _check_pairs(
    positions: list[Position],
    deals: dict[int, Deal],
    sizes: dict[str, ContractSize],
    config: RulesConfig,
) -> list[Issue]:
    """A Close By pair is checked as a whole: the two profits together equal
    (sell open - buy open) x volume x contract size. Per position they are an arbitrary
    allocation (MT5 puts the whole result on one and 0 on the other), so no per-position check."""
    issues: list[Issue] = []
    by_ticket = {p.ticket: p for p in positions}
    done: set[int] = set()
    for p in positions:
        partner = by_ticket.get(p.close_by_partner)
        if p.close_by_partner is None or p.ticket in done:
            continue
        done.update({p.ticket, p.close_by_partner})
        pure = partner is not None and all(
            deals[t].direction == "out_by" for q in (p, partner) for t in q.exit_deals if t in deals
        )
        buy, sell = (p, partner) if p.side == "buy" else (partner, p)
        size = sizes.get(p.symbol)
        if not pure or partner.volume != p.volume or None in (p.profit, partner.profit):
            issues.append(
                Issue("close_by_pair_not_checked", "info", "Positions", None,
                      "A Close By pair that is partly closed by other trades is not checked.")
            )  # fmt: skip
        elif (
            size is not None
            and buy.side != sell.side
            and None not in (buy.open_price, sell.open_price)
        ):
            expected = (sell.open_price - buy.open_price) * p.volume * size.size.value
            if abs(expected - (p.profit + partner.profit)) > config.profit_tolerance + 1e-9:
                issues.append(
                    Issue("close_by_pair_mismatch", "warning", "Positions", None,
                          "A Close By pair's profits do not follow from its two open prices.")
                )  # fmt: skip
    return issues
