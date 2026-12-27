"""Small helpers, on cases the fixtures do not contain."""

from types import SimpleNamespace

import pytest

from app.trader.report import is_gold_symbol
from app.trader.report.linking import _close_reason, _sl_locks_profit, _sl_status
from app.trader.report.parser import _number
from app.trader.report.profiles import MT5_EN


@pytest.mark.parametrize("symbol", ["GOLD", "XAUUSD", "XAUUSD.r", "GOLD.x", "gold"])
def test_gold_symbols(symbol):
    assert is_gold_symbol(symbol)


@pytest.mark.parametrize("symbol", ["EURUSD", "XAGUSD", "XAUEUR", "GOLDMAN", ""])
def test_other_symbols(symbol):
    assert not is_gold_symbol(symbol)


@pytest.mark.parametrize(
    "side, initial, final, expected",
    [
        ("buy", None, None, "none"),
        ("buy", None, 95.0, "added_after_entry"),
        ("buy", 95.0, 95.0, "unchanged"),
        ("buy", 95.0, 90.0, "widened"),
        ("buy", 95.0, 98.0, "tightened"),
        ("buy", 95.0, 110.0, "tightened"),  # trailed into profit, further from entry
        ("sell", 105.0, 110.0, "widened"),
        ("sell", 105.0, 90.0, "tightened"),
        ("buy", 95.0, None, "removed"),
    ],
)
def test_sl_status(side, initial, final, expected):
    position = SimpleNamespace(side=side, open_price=100.0, initial_sl=initial, final_sl=final)
    assert _sl_status(position, 0.01) == expected


@pytest.mark.parametrize(
    "comment, expected",
    [
        ("[sl 3711.84]", "sl"),
        ("[tp 3711.52]", "tp"),
        ("[so 45.00%/12.30]", "stop_out"),
        ("", "manual_or_unknown"),
        ("sl moved by me", "manual_or_unknown"),
    ],
)
def test_close_reason(comment, expected):
    assert _close_reason(comment, MT5_EN) == expected


@pytest.mark.parametrize(
    "side, final, expected",
    [
        ("buy", None, False),
        ("buy", 95.0, False),
        ("buy", 100.0, True),  # break even
        ("buy", 105.0, True),
        ("sell", 105.0, False),
        ("sell", 95.0, True),
    ],
)
def test_sl_locks_profit(side, final, expected):
    position = SimpleNamespace(side=side, open_price=100.0, final_sl=final, missing_fields=())
    assert _sl_locks_profit(position) is expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("3707.65", 3707.65),
        ("3707,65", 3707.65),
        ("10 000.00", 10000.0),
        ("10 000,00", 10000.0),
        ("10\xa0000,00", 10000.0),
        ("10.000,00", 10000.0),
        ("10,000.00", 10000.0),
        ("-1 234,5", -1234.5),
        ("0,00%", 0.0),
    ],
)
def test_numbers(text, expected):
    assert _number(text) == expected
