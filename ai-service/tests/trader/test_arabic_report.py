"""The Arabic-UI report (mt5_ar): the same account and data as the English Close By report."""

from dataclasses import asdict, replace
from datetime import datetime

import pytest

from app.trader.analysis import Sources, analyse, validate_report
from app.trader.report import ReportParseError, parse_report
from app.trader.report.parser import _local, _number
from app.trader.report.profiles import MT5_AR, MT5_EN
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG

EN, AR = "scenario_closeby_fxpro_demo.html", "scenario_closeby_fxpro_demo_ar.html"


@pytest.fixture(scope="module")
def pair():
    return parse_report(fixture_bytes(EN)), parse_report(fixture_bytes(AR))


def unraw(items):
    """The parsed values; ``raw_cells`` keep the report's own text (a space or a comma)."""
    return [replace(item, raw_cells=()) for item in items]


def test_the_profile_is_found_from_the_section_titles(pair):
    english, arabic = pair
    assert (english.profile, arabic.profile) == ("mt5_en", "mt5_ar")
    assert arabic.issues == []  # nothing unknown, nothing missing


def test_the_same_data_gives_identical_parsed_content(pair):
    english, arabic = pair
    assert len(arabic.positions) == 41 and len(arabic.deals) == 84 and len(arabic.orders) == 86
    for part in ("positions", "orders", "deals", "balance_operations"):
        assert unraw(getattr(english, part)) == unraw(getattr(arabic, part)), part
    assert english.summary == arabic.summary
    a, b = asdict(english.header), asdict(arabic.header)
    assert {k: v for k, v in a.items() if k != "report_date_local"} == {
        k: v for k, v in b.items() if k != "report_date_local"
    }
    assert english.header.report_date_local != arabic.header.report_date_local
    assert english.issues == arabic.issues
    assert english.open_positions == arabic.open_positions == []


def test_only_the_thousands_mark_differs_in_the_raw_text(pair):
    english, arabic = pair

    def plain(cells):
        return [c.replace(" ", "").replace(",", "") for c in cells]

    for e, a in zip(english.deals, arabic.deals, strict=True):
        assert plain(e.raw_cells) == plain(a.raw_cells)


def test_analyse_gives_identical_rule_results(pair):
    when = datetime(2026, 12, 18, 16, 0)
    en = analyse(fixture_bytes(EN), Sources(None), CONFIG, when)
    ar = analyse(fixture_bytes(AR), Sources(None), CONFIG, when)
    assert validate_report(ar) == []
    assert en["rules"] == ar["rules"]
    assert en["trades"] == ar["trades"]
    assert en["profile"] == ar["profile"]
    assert ar["input_summary"]["language_profile"] == "mt5_ar"
    assert en["input_summary"]["language_profile"] == "mt5_en"


def test_privacy_of_the_arabic_file(pair):
    arabic = pair[1]
    dump = str(asdict(arabic)).lower()
    assert "test trader" not in dump and "100000001" not in dump
    assert arabic.header.account_masked == "****0001"
    result = analyse(fixture_bytes(AR), Sources(None), CONFIG, datetime(2026, 12, 18, 16, 0))
    assert "test trader" not in str(result).lower() and "100000001" not in str(result)


# --- numbers --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, value",
    [("9,666.32", 9666.32), ("10,000.00", 10000.0), ("1,234", 1234.0), ("-1,234.5", -1234.5),
     ("9 666.32", 9666.32), ("0.01", 0.01), ("12,345,678", 12345678.0), ("26,266.84%", 26266.84)],
)  # fmt: skip
def test_in_arabic_the_comma_is_always_thousands(text, value):
    assert _number(_local(text, MT5_AR)) == value


def test_english_rule_is_unchanged():
    assert _number(_local("9 666.32", MT5_EN)) == 9666.32
    assert _number(_local("1,234", MT5_EN)) == 1.234  # the English notation's own rule


def test_the_arabic_summary_balance_comes_through(pair):
    english, arabic = pair
    assert arabic.summary == english.summary and arabic.summary.balance > 1000


# --- unknown sections -----------------------------------------------------------------------------


def arabic_with_section(title: str, after: str | None = None) -> bytes:
    text = fixture_bytes(AR).decode("utf-16")
    marker = "<b>النتائج</b>"
    assert marker in text
    row = f'<tr><th colspan="14"><b>{title}</b></th></tr>'
    start = text.rfind("<tr", 0, text.index(marker))
    return (text[:start] + row + text[start:]).encode("utf-16")


def test_an_unknown_section_after_the_deals_warns_and_is_not_merged():
    parsed = parse_report(arabic_with_section("قسم جديد"))
    base = parse_report(fixture_bytes(AR))
    codes = {i.code: i for i in parsed.issues}
    assert codes["unknown_section"].message == "unknown section قسم جديد"
    assert codes["unknown_section"].severity == "warning"
    assert "open_positions_may_be_missing" not in codes  # the Arabic titles are known now
    assert parsed.deals == base.deals and parsed.summary == base.summary  # nothing merged


