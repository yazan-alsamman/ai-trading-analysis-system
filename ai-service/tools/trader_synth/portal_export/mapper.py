"""A broker portal's history export (.xlsx) to the parser's structures, at reduced evidence.

INTERNAL: used only to test on one real history, on the development machine. What the export
cannot say stays unknown: stops and targets at entry, orders, open positions, account figures.
Its times are claimed to be UTC but that is unverified, so they are kept as written. Errors name
a row number at most, never a cell's contents.
"""

from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median

from app.trader.report.linking import _close_reason
from app.trader.report.models import (
    BalanceOperation,
    Deal,
    Issue,
    ParsedReport,
    Position,
    ReportHeader,
)
from app.trader.report.profiles import MT5_EN
from app.trader.report.reader import read_rows

SOURCE = "broker_portal_export"
COLUMNS = (
    "ticket", "type", "lots", "symbol", "openPrice", "closePrice", "openTime", "closeTime",
    "sl", "tp", "swap", "commission", "profit", "offsetTime", "comment",
)  # fmt: skip
SIDES = {"Buy": "buy", "Sell": "sell"}


class PortalExportError(ValueError):
    pass


def _money(text: str) -> float:
    return float(text.replace("$", "").replace(",", ""))


def _level(text: str) -> float | None:
    """A stop or target; 0 means none."""
    return float(text) or None


def _time(text: str) -> datetime:
    return datetime.fromisoformat(text.removesuffix("Z"))


def _held(text: str) -> timedelta:
    """ "0d 0h 1m 57s"."""
    days, hours, minutes, seconds = (int(part[:-1]) for part in text.split())
    return timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)


def _row(cells: dict[str, str]) -> dict:
    balance = cells["type"] == "Balance"
    row = {
        "ticket": int(float(cells["ticket"])),
        "type": "balance" if balance else SIDES[cells["type"]],
        "symbol": "" if balance else cells["symbol"],
        "lots": float(cells["lots"]),
        "open": _money(cells["openPrice"]),
        "close": _money(cells["closePrice"]),
        "opened": _time(cells["openTime"]),
        "closed": _time(cells["closeTime"]),
        "sl": _level(cells["sl"]),
        "tp": _level(cells["tp"]),
        "swap": float(cells["swap"]),
        "commission": _money(cells["commission"]),
        "profit": _money(cells["profit"]),
        "comment": cells["comment"],
    }
    row["held"] = None if balance else _held(cells["offsetTime"])
    return row


def _read(data: bytes) -> list[dict]:
    try:
        rows = [[text for text, _ in row] for row in read_rows(data)]
    except ValueError:
        raise PortalExportError("The file is not a readable XLSX export.") from None
    if not rows or not set(COLUMNS) <= set(rows[0]):
        raise PortalExportError("The export does not have the expected columns.")
    head, out = rows[0], []
    for number, cells in enumerate(rows[1:], 2):
        if not any(cells):
            continue
        try:
            out.append(_row(dict(zip(head, cells + [""] * len(head), strict=False))))
        except (ValueError, KeyError):
            raise PortalExportError(f"Row {number} cannot be read.") from None
    return out


def _move(row: dict) -> float:
    return abs(row["close"] - row["open"])


def _contract_sizes(groups: list[list[dict]]) -> dict[str, float]:
    """From the tickets closed in one go, where the row's lots are what was closed."""
    samples: dict[str, list[float]] = defaultdict(list)
    for rows in groups:
        (row, *rest) = rows
        if not rest and _move(row) > 1e-9 and row["lots"]:
            samples[row["symbol"]].append(abs(row["profit"]) / (_move(row) * row["lots"]))
    return {symbol: float(f"{median(v):.2g}") for symbol, v in samples.items()}


def _closed_volumes(rows: list[dict], sizes: dict[str, float]) -> list[float]:
    """What each row of a ticket closed. After a partial close every row still says the
    original lots, so it is worked out from the row's profit."""
    lots = rows[0]["lots"]
    if len(rows) == 1:
        return [lots]
    size = sizes.get(rows[0]["symbol"])
    volumes = [
        round(abs(r["profit"]) / (_move(r) * size), 2) if size and _move(r) > 1e-9 else None
        for r in rows
    ]
    if volumes.count(None) == 1:  # a close at the entry price: the remainder
        volumes[volumes.index(None)] = round(lots - sum(v for v in volumes if v), 2)
    if None in volumes or abs(sum(volumes) - lots) > 1e-9:
        raise PortalExportError("The parts of a partial close do not add up to its lots.")
    return volumes


