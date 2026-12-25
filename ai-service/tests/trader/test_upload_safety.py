"""Files come from the public: limits before and during parsing, and the time budget."""

import io
import zipfile
from dataclasses import replace
from datetime import datetime

import pytest

from app.trader.analysis import Sources, analyse
from app.trader.report import ReportParseError, parse_report
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG

LIMITS = CONFIG.upload
XLSX = fixture_bytes("scenario_fxpro_demo.xlsx")
HTML = fixture_bytes("scenario_fxpro_demo.html")


def rebuilt(replacements: dict[str, bytes], extra: dict[str, bytes] | None = None) -> bytes:
    """The demo xlsx with some members replaced and others added."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(XLSX)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            data = replacements.get(info.filename, source.read(info.filename))
            target.writestr(info.filename, data, zipfile.ZIP_DEFLATED)
        for name, data in (extra or {}).items():
            target.writestr(name, data, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def refused(data: bytes, message: str, **limits) -> None:
    with pytest.raises(ReportParseError) as caught:
        parse_report(data, {**LIMITS, **limits})
    assert message in str(caught.value)


def test_the_real_exports_pass_the_limits():
    for data in (XLSX, HTML):
        assert parse_report(data, LIMITS).positions


def test_an_oversized_file_is_refused_before_it_is_read():
    refused(HTML, "too large", max_file_bytes=len(HTML) - 1)
    refused(XLSX, "too large", max_file_bytes=1000)


def test_a_zip_bomb_is_refused():
    bomb = rebuilt({}, {"xl/bomb.bin": b"\0" * 60_000_000})  # 60 MB of zeros, about 60 KB zipped
    assert len(bomb) < 200_000
    refused(bomb, "compressed suspiciously well")
    refused(bomb, "too large", max_xlsx_uncompressed_bytes=10_000_000)


def test_the_uncompressed_byte_budget_is_enforced():
    # (it is checked on the declared sizes and again on the bytes actually read)
    refused(XLSX, "too large", max_xlsx_uncompressed_bytes=200_000, max_xlsx_ratio=10_000)


def test_too_many_zip_entries_are_refused():
    many = rebuilt({}, {f"xl/extra{i}.txt": b"x" for i in range(30)})
    refused(many, "too many parts", max_xlsx_entries=20)


LAUGHS = (
    b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "aaaaaaaaaa">'
    b'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;"><!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">]>'
    b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>&c;</t></si></sst>'
)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_an_xml_entity_bomb_or_any_doctype_is_refused(encoding):
    payload = LAUGHS if encoding == "utf-8" else LAUGHS.decode().encode("utf-16")
    refused(rebuilt({"xl/sharedStrings.xml": payload}), "forbidden XML declaration")
    external = b'<?xml version="1.0"?><!DOCTYPE x SYSTEM "file:///etc/passwd"><x/>'
    refused(rebuilt({"xl/worksheets/sheet1.xml": external}), "forbidden XML declaration")


def test_too_many_rows_are_refused_in_both_formats():
    refused(HTML, "too many rows", max_rows=50)
    refused(XLSX, "too many rows", max_rows=50)


def test_a_cell_far_to_the_right_is_refused():
    sheet = (
        b'<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/'
        b'2006/main"><sheetData><row r="1"><c r="XFD1" t="inlineStr"><is><t>x</t></is></c></row>'
        b"</sheetData></worksheet>"
    )
    refused(rebuilt({"xl/worksheets/sheet1.xml": sheet}), "too many columns")


def test_the_messages_never_quote_the_file():
    for data in (rebuilt({"xl/sharedStrings.xml": LAUGHS}), HTML):
        with pytest.raises(ReportParseError) as caught:
            parse_report(data, {**LIMITS, "max_rows": 5})
        assert "Test Trader" not in str(caught.value) and len(str(caught.value)) < 80


def test_the_time_budget_stops_analyse_with_a_short_error():
    tight = replace(CONFIG, upload={**CONFIG.upload, "time_budget_seconds": -1})
    with pytest.raises(ReportParseError) as caught:
        analyse(HTML, Sources(None), tight, datetime(2026, 12, 18))
    assert "took too long" in str(caught.value)
    assert analyse(HTML, Sources(None), CONFIG, datetime(2026, 12, 18))["trades"]


def test_analyse_applies_the_upload_limits_of_its_config():
    tiny = replace(CONFIG, upload={**CONFIG.upload, "max_file_bytes": 100})
    with pytest.raises(ReportParseError):
        analyse(HTML, Sources(None), tiny, datetime(2026, 12, 18))
