"""MT5 Trade History Report (English; .html or .xlsx) to a ``ParsedReport``."""

import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.report.errors import ReportParseError
from app.report.linking import link
from app.report.models import (
    BalanceOperation,
    Deal,
    Order,
    ParsedReport,
    Position,
    ReportHeader,
    ReportSummary,
)
from app.report.reader import Row, read_rows

SERVER_TZ = ZoneInfo("Europe/Athens")  # FxPro server time (decision B29)
TITLE = "Trade History Report"
REQUIRED_SECTIONS = ("Positions", "Orders", "Deals")
OTHER_SECTIONS = ("Open Positions", "Working Orders", "Results")
COLUMNS = {
    "Positions": ("Time", "Position", "Symbol", "Type", "Volume", "Price", "S / L", "T / P",
                  "Time_2", "Price_2", "Commission", "Swap", "Profit"),
    "Orders": ("Open Time", "Order", "Symbol", "Type", "Volume", "Price", "S / L", "T / P",
               "Time", "State", "Comment"),
    "Deals": ("Time", "Deal", "Symbol", "Type", "Direction", "Volume", "Price", "Order",
              "Commission", "Fee", "Swap", "Profit", "Balance", "Comment"),
}  # fmt: skip
SUMMARY_LABELS = {
    "Balance:": "balance",
    "Equity:": "equity",
    "Credit Facility:": "credit",
    "Floating P/L:": "floating_pl",
    "Margin:": "margin",
    "Free Margin:": "free_margin",
    "Margin Level:": "margin_level_pct",
}
_STAMP = re.compile(r"^\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2}$")

Record = dict[str, str]


def _title(row: Row) -> str | None:
    texts = [text for text, _ in row if text]
    if len(texts) == 1 and texts[0] in REQUIRED_SECTIONS + OTHER_SECTIONS:
        return texts[0]
    return None


def _first(row: Row) -> str:
    return next((text for text, hidden in row if text and not hidden), "")


def _section(rows: list[Row], name: str, is_xlsx: bool) -> list[Record]:
    """The data rows of a section, keyed by header name; hidden cells are skipped, except that
    the HTML Positions comment (hidden, with no header) is kept as ``Comment``."""
    start = next((i for i, row in enumerate(rows) if _title(row) == name), None)
    if start is None or start + 1 >= len(rows):
        raise ReportParseError(f"The report has no {name} section.")

    head: list[str] = []
    for text, hidden in rows[start + 1]:
        if not hidden:
            head.append(f"{text}_2" if text and text in head else text)
    if not set(COLUMNS[name]) <= set(head):
        raise ReportParseError(f"The {name} section has unexpected columns (English reports only).")

    records = []
    for row in rows[start + 2 :]:
        first = _first(row)
        if _title(row) or first in SUMMARY_LABELS:
            break
        shown = [text for text, hidden in row if not hidden]
        # spacer and totals rows have no time in the first column
        if not shown or not shown[0]:
            continue
        if not _STAMP.match(shown[0]):
            raise ReportParseError(f"The {name} section has a row that cannot be read.")
        if is_xlsx:
            shown += [""] * (len(head) - len(shown))
        if len(shown) != len(head):
            raise ReportParseError(f"The {name} section has a row that cannot be read.")
        record = {key: value for key, value in zip(head, shown, strict=True) if key}
        if name == "Positions" and not is_xlsx:
            record["Comment"] = " ".join(text for text, hidden in row if hidden and text)
        records.append(record)
    return records


def _number(text: str) -> float:
    return round(float(text.replace(" ", "").replace("%", "")), 8)


def _optional(text: str) -> float | None:
    return _number(text) if text else None


def _ticket(text: str) -> int:
    return int(_number(text))


def _time(text: str) -> tuple[datetime, datetime]:
    """(server time, UTC)."""
    server = datetime.strptime(text, "%Y.%m.%d %H:%M:%S")
    return server, server.replace(tzinfo=SERVER_TZ).astimezone(UTC)


def _position(r: Record) -> Position:
    if r["Type"] not in ("buy", "sell"):
        raise ValueError("position type")
    opened, opened_utc = _time(r["Time"])
    closed, closed_utc = _time(r["Time_2"])
    return Position(
        ticket=_ticket(r["Position"]),
        symbol=r["Symbol"],
        side=r["Type"],
        volume=_number(r["Volume"]),
        open_time=opened,
        open_time_utc=opened_utc,
        open_price=_number(r["Price"]),
        close_time=closed,
        close_time_utc=closed_utc,
        close_price=_number(r["Price_2"]),
        final_sl=_optional(r["S / L"]),
        final_tp=_optional(r["T / P"]),
        commission=_number(r["Commission"]),
        swap=_number(r["Swap"]),
        profit=_number(r["Profit"]),
        comment=r.get("Comment"),
    )