def map_export(data: bytes) -> ParsedReport:
    """Raises ``PortalExportError``."""
    rows = _read(data)
    tickets: dict[int, list[dict]] = defaultdict(list)
    cash = [r for r in rows if r["type"] == "balance"]
    for r in rows:
        if r["type"] != "balance":
            tickets[r["ticket"]].append(r)
    for group in tickets.values():
        group.sort(key=lambda r: r["closed"])
    sizes = _contract_sizes(list(tickets.values()))

    positions, deals_of, issues = [], {}, []
    # (time, order within a second: money, closes, entries), then the deal's fields
    events: list[tuple[tuple, int | None, str, dict]] = []
    for number, r in enumerate(cash):
        fields = dict(
            symbol="", type="balance", direction="", volume=None, price=None, order=None,
            commission=0.0, swap=0.0, profit=r["profit"], comment=r["comment"],
        )  # fmt: skip
        events.append(((r["opened"], 0, number), None, "balance", fields))

    for ticket, group in tickets.items():
        first, last = group[0], group[-1]
        if any(
            (r["type"], r["symbol"], r["opened"], r["open"], r["lots"])
            != (first["type"], first["symbol"], first["opened"], first["open"], first["lots"])
            for r in group
        ):
            raise PortalExportError("The rows of one ticket disagree about its entry.")
        volumes = _closed_volumes(group, sizes)
        side = first["type"]
        entry = dict(
            symbol=first["symbol"], type=side, direction="in", volume=first["lots"],
            price=first["open"], order=ticket, commission=0.0, swap=0.0, profit=0.0, comment="",
        )  # fmt: skip
        events.append(((first["opened"], 2, ticket), ticket, "entry", entry))
        for index, (r, volume) in enumerate(zip(group, volumes, strict=True)):
            exit_deal = dict(
                symbol=r["symbol"], type="sell" if side == "buy" else "buy", direction="out",
                volume=volume, price=r["close"], order=None, commission=r["commission"],
                swap=r["swap"], profit=r["profit"], comment=r["comment"],
            )  # fmt: skip
            events.append(((r["closed"], 1, ticket, index), ticket, "exit", exit_deal))
            if abs((r["closed"] - r["opened"]) - r["held"]) > timedelta(seconds=1):
                message = "The holding time does not match the open and close times."
                issues.append(Issue("holding_time_mismatch", "warning", "Positions", None, message))

        exit_price = sum(r["close"] * v for r, v in zip(group, volumes, strict=True))
        position = Position(
            ticket, first["symbol"], side, first["lots"], first["opened"], first["open"],
            last["closed"], round(exit_price / sum(volumes), 8), last["sl"], last["tp"],
            sum(r["commission"] for r in group), sum(r["swap"] for r in group),
            round(sum(r["profit"] for r in group), 2),
        )  # fmt: skip
        position.sl_status = "initial_unknown"
        position.exit_comment = last["comment"]
        position.close_reason = _close_reason(last["comment"], MT5_EN)
        positions.append(position)
        deals_of[ticket] = {"entry": [], "exit": []}

    deals, balance = [], 0.0
    for number, (key, ticket, kind, fields) in enumerate(sorted(events, key=lambda e: e[0]), 1):
        balance = round(balance + fields["profit"] + fields["commission"] + fields["swap"], 2)
        deals.append(Deal(ticket=number, time=key[0], fee=0.0, balance=balance, **fields))
        if ticket is not None:
            deals_of[ticket][kind].append(number)
    positions.sort(key=lambda p: (p.open_time, p.ticket))
    for p in positions:
        p.entry_deals = tuple(deals_of[p.ticket]["entry"])
        p.exit_deals = tuple(deals_of[p.ticket]["exit"])
        direction = 1 if p.side == "buy" else -1
        p.sl_locks_profit = p.final_sl is not None and (
            direction * (p.final_sl - p.open_price) >= 0
        )

    header = ReportHeader("unknown", "USD", "", "unknown", "unknown", "", None)
    operations = [
        BalanceOperation(d.ticket, d.time, d.type, d.profit, d.comment)
        for d in deals
        if not d.symbol
    ]
    return ParsedReport(
        SOURCE, header, positions, [], deals, operations, [], [], None, issues,
        source=SOURCE, time_basis="utc_claimed_unverified", balance_reported=False,
    )  # fmt: skip
