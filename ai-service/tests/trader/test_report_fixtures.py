"""The parser against the two real (anonymised) exports of one account."""

import csv
import io
from dataclasses import asdict, replace
from datetime import datetime

import pytest

from tests.trader.conftest import fixture_bytes


def csv_rows(name):
    return list(csv.DictReader(io.StringIO(fixture_bytes(name).decode("utf-8-sig"))))


FACTS = csv_rows("scenario_facts.csv")


def test_html_and_xlsx_agree(html, xlsx):
    # the cell layouts differ between the formats, and only HTML has position comments
    assert [replace(p, comment=None, raw_cells=()) for p in html.positions] == [
        replace(p, raw_cells=()) for p in xlsx.positions
    ]
    for name in ("orders", "deals", "balance_operations"):
        first, second = ([replace(r, raw_cells=()) for r in getattr(x, name)] for x in (html, xlsx))
        assert first == second
    assert html.summary == xlsx.summary
    # the two files were exported a minute apart
    assert replace(html.header, report_date_local=None) == replace(
        xlsx.header, report_date_local=None
    )


def test_counts_and_header(report):
    assert len(report.positions) == 31
    assert len(report.deals) == 64
    assert [b.amount for b in report.balance_operations] == [10000.0]
    assert report.issues == []
    header = report.header
    assert (header.account_masked, header.currency) == ("****0001", "USD")
    assert (header.account_type, header.margin_mode) == ("demo", "Hedge")
    assert report.summary.balance == report.summary.equity == 9704.30


def test_positions_and_cancelled_pendings_cover_the_expected_rows(report):
    pendings = [o for o in report.orders if o.state == "canceled"]
    expected = {int(r["position"]) for r in csv_rows("scenario_expected.csv")}
    assert len(expected) == 34
    assert len(pendings) == 3
    assert {p.ticket for p in report.positions} | {o.ticket for o in pendings} == expected
    assert all(o.volume_requested == 0.01 and o.volume_filled == 0 for o in pendings)
    assert all(o.price and o.done_time > o.open_time for o in pendings)


def test_every_position_links_to_its_deals(report):
    linked = [t for p in report.positions for t in p.entry_deals + p.exit_deals]
    assert all(p.entry_deals and p.exit_deals for p in report.positions)
    assert sorted(linked) == sorted(d.ticket for d in report.deals if d.symbol)


def test_position_comments_come_from_html(html, xlsx):
    assert html.positions[0].comment == "T1 SL+TP"
    assert all(p.comment is None for p in xlsx.positions)


def test_partial_close_and_close_reasons(report):
    by_ticket = {p.ticket: p for p in report.positions}
    assert len(by_ticket[424334859].exit_deals) == 2  # P1
    assert by_ticket[424335660].close_reason == "tp"  # TP1
    assert by_ticket[424337543].close_reason == "sl"  # SL1
    assert by_ticket[424337543].exit_comment == "[sl 3711.84]"
    assert [p.symbol for p in report.positions if not p.is_gold] == ["EURUSD"]


@pytest.mark.parametrize("fact", FACTS, ids=[f["code"] for f in FACTS])
def test_facts(report, fact):
    position = {p.ticket: p for p in report.positions}[int(fact["position"])]

    def number(key):
        return float(fact[key]) if fact[key] else None

    assert (position.symbol, position.side) == (fact["symbol"], fact["side"])
    assert position.volume == number("lots")
    assert position.open_price == number("entry")
    assert position.initial_sl == number("initial_sl")
    assert position.final_sl == number("final_sl")
    assert position.initial_tp == number("initial_tp")
    assert position.final_tp == number("final_tp")
    status = position.sl_status.replace("_", " ")
    assert ("" if status in ("none", "unchanged") else status) == fact["sl_change"]
    assert position.net_pnl == pytest.approx(number("net_pnl"), abs=0.005)
    assert position.close_reason == fact["close_reason"].replace("/", "_or_")


def test_times_are_the_report_times_without_a_zone(report):
    position = {p.ticket: p for p in report.positions}[424331707]
    assert position.open_time == datetime(2026, 12, 17, 21, 45, 20)
    assert position.open_time.tzinfo is None


def test_identity_is_never_kept(report):
    for text in (repr(report), str(report), str(asdict(report))):
        assert "Test Trader" not in text
        assert "100000001" not in text


def test_rows_keep_their_cells(report):
    rows = report.positions + report.orders + report.deals + report.balance_operations
    assert all(r.raw_cells and r.missing_fields == () for r in rows)
    assert "424291440" in report.positions[0].raw_cells


def test_stops_that_lock_profit(report):
    assert [p.ticket for p in report.positions if p.sl_locks_profit] == []
