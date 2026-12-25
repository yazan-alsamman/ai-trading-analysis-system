"""MT5 Trade History Report (.html or .xlsx) to a ``ParsedReport``.

The words looked for come from a format profile (``profiles.py``).
"""

import re
from dataclasses import dataclass
from datetime import datetime

from app.trader.report.errors import ReportParseError
from app.trader.report.linking import link
from app.trader.report.models import (
    BalanceOperation,
    Deal,
    Issue,
    OpenPosition,
    Order,
    ParsedReport,
    Position,
    ReportHeader,
    ReportSummary,
    WorkingOrder,
)
from app.trader.report.profiles import PROFILES, FormatProfile
from app.trader.report.reader import Row, read_rows

UNSUPPORTED = "unsupported report language or format"
REQUIRED_SECTIONS = ("Positions", "Orders", "Deals")
_STAMP = re.compile(r"^\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2}$")


@dataclass
class _Record:
    values: dict[str, str | None]  # None: the row was too short to have this cell
    raw_cells: tuple[str, ...]

    def __getitem__(self, key: str) -> str | None:
        return self.values.get(key)

    @property
    def common(self) -> dict:
        missing = tuple(key for key, value in self.values.items() if value is None)
        return {"raw_cells": self.raw_cells, "missing_fields": missing}


def _unknown_title(row: Row, profile: FormatProfile) -> str | None:
    """The text of a row that looks like a section title but is not one of the profile's: a lone
    cell, not a "Label:", not a time stamp."""
    texts = [text for text, _ in row if text]
    if len(texts) != 1 or texts[0].endswith(":") or _STAMP.match(texts[0]):
        return None
    if texts[0] == profile.report_title or _title(row, profile):
        return None
    return texts[0]


def _title(row: Row, profile: FormatProfile) -> str | None:
    """The parser's section name if the row is a section title ("Results" included)."""
    texts = [text for text, _ in row if text]
    if len(texts) != 1:
        return None
    if texts[0] == profile.results_title:
        return "Results"
    return next((name for name, s in profile.sections.items() if s.title == texts[0]), None)


def _find(rows: list[Row], name: str, profile: FormatProfile) -> int | None:
    return next((i for i, row in enumerate(rows) if _title(row, profile) == name), None)


class _Redactor:
    """Removes the owner's name and account number from free text."""

    def __init__(self, name: str, account: str) -> None:
        patterns = [rf"(?<!\d){account}(?!\d)"]
        if len(name) > 1:
            patterns.append(rf"(?<!\w){re.escape(name)}(?!\w)")
        self._pattern = re.compile("|".join(patterns), re.IGNORECASE)

    def __call__(self, text: str) -> str:
        return self._pattern.sub("[redacted]", text)


def _section(
    rows: list[Row], name: str, profile: FormatProfile, redact: _Redactor
) -> list[_Record] | None:
    """The data rows of a section (``None``: the report has no such section). Hidden cells are
    skipped, except that a hidden cell without a header (the HTML position comment) is the
    comment."""
    start = _find(rows, name, profile)
    if start is None:
        return None
    wanted = profile.sections[name]
    head: list[str] = []
    for text, hidden in rows[start + 1] if start + 1 < len(rows) else []:
        if not hidden:
            head.append(f"{text}_2" if text and text in head else text)
    columns = {}
    for key, aliases in (wanted.required | wanted.optional).items():
        index = next((head.index(a) for a in aliases if a in head), None)
        if index is not None:
            columns[key] = index
    if not set(wanted.required) <= set(columns):
        raise ReportParseError(f"{UNSUPPORTED}: unexpected columns in {name}.")

    records = []
    for row in rows[start + 2 :]:
        first = next((text for text, hidden in row if text and not hidden), "")
        if (
            _title(row, profile)
            or _unknown_title(row, profile)  # an unknown section never merges into this one
            or first in profile.summary_labels.values()
        ):
            break
        shown = [index for index, (_, hidden) in enumerate(row) if not hidden]
        # spacer and totals rows have nothing in the first column (the time)
        if not shown or not row[shown[0]][0]:
            continue
        if not _STAMP.match(row[shown[0]][0]) or len(shown) > len(head):
            raise ReportParseError(f"The {name} section has a row that cannot be read.")
        cells = [text for text, _ in row]
        # free text, where a name or account number could appear
        hidden_cells = [index for index, (_, hidden) in enumerate(row) if hidden]
        comment_at = columns.get("comment")
        if comment_at is not None and comment_at < len(shown):
            cells[shown[comment_at]] = redact(cells[shown[comment_at]])
        for index in hidden_cells:
            cells[index] = redact(cells[index])
        values: dict[str, str | None] = {
            key: _local(cells[shown[i]], profile) if i < len(shown) else None
            for key, i in columns.items()
        }
        if name == "Positions" and comment_at is None and hidden_cells:
            values["comment"] = " ".join(cells[i] for i in hidden_cells if cells[i])
        records.append(_Record(values, tuple(cells)))
    return records


