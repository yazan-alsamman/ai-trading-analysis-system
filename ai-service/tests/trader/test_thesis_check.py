"""The thesis notebooks' number check: a percent scaled twice must fail."""

import pytest

from tools.trader_synth import thesis_support as T


@pytest.fixture(autouse=True)
def _clean():
    T.reset()
    yield
    T.reset()


@pytest.mark.parametrize(
    ("shown", "saved"),
    [
        ("29.0%", "29.0%"),  # saved text already a percent
        ("29.0%", 0.29),  # saved fraction
        ("29%", "29.0%"),
        ("0.29", "29.0%"),  # shown fraction of a saved percent
        ("0.727", 0.7271),
        ("+0.6382", "+0.638238"),
        ("1,818", "1818"),
    ],
)
def test_equal_values_pass(shown, saved):
    T.check("value", shown, saved, "test")


@pytest.mark.parametrize(
    ("shown", "saved"),
    [
        ("2900%", "29.0%"),  # the doubled percent the audit found
        ("2900.0%", "29.0%"),
        ("4890.0%", "48.9%"),
        ("2900%", 0.29),
        ("29.0%", 29.0),  # a saved number already in percent units, scaled again
        ("0.728", 0.7271),  # wrong rounding
    ],
)
def test_planted_wrong_values_fail(shown, saved):
    with pytest.raises(AssertionError):
        T.check("value", shown, saved, "test")