def test_a_profile_without_open_titles_warns_that_open_positions_may_be_missing():
    text = fixture_bytes(AR).decode("utf-16")
    start = text.rfind("<tr", 0, text.index("<b>النتائج</b>"))
    row = '<tr><th colspan="14"><b>قسم جديد</b></th></tr>'
    data = (text[:start] + row + text[start:]).encode("utf-16")
    import app.trader.report.parser as parser

    unknown = replace(MT5_AR, open_sections_known=False)
    original = parser.PROFILES
    parser.PROFILES = (unknown,)
    try:
        codes = [i.code for i in parse_report(data).issues]
    finally:
        parser.PROFILES = original
    assert codes == ["unknown_section", "open_positions_may_be_missing"]


def test_an_unknown_section_in_english_warns_without_the_open_positions_note():
    text = fixture_bytes(EN).decode("utf-16")
    start = text.rfind("<tr", 0, text.index("<b>Results</b>"))
    row = '<tr><th colspan="14"><b>Something New</b></th></tr>'
    parsed = parse_report((text[:start] + row + text[start:]).encode("utf-16"))
    assert [i.code for i in parsed.issues] == ["unknown_section"]
    assert parsed.deals == parse_report(fixture_bytes(EN)).deals


def test_an_unrecognised_language_is_still_unsupported():
    text = fixture_bytes(AR).decode("utf-16").replace("الصفقات", "Sdelki", 1)
    with pytest.raises(ReportParseError, match="unsupported report language or format"):
        parse_report(text.encode("utf-16"))


def test_profile_flags():
    assert MT5_AR.comma_is_thousands and MT5_AR.open_sections_known
    assert not MT5_EN.comma_is_thousands and MT5_EN.open_sections_known
    assert replace(MT5_AR).words is MT5_EN.words


# --- the Arabic report with an open position and a working order ---------------------------------

OPEN_AR = "scenario_open_fxpro_demo_ar.html"
OPEN_TICKET, ORDER_TICKET = 425106596, 425111338


@pytest.fixture(scope="module")
def open_ar():
    return parse_report(fixture_bytes(OPEN_AR))


def test_counts_and_no_issues(open_ar):
    assert open_ar.profile == "mt5_ar" and open_ar.issues == []
    assert (len(open_ar.positions), len(open_ar.open_positions), len(open_ar.working_orders)) == (
        41, 1, 1)  # fmt: skip
    assert (len(open_ar.orders), len(open_ar.deals), len(open_ar.balance_operations)) == (87, 85, 1)


def test_the_open_position(open_ar):
    (p,) = open_ar.open_positions
    assert (p.ticket, p.symbol, p.side, p.volume) == (OPEN_TICKET, "GOLD", "buy", 0.01)
    assert (p.open_price, p.sl, p.tp, p.current_price, p.profit) == (
        3630.19,
        None,
        None,
        3635.61,
        5.42,
    )
    assert p.open_time == datetime(2026, 12, 18, 16, 45, 8) and not p.comment
    assert OPEN_TICKET not in [c.ticket for c in open_ar.positions]  # not counted as closed
    assert p.opened_by == "market" and p.entry_deals == (390031560,)
    opening = next(o for o in open_ar.orders if o.ticket == OPEN_TICKET)
    assert (opening.type, opening.price, opening.state) == ("buy", None, "filled")
    assert next(d for d in open_ar.deals if d.ticket == 390031560).direction == "in"


def test_the_working_order(open_ar):
    (o,) = open_ar.working_orders
    assert (o.ticket, o.symbol, o.type, o.price, o.state) == (
        ORDER_TICKET, "GOLD", "buy limit", 3612.91, "placed")  # fmt: skip
    assert (o.volume_requested, o.volume_filled) == (0.01, 0.0)
    assert (o.sl, o.tp, o.current_price) == (None, None, 3635.76)
    assert o.open_time == datetime(2026, 12, 18, 16, 48, 8)
    assert ORDER_TICKET not in [x.ticket for x in open_ar.orders]


def test_the_arabic_summary_with_open_trades(open_ar):
    s = open_ar.summary
    assert (s.balance, s.floating_pl, s.equity, s.margin, s.free_margin) == (
        9666.28, 5.42, 9671.70, 36.30, 9635.40)  # fmt: skip
    assert s.margin_level_pct == 26643.80


def test_analyse_validates_and_flags_the_open_position(open_ar):
    result = analyse(fixture_bytes(OPEN_AR), Sources(None), CONFIG, datetime(2026, 12, 18, 18, 0))
    assert validate_report(result) == []
    assert result["input_summary"]["language_profile"] == "mt5_ar"
    fired = {
        h["rule"] for h in result["rules"]["results"] if OPEN_TICKET in h["scope"]["positions"]
    }
    assert {"M01", "M05"} <= fired


def test_privacy_of_the_open_report(open_ar):
    assert "test trader" not in str(asdict(open_ar)).lower() and "100000001" not in str(open_ar)
    result = analyse(fixture_bytes(OPEN_AR), Sources(None), CONFIG, datetime(2026, 12, 18, 18, 0))
    assert "test trader" not in str(result).lower() and "100000001" not in str(result)