_THOUSANDS = re.compile(r"^[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?$|^[-+]?\d+(?:,\d+)+(?:\.\d+)?%?$")


def _local(text: str | None, profile: FormatProfile) -> str | None:
    """A number cell in the profile's notation, as ``_number`` reads it. Where "," is always a
    thousands separator it is dropped, so "1,234" is 1234 and never 1.234."""
    if text is None or not profile.comma_is_thousands:
        return text
    compact = "".join(text.split())
    return compact.replace(",", "") if _THOUSANDS.match(compact) else text


def _number(text: str | None) -> float | None:
    """Spaces separate thousands. Of "." and ",", the last one present is the decimal mark."""
    if text is None:
        return None
    digits = "".join(text.split()).replace("%", "")
    if "," in digits:
        if digits.rfind(",") > digits.rfind("."):
            digits = digits.replace(".", "").replace(",", ".")
        else:
            digits = digits.replace(",", "")
    return round(float(digits), 8)


def _optional(text: str | None) -> float | None:
    return _number(text) if text else None


def _ticket(text: str | None) -> int | None:
    return int(_number(text)) if text else None


def _time(text: str | None) -> datetime | None:
    """Naive report (server) time."""
    return None if text is None else datetime.strptime(text, "%Y.%m.%d %H:%M:%S")


def _word(text: str | None, profile: FormatProfile) -> str | None:
    """The canonical value of a report word; unknown words are kept as written."""
    return None if text is None else profile.words.get(text, text)


def _price(text: str | None, profile: FormatProfile) -> float | None:
    return None if _word(text, profile) == "market" else _optional(text)


def _volumes(text: str | None) -> tuple[float | None, float | None]:
    """An order's "requested / filled"."""
    if text is None:
        return None, None
    requested, _, filled = text.partition("/")
    return _number(requested), _optional(filled.strip())


def _position(r: _Record, profile: FormatProfile) -> Position:
    side = _word(r["type"], profile)
    if side not in ("buy", "sell", None):
        raise ValueError("position type")
    return Position(
        ticket=_ticket(r["ticket"]),
        symbol=r["symbol"],
        side=side,
        volume=_number(r["volume"]),
        open_time=_time(r["time"]),
        open_price=_number(r["price"]),
        close_time=_time(r["close_time"]),
        close_price=_number(r["close_price"]),
        final_sl=_optional(r["sl"]),
        final_tp=_optional(r["tp"]),
        commission=_number(r["commission"]),
        swap=_number(r["swap"]),
        profit=_number(r["profit"]),
        comment=r["comment"],
        **r.common,
    )


def _order(r: _Record, profile: FormatProfile) -> Order:
    requested, filled = _volumes(r["volume"])
    return Order(
        ticket=_ticket(r["ticket"]),
        symbol=r["symbol"],
        type=_word(r["type"], profile),
        volume_requested=requested,
        volume_filled=filled,
        price=_price(r["price"], profile),
        sl=_optional(r["sl"]),
        tp=_optional(r["tp"]),
        open_time=_time(r["time"]),
        done_time=_time(r["done_time"]),
        state=_word(r["state"], profile),
        comment=r["comment"],
        **r.common,
    )


