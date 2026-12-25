"""Report bytes to rows of (text, hidden) cells, for both export formats.

The HTML cell reader, the BOM decoding and the XLSX reader are copied from
ai-service/app/research/gold_demo.py (``_Cells``, ``_decode``, ``xlsx_rows``) and adapted.
Only the standard library is used.
"""

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser

from app.trader.report.errors import ReportParseError

Row = list[tuple[str, bool]]

# The config's [upload] table has the real values; these apply when none is given.
DEFAULT_LIMITS = {
    "max_file_bytes": 20_000_000,
    "max_xlsx_uncompressed_bytes": 80_000_000,
    "max_xlsx_ratio": 100,
    "max_xlsx_entries": 100,
    "max_rows": 200_000,
    "max_columns": 100,
}
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


class _Cells(HTMLParser):
    def __init__(self, max_rows: int) -> None:
        super().__init__()
        self._max_rows = max_rows
        self.rows: list[Row] = []
        self.complete = False
        self._row: Row | None = None
        self._cell: list[str] | None = None
        self._hidden = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell, self._hidden = [], "hidden" in (dict(attrs).get("class") or "")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append((_clean("".join(self._cell)), self._hidden))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if len(self.rows) >= self._max_rows:
                raise ReportParseError("The report has too many rows.")
            self.rows.append(self._row)
            self._row = None
        elif tag == "html":
            self.complete = True

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _clean(text: str) -> str:
    return " ".join(text.split())  # also turns non-breaking spaces into plain ones


def _html_rows(data: bytes, limits: dict) -> list[Row]:
    bom_utf16 = data[:2] in (b"\xff\xfe", b"\xfe\xff")
    try:
        text = data.decode("utf-16" if bom_utf16 else "utf-8-sig")
    except UnicodeDecodeError:
        raise ReportParseError("The file is damaged or is not a text report.") from None
    parser = _Cells(limits["max_rows"])
    parser.feed(text)
    parser.close()
    if not parser.rows:
        raise ReportParseError("The file is not an MT5 Trade History Report.")
    if not parser.complete:
        raise ReportParseError("The report is incomplete (the file is cut off).")
    return parser.rows


def _column_index(reference: str) -> int:
    col = 0
    for letter in re.match(r"[A-Z]+", reference).group(0):
        col = col * 26 + ord(letter) - 64
    return col - 1


def _xml(z: zipfile.ZipFile, name: str, budget: list[int]) -> ET.Element:
    """One zip member as XML. Reads at most what is left of the byte budget, and refuses a
    document type declaration or entity (no external or recursive entities, no entity bombs)."""
    with z.open(name) as member:
        data = member.read(budget[0] + 1)
    if len(data) > budget[0]:
        raise ReportParseError("The file is too large.")
    budget[0] -= len(data)
    # MT5 writes UTF-16 XML, so look for the declarations in the bytes as they are and as each
    # UTF-16 reading of them
    views = [data.lower().decode("latin-1")] + [
        data.decode(e, "ignore").lower() for e in ("utf-16-le", "utf-16-be")
    ]
    if any("<!doctype" in view or "<!entity" in view for view in views):
        raise ReportParseError("The XLSX file contains a forbidden XML declaration.")
    return ET.fromstring(data)


def _xlsx_rows(data: bytes, limits: dict) -> list[Row]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = z.infolist()
        if len(infos) > limits["max_xlsx_entries"]:
            raise ReportParseError("The XLSX file has too many parts.")
        declared = sum(info.file_size for info in infos)
        if declared > limits["max_xlsx_uncompressed_bytes"]:
            raise ReportParseError("The file is too large.")
        if declared > limits["max_xlsx_ratio"] * max(len(data), 1):
            raise ReportParseError("The XLSX file is compressed suspiciously well.")
        budget = [limits["max_xlsx_uncompressed_bytes"]]
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in _xml(z, "xl/sharedStrings.xml", budget).iter(f"{_NS}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{_NS}t")))
        sheet = sorted(n for n in names if n.startswith("xl/worksheets/sheet"))[0]
        rows = []
        for r in _xml(z, sheet, budget).iter(f"{_NS}row"):
            if len(rows) >= limits["max_rows"]:
                raise ReportParseError("The report has too many rows.")
            cells = {}
            for c in r.iter(f"{_NS}c"):
                v = c.find(f"{_NS}v")
                if c.get("t") == "s" and v is not None:
                    text = shared[int(v.text)]
                elif c.get("t") == "inlineStr":
                    text = "".join(t.text or "" for t in c.iter(f"{_NS}t"))
                else:
                    text = v.text if v is not None and v.text else ""
                index = _column_index(c.get("r"))
                if index >= limits["max_columns"]:
                    raise ReportParseError("The report has too many columns.")
                cells[index] = _clean(text)
            width = max(cells) + 1 if cells else 0
            rows.append([(cells.get(k, ""), False) for k in range(width)])
    return rows


def read_rows(data: bytes, limits: dict | None = None) -> list[Row]:
    """XLSX cells keep their column index; HTML cells are in order. ``limits`` is the config's
    [upload] table."""
    limits = {**DEFAULT_LIMITS, **(limits or {})}
    if len(data) > limits["max_file_bytes"]:
        raise ReportParseError("The file is too large.")
    if data[:2] != b"PK":
        return _html_rows(data, limits)
    try:
        return _xlsx_rows(data, limits)
    except ReportParseError:
        raise
    except Exception:  # any zip / XML fault means a damaged file
        raise ReportParseError("The XLSX file is damaged or is not an MT5 report.") from None
