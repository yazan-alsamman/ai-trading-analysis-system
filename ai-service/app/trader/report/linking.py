"""Joins positions to their opening order and their deals.

Out deals do not carry the position number, so exits are matched on symbol, side, time window,
volume and volume-weighted price; profit and commission break ties.
"""

import re
from collections import defaultdict
from collections.abc import Iterator

from app.trader.report.models import Deal, Issue, OpenPosition, Order, Position, SlStatus
from app.trader.report.profiles import FormatProfile

MONEY_TOLERANCE = 0.01 + 1e-9
SEARCH_LIMIT = 200_000  # partial-close combinations tried per position
ENTRY_DIRECTIONS = ("in", "in_out")
EXIT_DIRECTIONS = ("out", "out_by", "in_out")  # out_by: Close By; in_out: a netting reversal


def _units(volume: float) -> int:
    return round(volume * 1_000_000)


def _price_ok(deals: list[Deal], position: Position, point: float) -> bool:
    total = sum(d.volume for d in deals)
    average = sum(d.price * d.volume for d in deals) / total
    return abs(average - position.close_price) <= point * (1 + 1e-6)


def _sums_to(values: list[float | None], expected: float | None) -> bool:
    if expected is None or None in values:
        return False
    return abs(sum(values) - expected) <= MONEY_TOLERANCE