def _order(r: Record) -> Order:
    opened, opened_utc = _time(r["Open Time"])
    done, done_utc = _time(r["Time"])
    requested, filled = r["Volume"].split("/")
    return Order(
        ticket=_ticket(r["Order"]),
        symbol=r["Symbol"],
        type=r["Type"],
        volume_requested=_number(requested),
        volume_filled=_number(filled),
        price=None if r["Price"] in ("", "market") else _number(r["Price"]),
        sl=_optional(r["S / L"]),
        tp=_optional(r["T / P"]),
        open_time=opened,
        open_time_utc=opened_utc,
        done_time=done,
        done_time_utc=done_utc,
        state=r["State"],
        comment=r["Comment"],
    )


def _deal(r: Record) -> Deal:
    time, time_utc = _time(r["Time"])
    return Deal(
        ticket=_ticket(r["Deal"]),
        time=time,
        time_utc=time_utc,
        symbol=r["Symbol"],
        type=r["Type"],
        direction=r["Direction"],
        volume=_optional(r["Volume"]),
        price=_optional(r["Price"]),
        order=_ticket(r["Order"]) if r["Order"] else None,
        commission=_number(r["Commission"] or "0"),
        fee=_number(r["Fee"] or "0"),
        swap=_number(r["Swap"] or "0"),
        profit=_number(r["Profit"] or "0"),
        balance=_number(r["Balance"]),
        comment=r["Comment"],
    )


def _labelled(rows: list[Row]) -> dict[str, str]:
    """``Label:`` cells and the next non-empty cell of the same row; the first label wins."""
    out: dict[str, str] = {}
    for row in rows:
        texts = [text for text, hidden in row if text and not hidden]
        for label, value in zip(texts, texts[1:], strict=False):
            if label.endswith(":") and not value.endswith(":"):
                out.setdefault(label, value)
    return out


def _header(rows: list[Row]) -> ReportHeader:
    end = next((i for i, row in enumerate(rows) if _title(row)), len(rows))
    values = _labelled(rows[:end])
    account = re.match(r"^(\d+) ?\((.+)\)$", values.get("Account:", ""))
    parts = [part.strip() for part in account.group(2).split(",")] if account else []
    if len(parts) < 4:
        raise ReportParseError("The report header has no readable account line.")
    try:
        date = datetime.strptime(values.get("Date:", ""), "%Y.%m.%d %H:%M")
    except ValueError:
        date = None
    return ReportHeader(
        account_number=account.group(1),
        currency=parts[0],
        server=", ".join(parts[1:-2]),
        account_type=parts[-2].lower(),
        margin_mode=parts[-1],
        company=values.get("Company:", ""),
        report_date_local=date,
    )


def _summary(rows: list[Row]) -> ReportSummary:
    # after the last data section and before "Results"
    start = next(i for i, row in enumerate(rows) if _title(row) == "Deals")
    end = next((i for i, row in enumerate(rows) if _title(row) == "Results"), len(rows))
    values = _labelled(rows[start:end])
    found = {name: _number(values[lb]) for lb, name in SUMMARY_LABELS.items() if lb in values}
    if "balance" not in found or "equity" not in found:
        raise ReportParseError("The report has no account summary (the file may be cut off).")
    return ReportSummary(**found)


def _points(rows_by_section: dict[str, list[Record]]) -> dict[str, float]:
    """Each symbol's price step, from the most decimals the report shows for it."""
    decimals: dict[str, int] = {}
    keys = ("Price", "Price_2", "S / L", "T / P")
    for name, records in rows_by_section.items():
        for r in records:
            for key in keys:
                text = r.get(key, "")
                if name == "Orders" and text == "market":
                    continue
                places = len(f"{_number(text):.8f}".rstrip("0").split(".")[1]) if text else 0
                decimals[r["Symbol"]] = max(decimals.get(r["Symbol"], 0), places)
    return {symbol: 10.0**-places for symbol, places in decimals.items()}


def parse_report(data: bytes) -> ParsedReport:
    """Parses the bytes of an exported report. Raises ``ReportParseError``."""
    rows, is_xlsx = read_rows(data)
    if not any([text for text, _ in row if text] == [TITLE] for row in rows):
        raise ReportParseError("Not an MT5 Trade History Report, or not in English.")
    try:
        header = _header(rows)
        sections = {name: _section(rows, name, is_xlsx) for name in REQUIRED_SECTIONS}
        positions = [_position(r) for r in sections["Positions"]]
        orders = [_order(r) for r in sections["Orders"]]
        deals = [_deal(r) for r in sections["Deals"]]
        summary = _summary(rows)
        points = _points(sections)
    except ReportParseError:
        raise
    except (ValueError, KeyError, OverflowError):
        # "from None": the original message could quote the report's contents
        raise ReportParseError("The report has a value that cannot be read.") from None

    warnings = link(positions, orders, deals, points)
    if header.margin_mode != "Hedge":
        warnings.append("not a hedge account: linking of positions to deals is unverified")
    for name in ("Open Positions", "Working Orders"):
        if any(_title(row) == name for row in rows):
            warnings.append(f"the {name} section is not parsed")

    balance_operations = [
        BalanceOperation(d.ticket, d.time, d.time_utc, d.type, d.profit, d.comment)
        for d in deals
        if not d.symbol
    ]
    return ParsedReport(header, positions, orders, deals, balance_operations, summary, warnings)
