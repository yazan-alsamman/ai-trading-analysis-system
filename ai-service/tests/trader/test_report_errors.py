import io
import zipfile

import pytest

from app.trader.report import ReportParseError, parse_report
from tests.trader.conftest import fixture_bytes

HTML = "scenario_fxpro_demo.html"
XLSX = "scenario_fxpro_demo.xlsx"


def edited_html(old: str, new: str) -> bytes:
    text = fixture_bytes(HTML).decode("utf-16")
    assert old in text
    return text.replace(old, new, 1).encode("utf-16")


def zip_without_sheet() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("readme.txt", "hello")
    return out.getvalue()


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"not a report at all",
        bytes(range(256)) * 20,
        b"<html><table><tr><td>Hello</td></tr></table></html>",
        b"PK\x03\x04 garbage",
        zip_without_sheet(),
    ],
    ids=["empty", "text", "binary", "other-html", "bad-zip", "other-zip"],
)
def test_garbage_is_rejected(data):
    with pytest.raises(ReportParseError):
        parse_report(data)


@pytest.mark.parametrize("name", [HTML, XLSX])
@pytest.mark.parametrize("fraction", [0.1, 0.5, 0.8])
def test_truncated_file_is_rejected(name, fraction):
    data = fixture_bytes(name)
    with pytest.raises(ReportParseError):
        parse_report(data[: int(len(data) * fraction)])


@pytest.mark.parametrize(
    "old, new",
    [
        ("<b>Trade History Report</b>", "<b>Otchet</b>"),
        ("<b>Deals</b>", "<b>Sdelki</b>"),
        ("<b>Profit</b>", "<b>Pribyl</b>"),
        (">3707.65<", ">Test Trader 100000001<"),
    ],
    ids=["language", "missing-section", "missing-column", "bad-value"],
)
def test_bad_reports_raise_without_leaking_identity(old, new):
    with pytest.raises(ReportParseError) as caught:
        parse_report(edited_html(old, new))
    message = str(caught.value)
    assert "Test Trader" not in message and "100000001" not in message
    assert caught.value.__suppress_context__ or caught.value.__context__ is None


def test_mismatched_deal_profit_is_an_issue_not_an_error():
    # P1's position profit, -7.50
    report = parse_report(edited_html(">-7.50<", ">-7.00<"))
    found = [(i.code, i.severity, i.section, i.row) for i in report.issues]
    assert found == [("profit_mismatch", "warning", "Positions", 25)]