def _money_ok(entries: list[Deal], exits: list[Deal], position: Position) -> tuple[bool, bool]:
    deals = entries + exits
    return (
        _sums_to([d.profit for d in deals], position.profit),
        _sums_to([d.commission for d in deals], position.commission),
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


def _matchable(p: Position) -> bool:
    needed = (p.ticket, p.symbol, p.side, p.volume, p.open_time, p.close_time, p.close_price)
    return None not in needed


CLOSE_BY_COMMENT = re.compile(r"#(\d+)\s+by\s+#(\d+)", re.IGNORECASE)


def _close_by_links(positions: list[Position], deals: list[Deal]) -> dict[int, Deal]:
    """The out-by deals tied to their positions by the comment "#A by #B" (both positions' own
    tickets): the deal of the opposite type, at the close time, of the position's whole volume.
    Anything else is left to the general matching."""
    by_ticket = {p.ticket: p for p in positions if p.ticket is not None}
    linked: dict[int, Deal] = {}
    for d in deals:
        found = CLOSE_BY_COMMENT.search(d.comment or "")
        if d.direction != "out_by" or not found or d.ticket is None:
            continue
        for ticket in map(int, found.groups()):
            p = by_ticket.get(ticket)
            if (
                p is not None
                and p.ticket not in linked
                and p.side in ("buy", "sell")
                and d.type in ("buy", "sell")
                and d.type != p.side
                and d.time == p.close_time
                and d.volume is not None
                and _units(d.volume) == _units(p.volume or 0.0)
            ):
                linked[p.ticket] = d
                break
    return linked


def _match_exits(
    positions: list[Position],
    deals: list[Deal],
    entries: dict[int, list[Deal]],
    points: dict[str, float],
) -> dict[int, list[Deal]]:
    outs: dict[tuple[str, str], list[Deal]] = defaultdict(list)
    for d in deals:
        if None in (d.ticket, d.time, d.symbol, d.type, d.volume, d.price):
            continue
        if d.direction in EXIT_DIRECTIONS and d.volume:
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

    ordered = sorted((p for p in positions if _matchable(p)), key=lambda p: p.ticket)
    for ticket, deal in _close_by_links(positions, deals).items():
        if deal.ticket not in used:
            take(next(p for p in ordered if p.ticket == ticket), [deal])
    # Whole closes first, so a partially closed position cannot take another position's only deal.
    for p in ordered:
        if p.ticket in matched:
            continue
        singles = [
            d
            for d in candidates(p)
            if d.time == p.close_time
            and _units(d.volume) == _units(p.volume)
            and _price_ok([d], p, points.get(p.symbol, 0.0))
        ]
        if singles:
            singles.sort(key=lambda d: (not all(_money_ok(entries[p.ticket], [d], p)), d.ticket))
            take(p, singles[:1])

    for p in ordered:
        if p.ticket in matched:
            continue
        fallback = None
        for combo in _combinations(candidates(p), p):
            if not _price_ok(combo, p, points.get(p.symbol, 0.0)):
                continue
            if all(_money_ok(entries[p.ticket], combo, p)):
                fallback = combo
                break
            fallback = fallback or combo
        if fallback:
            take(p, fallback)
    return matched


def _close_reason(comment: str, profile: FormatProfile) -> str:
    text = comment.strip()
    words = text[1:].lower().split() if text.startswith("[") else []
    tag = words[0].rstrip("]:") if words else ""
    return profile.close_tags.get(tag, "manual_or_unknown")


def _sl_status(position: Position, point: float) -> SlStatus:
    initial, final = position.initial_sl, position.final_sl
    if initial is None:
        return "none" if final is None else "added_after_entry"
    if final is None:
        return "removed"
    if abs(final - initial) <= point / 2:
        return "unchanged"
    # Distance on the losing side of the entry; a stop moved into profit is negative (tighter).
    direction = 1 if position.side == "buy" else -1
    before = direction * (position.open_price - initial)
    after = direction * (position.open_price - final)
    return "widened" if after > before else "tightened"


def _sl_locks_profit(position: Position) -> bool | None:
    if "sl" in position.missing_fields or None in (position.side, position.open_price):
        return None
    if position.final_sl is None:
        return False
    direction = 1 if position.side == "buy" else -1
    return direction * (position.final_sl - position.open_price) >= 0


def _link_opening(
    position: Position | OpenPosition,
    by_order: dict[int, Order],
    entry: list[Deal],
    points: dict[str, float],
    section: str,
    row: int,
) -> list[Issue]:
    """What closed and open positions share: initial stops, stop status and entry deals."""
    issues = []
    position.sl_locks_profit = _sl_locks_profit(position)
    opening = by_order.get(position.ticket)
    if opening is None:
        message = "Opening order not found; initial stops unknown."
        issues.append(Issue("opening_order_missing", "warning", section, row, message))
    else:
        position.initial_sl, position.initial_tp = opening.sl, opening.tp
        # The order row's Open Time is the PLACEMENT of a pending order; its fill time and price
        # are the position's own (from the Positions and Deals rows), which stay untouched.
        market = opening.type in ("buy", "sell")
        position.opened_by = "market" if market else opening.type
        position.order_placed_time = None if market else opening.open_time
        known = "sl" not in position.missing_fields + opening.missing_fields
        if known and None not in (position.side, position.open_price):
            position.sl_status = _sl_status(position, points.get(position.symbol, 0.0))
    position.entry_deals = tuple(d.ticket for d in entry)
    if not entry:
        message = "Entry deal not found."
        issues.append(Issue("entry_deal_missing", "warning", section, row, message))
    return issues


def _close_by(positions: list[Position], deals: list[Deal]) -> list[Issue]:
    """Pairs the two positions a Close By order closed (they share its order ticket) and says so
    when that is not clear: the order closed other than two positions, or an out-by deal was
    matched to no position."""
    issues: list[Issue] = []
    by_ticket = {d.ticket: d for d in deals if d.ticket is not None}
    groups: dict[int, list[Position]] = defaultdict(list)
    for p in positions:
        for ticket in p.exit_deals:
            d = by_ticket.get(ticket)
            if d is not None and d.direction == "out_by" and d.order is not None:
                if p not in groups[d.order]:
                    groups[d.order].append(p)
    for order, group in sorted(groups.items()):
        for p in group:
            p.close_by_order = order
        if len(group) == 2:
            first, second = group
            first.close_by_partner, second.close_by_partner = second.ticket, first.ticket
            nets = [first.net_pnl, second.net_pnl]
            pair = None if None in nets else round(sum(nets), 2)
            for p in group:
                p.pair_net_pnl, p.pnl_allocation = pair, "arbitrary_close_by"
        else:
            message = f"A Close By order is linked to {len(group)} positions, not two."
            issues.append(Issue("close_by_ambiguous", "warning", "Deals", None, message))
    used = {t for p in positions for t in p.exit_deals}
    unlinked = [d for d in deals if d.direction == "out_by" and d.ticket not in used]
    if unlinked:
        message = f"{len(unlinked)} Close By deals could not be linked to a position."
        issues.append(Issue("close_by_ambiguous", "warning", "Deals", None, message))
    return issues


def link(
    positions: list[Position],
    open_positions: list[OpenPosition],
    orders: list[Order],
    deals: list[Deal],
    points: dict[str, float],
    profile: FormatProfile,
) -> list[Issue]:
    """Fills the derived fields of the positions and returns the issues."""
    issues: list[Issue] = []
    by_order = {o.ticket: o for o in orders if o.ticket is not None}
    ins: dict[int, list[Deal]] = defaultdict(list)
    for d in deals:
        if d.direction in ENTRY_DIRECTIONS and d.order is not None and d.ticket is not None:
            ins[d.order].append(d)
    entries = {p.ticket: ins.get(p.ticket, []) for p in positions}
    exits = _match_exits(positions, deals, entries, points)

    for row, p in enumerate(positions, 1):

        def report(code: str, message: str, row: int = row) -> None:
            issues.append(Issue(code, "warning", "Positions", row, message))

        entry, out = entries[p.ticket], exits.get(p.ticket, [])
        issues.extend(_link_opening(p, by_order, entry, points, "Positions", row))
        p.exit_deals = tuple(d.ticket for d in out)
        p.fee = round(sum(d.fee or 0.0 for d in entry + out), 2)
        if not out:
            report("exit_deals_missing", "Exit deals not found.")
            continue
        p.exit_comment = out[-1].comment or ""
        p.close_reason = _close_reason(p.exit_comment, profile)
        if any(d.direction == "out_by" for d in out):
            p.close_reason = "close_by"  # a trader-initiated close against an opposite position
        if entry:
            profit_ok, commission_ok = _money_ok(entry, out, p)
            if not profit_ok:
                report("profit_mismatch", "Deal profits do not add up to the position's.")
            if not commission_ok:
                report("commission_mismatch", "Deal commissions do not add up to the position's.")

    issues += _close_by(positions, deals)
    if any(d.direction == "in_out" for d in deals):
        message = "A deal both closes and opens a position (netting); its volume is not split."
        issues.append(Issue("netting_reversal", "warning", "Deals", None, message))

    for row, p in enumerate(open_positions, 1):
        issues.extend(
            _link_opening(p, by_order, ins.get(p.ticket, []), points, "Open Positions", row)
        )
    return issues
