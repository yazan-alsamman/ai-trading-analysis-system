"""CV1 extraction and scoring (PREREG_CV1 sections 3 and 5)."""

import numpy as np
import pytest

from chartvision.levels import Bars, compute_levels
from cv1.extract import Box, Sides, detector_levels, llm_levels, scale, usable_axis
from cv1.score import (
    error,
    false_levels,
    hodges_lehmann,
    side_error,
    truth,
    wilcoxon_pratt_greater,
)

AXIS = [(100.0, 0.9), (110.0, 0.5), (120.0, 0.1)]


def test_axis_follows_backend_rule():
    assert usable_axis([(100, 0.5)]) == []
    assert usable_axis([(100, 0.5), (110, 0.45)]) == []  # under 10% apart
    assert usable_axis([(100, 0.2), (110, 0.6)]) == []  # higher price lower in the image
    assert usable_axis([(110, 0.5), (100, 0.9)]) == [(100.0, 0.9), (110.0, 0.5)]


def test_scale_uses_extreme_ticks():
    f = scale([*AXIS, (105.0, 0.71)])  # a slightly off middle tick does not bend the scale
    assert f(0.9) == pytest.approx(100)
    assert f(0.1) == pytest.approx(120)
    assert f(0.3) == pytest.approx(115)
    assert scale([(100, 0.5)]) is None


def test_detector_bands_centre_conf_and_sides():
    h = 1000
    boxes = [
        Box("support", 0.9, 0, 880, 10, 920),  # y 0.9 -> 100
        Box("resistance", 0.5, 0, 280, 10, 320),  # y 0.3 -> 115
        Box("resistance", 0.2, 0, 180, 10, 220),  # under CONF: dropped
        Box("support", 0.8, 0, 580, 10, 620),  # y 0.6 -> 107.5, labelled support, above ref
        Box("swing_high", 0.9, 0, 0, 10, 20),  # not a band
    ]
    got = detector_levels(boxes, h, AXIS, ref=105)
    assert got.support == pytest.approx([100])
    assert got.resistance == pytest.approx([107.5, 115])
    assert detector_levels(boxes, h, [], ref=105) == Sides([], [])


def test_max_three_nearest_first():
    got = llm_levels([90, 95, 99, 80], [101, 130, 102, 103], ref=100)
    assert got.support == [99, 95, 90]
    assert got.resistance == [101, 102, 103]


def test_symmetric_error_capped():
    assert side_error([100], [100], 1) == 0
    assert side_error([100], [], 1) == 2
    assert side_error([], [100], 1) == 2
    assert side_error([], [], 1) is None
    # true->pred 0.5; pred->true (0.5 + cap 2) / 2 = 1.25; mean 0.875
    assert side_error([100], [100.5, 110], 1) == pytest.approx(0.875)
    e = error(Sides([90], [110]), Sides([90], []), atr=1)
    assert e == pytest.approx((0 + 2) / 2)
    assert false_levels(Sides([90], [110]), Sides([90.5], [120]), 1) == 1


def test_truth_is_last_150_bars():
    rng = np.random.default_rng(1)
    close = list(2000 + np.cumsum(rng.normal(0, 2, 400)))
    high = [c + 1 for c in close]
    low = [c - 1 for c in close]
    bars = Bars(high, low, close)
    sides, atr, last = truth(bars)
    lv = compute_levels(Bars(high[-150:], low[-150:], close[-150:]))
    assert sides.support == lv.support and sides.resistance == lv.resistance
    assert atr == lv.atr and last == close[-1]


def test_wilcoxon_matches_scipy():
    stats = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(3)
    d = np.round(rng.normal(0.2, 0.6, 60), 1)
    d[:5] = 0
    _, p = wilcoxon_pratt_greater(d)
    ref = stats.wilcoxon(
        d, zero_method="pratt", correction=False, alternative="greater", method="approx"
    )
    assert p == pytest.approx(ref.pvalue, rel=1e-9)


def test_hodges_lehmann():
    assert hodges_lehmann([1, 2, 3]) == 2
    assert hodges_lehmann([0, 0, 10]) == pytest.approx(2.5)
