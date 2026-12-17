"""Joins positions to their opening order and their deals.

Out deals do not carry the position number, so exits are matched on symbol, side, time window,
volume and volume-weighted price; profit and commission break ties.
"""

from collections import defaultdict
from collections.abc import Iterator

from app.report.models import Deal, Order, Position, SlStatus

MONEY_TOLERANCE = 0.01 + 1e-9
SEARCH_LIMIT = 200_000  # partial-close combinations tried per position


def _units(volume: float) -> int:
    return round(volume * 1_000_000)


def _price_ok(deals: list[Deal], position: Position, point: float) -> bool:
    total = sum(d.volume for d in deals)
    average = sum(d.price * d.volume for d in deals) / total
    return abs(average - position.close_price) <= point * (1 + 1e-6)


def _money_ok(entries: list[Deal], exits: list[Deal], position: Position) -> tuple[bool, bool]:
    profit = sum(d.profit for d in entries + exits)
    commission = sum(d.commission for d in entries + exits)
    return (
        abs(profit - position.profit) <= MONEY_TOLERANCE,
        abs(commission - position.commission) <= MONEY_TOLERANCE,
    )


def _combinations(candidates: list[Deal], position: Position) -> Iterator[list[Deal]]:
    """Sets of deals with the position's volume, at least one of them at its close time."""
    target = _units(position.volume)
    ordered = sorted(candidates, key=lambda d: (d.time != position.close_time, d.ticket))
    remaining = [0] * (len(ordered) + 1)
    for i in range(len(ordered) - 1, -1, -1):
        remaining[i] = remaining[i + 1] + _units(ordered[i].volume)
    steps = 0
    chosen: list[Deal] = []

    def walk(start: int, need: int) -> Iterator[list[Deal]]:
        nonlocal steps
        for i in range(start, len(ordered)):
            steps += 1
            if steps > SEARCH_LIMIT or remaining[i] < need:
                return
            deal = ordered[i]
            # the first one chosen must be at the close time
            if not chosen and deal.time != position.close_time:
                return
            units = _units(deal.volume)
            if units > need:
                continue
            chosen.append(deal)
            if units == need:
                yield list(chosen)
            else:
                yield from walk(i + 1, need - units)
            chosen.pop()

    yield from walk(0, target)


def _match_exits(
    positions: list[Position],
    deals: list[Deal],
    entries: dict[int, list[Deal]],
    points: dict[str, float],
) -> dict[int, list[Deal]]:
    outs: dict[tuple[str, str], list[Deal]] = defaultdict(list)
    for d in deals:
        if d.direction.startswith("out") and d.volume and d.price is not None:
            outs[(d.symbol, d.type)].append(d)

    used: set[int] = set()
    matched: dict[int, list[Deal]] = {}

    def candidates(p: Position) -> list[Deal]:
        opposite = "sell" if p.side == "buy" else "buy"
        return [
            d
            for d in outs.get((p.symbol, opposite), [])
            if d.ticket not in used and p.open_time <= d.time <= p.close_time
        ]

    def take(p: Position, exits: list[Deal]) -> None:
        matched[p.ticket] = sorted(exits, key=lambda d: (d.time, d.ticket))
        used.update(d.ticket for d in exits)

    ordered = sorted(positions, key=lambda p: p.ticket)
    # Whole closes first, so a partially closed position cannot take another position's only deal.
    for p in ordered:
        singles = [
            d
            for d in candidates(p)
            if d.time == p.close_time
            and _units(d.volume) == _units(p.volume)
            and _price_ok([d], p, points[p.symbol])
        ]
        if singles:
            singles.sort(key=lambda d: (not all(_money_ok(entries[p.ticket], [d], p)), d.ticket))
            take(p, singles[:1])

    for p in ordered:
        if p.ticket in matched:
            continue
        fallback = None
        for combo in _combinations(candidates(p), p):
            if not _price_ok(combo, p, points[p.symbol]):
                continue
            if all(_money_ok(entries[p.ticket], combo, p)):
                fallback = combo
                break
            fallback = fallback or combo
        if fallback:
            take(p, fallback)
    return matched


def _close_reason(comment: str) -> str:
    words = comment.strip().lower().lstrip("[").split()
    tag = words[0].rstrip("]:") if words and comment.strip().startswith("[") else ""
    return {"sl": "sl", "tp": "tp", "so": "stop_out"}.get(tag, "manual_or_unknown")


def _sl_status(position: Position, point: float) -> SlStatus:
    initial, final = position.initial_sl, position.final_sl
    if initial is None:
        return "none" if final is None else "added_after_entry"
    if final is None:
        return "widened"  # removed: the risk is no longer limited
    if abs(final - initial) <= point / 2:
        return "unchanged"
    # Distance on the losing side of the entry; a stop moved into profit is negative (tighter).
    direction = 1 if position.side == "buy" else -1
    before = direction * (position.open_price - initial)
    after = direction * (position.open_price - final)
    return "widened" if after > before else "tightened"


def link(
    positions: list[Position],
    orders: list[Order],
    deals: list[Deal],
    points: dict[str, float],
) -> list[str]:
    """Fills the derived fields of ``positions`` and returns the warnings."""
    warnings: list[str] = []
    by_order = {o.ticket: o for o in orders}
    ins: dict[int, list[Deal]] = defaultdict(list)
    for d in deals:
        if d.direction == "in" and d.order is not None:
            ins[d.order].append(d)
    entries = {p.ticket: ins.get(p.ticket, []) for p in positions}
    exits = _match_exits(positions, deals, entries, points)

    for p in positions:
        opening = by_order.get(p.ticket)
        if opening is None:
            warnings.append(f"position {p.ticket}: opening order not found, initial stops unknown")
        else:
            p.initial_sl, p.initial_tp = opening.sl, opening.tp
            p.sl_status = _sl_status(p, points[p.symbol])
            if p.initial_sl is not None and p.final_sl is None:
                warnings.append(f"position {p.ticket}: stop loss removed after entry")

        entry, out = entries[p.ticket], exits.get(p.ticket, [])
        p.entry_deals = tuple(d.ticket for d in entry)
        p.exit_deals = tuple(d.ticket for d in out)
        p.fee = round(sum(d.fee for d in entry + out), 2)
        if not entry:
            warnings.append(f"position {p.ticket}: entry deal not found")
        if not out:
            warnings.append(f"position {p.ticket}: exit deals not found")
            continue
        p.exit_comment = out[-1].comment
        p.close_reason = _close_reason(p.exit_comment)
        if entry:
            profit_ok, commission_ok = _money_ok(entry, out, p)
            if not profit_ok:
                warnings.append(f"position {p.ticket}: deal profits do not add up to the position")
            if not commission_ok:
                warnings.append(f"position {p.ticket}: deal commissions do not add up")
    return warnings
