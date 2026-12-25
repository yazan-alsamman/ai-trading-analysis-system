"""Variants of the real report, built here: other encodings, comma decimals, short rows,
the open sections, netting accounts and identity inside comments."""

import re
from dataclasses import asdict

import pytest

from app.trader.report import ReportParseError, parse_report
from tests.trader.conftest import fixture_bytes

HTML = fixture_bytes("scenario_fxpro_demo.html").decode("utf-16")


def parse_text(text: str, encoding: str = "utf-16"):
    return parse_report(text.encode(encoding))


def edited(old: str, new: str) -> str:
    assert old in HTML
    return HTML.replace(old, new, 1)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_utf8_and_utf16_give_the_same_report(html, encoding):
    assert parse_text(HTML, encoding) == html


def test_comma_decimals(html):
    # every number cell gets a decimal comma, the deposit also a dot for thousands
    text = re.sub(r">(-?\d[\d ]*)\.(\d+)<", r">\1,\2<", HTML.replace("&nbsp;", " "))
    assert "10 000,00" in text and "3707,65" in text
    report = parse_text(text.replace("10 000,00", "10.000,00"))
    assert [p.net_pnl for p in report.positions] == [p.net_pnl for p in html.positions]
    assert [p.open_price for p in report.positions] == [p.open_price for p in html.positions]
    assert report.summary == html.summary
    assert report.balance_operations[0].amount == 10000.0
    assert report.issues == []


def position_row(ticket: str) -> str:
    rows = re.findall(r"<tr[^>]*>.*?</tr>", HTML, re.S)
    return next(row for row in rows if f">{ticket}<" in row)


def test_a_short_row_is_kept_and_reported():
    row = position_row("424291440")
    last_three = list(re.finditer(r"<td[^>]*>.*?</td>", row, re.S))[-3:]
    short = row[: last_three[0].start()] + "</tr>"  # no commission, swap, profit
    report = parse_text(HTML.replace(row, short, 1))

    assert len(report.positions) == 31
    position = report.positions[0]
    assert position.ticket == 424291440 and position.close_price == 3706.65
    assert (position.commission, position.swap, position.profit, position.net_pnl) == (None,) * 4
    assert position.missing_fields == ("commission", "swap", "profit")
    issue = next(i for i in report.issues if i.code == "missing_cells")
    assert (issue.severity, issue.section, issue.row) == ("warning", "Positions", 1)


def test_a_missing_stop_cell_is_not_read_as_a_removed_stop():
    row = position_row("424291440")
    start = row.index('<td class="">3702.50</td>')
    report = parse_text(HTML.replace(row, row[:start] + "</tr>", 1))
    position = report.positions[0]
    assert position.initial_sl == 3702.5
    assert (position.final_sl, position.sl_status, position.sl_locks_profit) == (None,) * 3


def test_removed_stop():
    row = position_row("424291440")
    report = parse_text(HTML.replace(row, row.replace(">3702.50<", "><"), 1))
    assert report.positions[0].sl_status == "removed"


def section(title: str, header: list[str], rows: list[list[str]]) -> str:
    """A section in the style of the real report."""

    def tr(cells):
        return "<tr align='right'>" + "".join(f"<td nowrap>{c}</td>" for c in cells) + "</tr>"

    return (
        f'<tr align="center"><th colspan="14"><div><b>{title}</b></div></th></tr>\n'
        + tr(f"<b>{h}</b>" for h in header)
        + "".join(tr(r) for r in rows)
        + '<tr><td colspan="13" style="height: 10px"></td></tr>\n'
    )


OPEN = section(
    "Open Positions",
    ["Time", "Position", "Symbol", "Type", "Volume", "Price", "S / L", "T / P",
     "Market Price", "Swap", "Profit", "Comment"],
    [["2026.12.17 22:00:00", "424340000", "GOLD", "buy", "0.10", "3710.00", "3705.00", "",
      "3711.00", "0.00", "10.00", "O1"]],
)  # fmt: skip
WORKING = section(
    "Working Orders",
    ["Open Time", "Order", "Symbol", "Type", "Volume", "Price", "S / L", "T / P",
     "Market Price", "State", "Comment"],
    [["2026.12.17 22:01:00", "424340001", "GOLD", "sell limit", "0.02 / 0", "3727.00", "", "",
      "3711.00", "placed", "W"]],
)  # fmt: skip


def with_sections(extra: str) -> str:
    start = HTML.rindex("<tr", 0, HTML.index("Balance:"))
    return HTML[:start] + extra + HTML[start:]


def test_open_positions_and_working_orders(html):
    report = parse_text(with_sections(OPEN + WORKING))

    (position,) = report.open_positions
    assert (position.ticket, position.side, position.volume) == (424340000, "buy", 0.1)
    assert (position.sl, position.tp, position.current_price) == (3705.0, None, 3711.0)
    assert (position.profit, position.comment) == (10.0, "O1")
    (order,) = report.working_orders
    assert (order.type, order.volume_requested, order.price) == ("sell limit", 0.02, 3727.0)

    # the made-up open position has no opening order or deal in this report
    assert [(i.code, i.severity, i.section) for i in report.issues] == [
        ("opening_order_missing", "warning", "Open Positions"),
        ("entry_deal_missing", "warning", "Open Positions"),
    ]
    assert report.positions == html.positions
    assert report.deals == html.deals
    assert report.summary == html.summary


def test_an_unreadable_open_section_does_not_reject_the_report():
    broken = section("Open Positions", ["Time", "Something"], [["2026.12.17 22:00:00", "x"]])
    report = parse_text(with_sections(broken))
    assert report.open_positions == []
    assert [(i.code, i.severity) for i in report.issues] == [("section_unreadable", "error")]


def test_netting_account_is_a_warning():
    report = parse_text(edited("Hedge)", "Netting)"))
    assert report.header.margin_mode == "Netting"
    assert ("netting_account", "warning") in [(i.code, i.severity) for i in report.issues]


def test_name_and_account_typed_into_comments_are_removed():
    text = edited(">T1 SL+TP<", ">for Test Trader 100000001<")
    text = text.replace(">User with ID 00000000-0000-0000<", ">to 100000001, TEST TRADER<")
    report = parse_text(text)
    assert report.positions[0].comment == "for [redacted] [redacted]"
    assert report.balance_operations[0].comment == "to [redacted], [redacted]"
    dump = str(asdict(report)).lower()
    assert "test trader" not in dump and "100000001" not in dump


def test_unknown_language_is_unsupported():
    with pytest.raises(ReportParseError, match="unsupported report language or format"):
        parse_text(edited("<b>Trade History Report</b>", "<b>Otchet</b>"))