def _deal(r: _Record, profile: FormatProfile) -> Deal:
    def money(key: str) -> float | None:
        return None if r[key] is None else _number(r[key] or "0")

    return Deal(
        ticket=_ticket(r["ticket"]),
        time=_time(r["time"]),
        symbol=r["symbol"],
        type=_word(r["type"], profile),
        direction=_word(r["direction"], profile),
        volume=_optional(r["volume"]),
        price=_optional(r["price"]),
        order=_ticket(r["order"]),
        commission=money("commission"),
        fee=money("fee"),
        swap=money("swap"),
        profit=money("profit"),
        balance=_number(r["balance"]),
        comment=r["comment"],
        **r.common,
    )


def _open_position(r: _Record, profile: FormatProfile) -> OpenPosition:
    return OpenPosition(
        ticket=_ticket(r["ticket"]),
        symbol=r["symbol"],
        side=_word(r["type"], profile),
        volume=_number(r["volume"]),
        open_time=_time(r["time"]),
        open_price=_number(r["price"]),
        sl=_optional(r["sl"]),
        tp=_optional(r["tp"]),
        current_price=_optional(r["current_price"]),
        swap=_optional(r["swap"]),
        profit=_optional(r["profit"]),
        comment=r["comment"],
        **r.common,
    )


