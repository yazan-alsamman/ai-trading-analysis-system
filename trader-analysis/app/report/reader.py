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

from app.report.errors import ReportParseError

Row = list[tuple[str, bool]]

MAX_XML_BYTES = 100 * 1024 * 1024  # a guard against zip bombs
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


class _Cells(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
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
            self.rows.append(self._row)
            self._row = None
        elif tag == "html":
            self.complete = True

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _clean(text: str) -> str:
    return " ".join(text.split())  # also turns non-breaking spaces into plain ones


def _html_rows(data: bytes) -> list[Row]:
    bom_utf16 = data[:2] in (b"\xff\xfe", b"\xfe\xff")
    try:
        text = data.decode("utf-16" if bom_utf16 else "utf-8-sig")
    except UnicodeDecodeError:
        raise ReportParseError("The file is damaged or is not a text report.") from None
    parser = _Cells()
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


def _xlsx_rows(data: bytes) -> list[Row]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(info.file_size for info in z.infolist()) > MAX_XML_BYTES:
            raise ReportParseError("The file is too large.")
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{_NS}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{_NS}t")))
        sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
        rows = []
        for r in ET.fromstring(z.read(sheet)).iter(f"{_NS}row"):
            cells = {}
            for c in r.iter(f"{_NS}c"):
                v = c.find(f"{_NS}v")
                if c.get("t") == "s" and v is not None:
                    text = shared[int(v.text)]
                elif c.get("t") == "inlineStr":
                    text = "".join(t.text or "" for t in c.iter(f"{_NS}t"))
                else:
                    text = v.text if v is not None and v.text else ""
                cells[_column_index(c.get("r"))] = _clean(text)
            width = max(cells) + 1 if cells else 0
            rows.append([(cells.get(k, ""), False) for k in range(width)])
    return rows


def read_rows(data: bytes) -> tuple[list[Row], bool]:
    """``(rows, is_xlsx)``. XLSX cells keep their column index; HTML cells are in order."""
    if data[:2] != b"PK":
        return _html_rows(data), False
    try:
        return _xlsx_rows(data), True
    except ReportParseError:
        raise
    except Exception:  # any zip / XML fault means a damaged file
        raise ReportParseError("The XLSX file is damaged or is not an MT5 report.") from None
