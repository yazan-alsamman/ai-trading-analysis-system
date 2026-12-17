"""Small helpers, on cases the fixtures do not contain."""

from types import SimpleNamespace

import pytest

from app.report import is_gold_symbol
from app.report.linking import _close_reason, _sl_status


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
        ("buy", 95.0, None, "widened"),  # removed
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
    assert _close_reason(comment) == expected