def _working_order(r: _Record, profile: FormatProfile) -> WorkingOrder:
    requested, filled = _volumes(r["volume"])
    return WorkingOrder(
        ticket=_ticket(r["ticket"]),
        symbol=r["symbol"],
        type=_word(r["type"], profile),
        volume_requested=requested,
        volume_filled=filled,
        price=_price(r["price"], profile),
        sl=_optional(r["sl"]),
        tp=_optional(r["tp"]),
        open_time=_time(r["time"]),
        current_price=_optional(r["current_price"]),
        state=_word(r["state"], profile),
        comment=r["comment"],
        **r.common,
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


def _header(rows: list[Row], profile: FormatProfile) -> tuple[ReportHeader, _Redactor]:
    end = next((i for i, row in enumerate(rows) if _title(row, profile)), len(rows))
    values = _labelled(rows[:end])
    labels = profile.header_labels
    account = re.match(r"^(\d+) ?\((.+)\)$", values.get(labels["account"], ""))
    parts = [part.strip() for part in account.group(2).split(",")] if account else []
    if len(parts) < 4:
        raise ReportParseError(f"{UNSUPPORTED}: no readable account line.")
    try:
        date = datetime.strptime(values.get(labels["date"], ""), "%Y.%m.%d %H:%M")
    except ValueError:
        date = None
    number = account.group(1)
    # The name is read only so that it can be removed from other text.
    redact = _Redactor(values.get(labels["name"], ""), number)
    header = ReportHeader(
        account_masked="****" + number[-4:],
        currency=parts[0],
        server=redact(", ".join(parts[1:-2])),
        account_type=_word(parts[-2], profile),
        margin_mode=_word(parts[-1], profile),
        company=redact(values.get(labels["company"], "")),
        report_date_local=date,
    )
    return header, redact


def _summary(rows: list[Row], profile: FormatProfile) -> ReportSummary:
    # after the last data section and before "Results"
    start = _find(rows, "Deals", profile)
    end = _find(rows, "Results", profile)
    values = _labelled(rows[start : len(rows) if end is None else end])
    found = {
        key: _number(_local(values[label], profile))
        for key, label in profile.summary_labels.items()
        if label in values
    }
    # HTML writes a percentage ("26 266.84%"), XLSX the ratio it formats as one (262.6684)
    level = _local(values.get(profile.summary_labels["margin_level_pct"]), profile)
    if level is not None and "%" not in level:
        found["margin_level_pct"] = round(found["margin_level_pct"] * 100, 4)
    if "balance" not in found or "equity" not in found:
        raise ReportParseError("The report has no account summary (the file may be cut off).")
    return ReportSummary(**found)


def _points(records: list[_Record], profile: FormatProfile) -> dict[str, float]:
    """Each symbol's price step, from the most decimals the report shows for it."""
    decimals: dict[str, int] = {}
    for r in records:
        symbol = r["symbol"]
        for key in ("price", "close_price", "sl", "tp"):
            text = r[key]
            if not symbol or not text or _word(text, profile) == "market":
                continue
            places = len(f"{_number(text):.8f}".rstrip("0").split(".")[1])
            decimals[symbol] = max(decimals.get(symbol, 0), places)
    return {symbol: 10.0**-places for symbol, places in decimals.items()}


def _missing_cells(section: str, records: list[_Record]) -> list[Issue]:
    issues = []
    for row, record in enumerate(records, 1):
        missing = record.common["missing_fields"]
        if missing:
            message = (
                f"Row {row} of {section} is shorter than its header; missing: {', '.join(missing)}."
            )
            issues.append(Issue("missing_cells", "warning", section, row, message))
    return issues


def _profile_of(rows: list[Row]) -> FormatProfile:
    """The profile whose three required section titles (and report title) are in the report."""
    lone = {texts[0] for row in rows if len(texts := [t for t, _ in row if t]) == 1}
    for profile in PROFILES:
        titles = [profile.sections[name].title for name in REQUIRED_SECTIONS]
        if profile.report_title in lone and all(title in lone for title in titles):
            return profile
    raise ReportParseError(f"{UNSUPPORTED}: not an MT5 Trade History Report in a known language.")


def _unknown_sections(rows: list[Row], profile: FormatProfile) -> list[Issue]:
    """A title the profile does not know is reported, never merged into the section before it."""
    issues: list[Issue] = []
    deals = _find(rows, "Deals", profile)
    for index, row in enumerate(rows):
        title = _unknown_title(row, profile)
        if title is None:
            continue
        # the Results block (after its title) has its own lone cells: those are not sections
        results = _find(rows, "Results", profile)
        if results is not None and index > results:
            break
        issues.append(Issue("unknown_section", "warning", title, None, f"unknown section {title}"))
        if not profile.open_sections_known and deals is not None and index > deals:
            message = (
                f"The section {title} comes after the Deals section: open positions or working "
                "orders may be missing from this report."
            )
            issues.append(Issue("open_positions_may_be_missing", "warning", title, None, message))
    return issues


def parse_report(data: bytes, limits: dict | None = None) -> ParsedReport:
    """Parses the bytes of an exported report. Raises ``ReportParseError``."""
    rows = read_rows(data, limits)
    profile = _profile_of(rows)
    issues: list[Issue] = []
    try:
        header, redact = _header(rows, profile)
        sections: dict[str, list[_Record]] = {}
        for name in REQUIRED_SECTIONS:
            records = _section(rows, name, profile, redact)
            if records is None:
                raise ReportParseError(f"{UNSUPPORTED}: no {name} section.")
            sections[name] = records
            issues += _missing_cells(name, records)
        positions = [_position(r, profile) for r in sections["Positions"]]
        orders = [_order(r, profile) for r in sections["Orders"]]
        deals = [_deal(r, profile) for r in sections["Deals"]]
        summary = _summary(rows, profile)
        points = _points([r for records in sections.values() for r in records], profile)
    except ReportParseError:
        raise
    except (ValueError, KeyError, OverflowError):
        # "from None": the original message could quote the report's contents
        raise ReportParseError("The report has a value that cannot be read.") from None

    # A report without these still parses, and a problem in them is not fatal.
    optional: dict[str, list] = {}
    builders = {"Open Positions": _open_position, "Working Orders": _working_order}
    for name, build in builders.items():
        optional[name] = []
        try:
            records = _section(rows, name, profile, redact)
            if records is None:
                continue
            optional[name] = [build(r, profile) for r in records]
        except (ReportParseError, ValueError, OverflowError):
            message = f"The {name} section could not be read."
            issues.append(Issue("section_unreadable", "error", name, None, message))
            continue
        issues += _missing_cells(name, records)

    issues += _unknown_sections(rows, profile)
    issues += link(positions, optional["Open Positions"], orders, deals, points, profile)
    if header.margin_mode != "Hedge":
        message = "Not a hedge account: linking of positions to deals is unverified."
        issues.append(Issue("netting_account", "warning", None, None, message))

    balance_operations = [
        BalanceOperation(
            d.ticket,
            d.time,
            d.type,
            d.profit,
            d.comment,
            raw_cells=d.raw_cells,
            missing_fields=d.missing_fields,
        )
        for d in deals
        if d.symbol == ""
    ]
    return ParsedReport(
        profile=profile.name,
        header=header,
        positions=positions,
        orders=orders,
        deals=deals,
        balance_operations=balance_operations,
        open_positions=optional["Open Positions"],
        working_orders=optional["Working Orders"],
        summary=summary,
        issues=issues,
    )
