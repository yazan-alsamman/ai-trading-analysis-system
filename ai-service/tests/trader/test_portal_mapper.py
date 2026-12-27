"""The internal portal mapper and the "stop at entry unknown" rules, on a made-up export."""

import io
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape

import pytest

from app.trader.ledger import Level, build_ledger
from app.trader.rules import Severity, evaluate_rules
from tests.trader.synthetic import CONFIG, hit_positions, hits, statuses
from tools.trader_synth.portal_export import PortalExportError, map_export
from tools.trader_synth.portal_export.mapper import COLUMNS


def xlsx(rows: list[list[str]]) -> bytes:
    xml = []
    for number, row in enumerate(rows, 1):
        cells = "".join(
            f'<c r="{chr(65 + i)}{number}" t="inlineStr"><is><t>{escape(text)}</t></is></c>'
            for i, text in enumerate(row)
        )
        xml.append(f'<row r="{number}">{cells}</row>')
    sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(xml)}</sheetData></worksheet>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return out.getvalue()


def stamp(minute: int) -> str:
    return f"2026-05-04T10:{minute:02d}:00.000Z"


def trade(ticket, opened, closed, profit, *, side="Buy", lots="0.1", price=3000.0,
          close=None, sl="0", tp="0", comment=""):  # fmt: skip
    if close is None:  # a gold profit at 100 a lot
        close = price + profit / (float(lots) * 100) * (1 if side == "Buy" else -1)
    money = f"-${-profit:,.2f}" if profit < 0 else f"${profit:,.2f}"
    return [
        str(ticket), side, lots, "XAUUSD", f"${price:,.2f}", f"${close:,.2f}", stamp(opened),
        stamp(closed), sl, tp, "0", "$0.00", money, f"0d 0h {closed - opened}m 0s", comment,
    ]  # fmt: skip


def money(amount: str, minute: int, comment: str):
    return [
        "1", "Balance", "0", "USD", "$0.00", "$0.00", stamp(minute), stamp(minute), "0", "0",
        "0", "$0.00", amount, "0d 0h 0m 0s", comment,
    ]  # fmt: skip


EXPORT = [
    list(COLUMNS),
    money("$1,000.00", 0, "Deposit"),
    trade(11, 1, 3, -5.0),  # no stop or target
    trade(12, 4, 6, -20.0, sl="2998", comment="[sl 2998.00]"),
    # closed in two parts: both rows carry the original 0.03 lots
    trade(13, 8, 10, 2.0, lots="0.03", close=3002.0),
    trade(13, 8, 12, 8.0, lots="0.03", close=3004.0, sl="3001", tp="3010"),
]


@pytest.fixture(scope="module")
def mapped():
    return map_export(xlsx(EXPORT))


@pytest.fixture(scope="module")
def ledger(mapped):
    return build_ledger(mapped, CONFIG)


@pytest.fixture(scope="module")
def result(mapped, ledger):
    return evaluate_rules(mapped, ledger, CONFIG)


def test_one_position_per_ticket(mapped):
    assert (mapped.source, mapped.time_basis) == (
        "broker_portal_export",
        "utc_claimed_unverified",
    )
    assert (mapped.header.currency, mapped.header.margin_mode) == ("USD", "unknown")
    assert mapped.summary is None and mapped.orders == [] and mapped.open_positions == []
    assert [p.ticket for p in mapped.positions] == [11, 12, 13]
    part = mapped.positions[2]
    volumes = {d.ticket: d.volume for d in mapped.deals}
    assert [volumes[t] for t in part.exit_deals] == [0.01, 0.02]
    assert (part.volume, part.profit, part.final_sl, part.final_tp) == (0.03, 10.0, 3001.0, 3010.0)
    assert part.open_time == datetime(2026, 5, 4, 10, 8) and part.open_time.tzinfo is None
    assert {p.sl_status for p in mapped.positions} == {"initial_unknown"}
    assert mapped.positions[1].close_reason == "sl"
    assert mapped.issues == []


def test_the_balance_is_computed_and_never_confirmed(mapped, ledger):
    assert [d.balance for d in mapped.deals][-1] == 985.0
    assert ledger.balance.status == "not_applicable" and not ledger.balance.ok
    assert {r.balance.level for r in ledger.balance.rows} == {Level.D}
    assert ledger.cash_flows[0].amount.level == Level.P
    assert [i.code for i in ledger.issues] == ["balance_chain_not_applicable"]
    assert Level.C not in {r.entry_price.level for r in ledger.risks}


def test_risk_comes_from_the_final_levels_as_inferred(ledger):
    first, second, third = ledger.risks
    assert (first.risk_stop.value, first.planned_rr.value) == (None, None)
    assert (second.risk_stop.value, second.risk_stop.level) == (2998.0, Level.I)
    assert second.risk_pct.level == Level.I
    assert third.status == "stop_in_profit"
    assert (third.risk_pct.value, third.planned_rr.value) == (None, None)


def test_rules_with_the_stop_at_entry_unknown(result):
    assert hit_positions(result, "M01") == [11]
    (hit,) = hits(result, "M01")
    assert (hit.severity, hit.estimated, hit.levels["stop"]) == (Severity.LOW, True, Level.I)
    assert "only final stops are known" in hit.message
    assert {s.status for s in statuses(result, "M02")} == {"not_assessable_initial_unknown"}
    assert len(statuses(result, "M02")) == 3 and hits(result, "M02") == []
    assert hit_positions(result, "M05") == [11, 12]
    assert all(r.levels["target"] == Level.I for r in hits(result, "M05"))


@pytest.mark.parametrize(
    "rows",
    [
        [["a", "b"]],
        [list(COLUMNS), trade(1, 1, 2, 5.0)[:-3] + ["secret 12345", "x", "y"]],
        [list(COLUMNS), trade(2, 1, 3, 2.0, lots="0.03"), trade(2, 1, 4, 2.0, lots="0.03")],
    ],
    ids=["columns", "bad-row", "parts-do-not-add-up"],
)
def test_errors_show_no_cell_contents(rows):
    with pytest.raises(PortalExportError) as caught:
        map_export(xlsx(rows))
    assert "secret" not in str(caught.value) and "12345" not in str(caught.value)


def test_not_a_workbook():
    with pytest.raises(PortalExportError):
        map_export(b"PK nothing")
