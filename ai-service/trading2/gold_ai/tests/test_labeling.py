"""Synthetic tests of the triple-barrier labeler (plan §8.1)."""
from __future__ import annotations

import numpy as np
import pytest

from gold_ai.labeling.barriers import label

COMM = 0.07
T0 = np.int64(1_700_000_000) * 10**9
MIN = np.int64(60 * 10**9)


def arr(bars, spread=0.2, gaps=None, flat_after=10_000):
    """bars: list of (o, h, l, c). Minute spacing unless gaps={index: minutes_from_prev}."""
    n = len(bars)
    t = T0 + MIN * np.arange(n, dtype=np.int64)
    if gaps:
        for k, mins in gaps.items():
            t[k:] += (mins - 1) * MIN
    a = np.array(bars, dtype=np.float64)
    return dict(o=a[:, 0].copy(), h=a[:, 1].copy(), l=a[:, 2].copy(), c=a[:, 3].copy(),
                sp=np.full(n, spread), t=t, flat=np.full(n, T0 + MIN * flat_after, dtype=np.int64))


def one(a, side, d=1.0, m=1.5, H=5, j=1, gross=False):
    r, reason, k, mfe, mae, amb, fill = label(a, [j], side, d, m, H, COMM, gross=gross)
    return dict(r=r[0], reason=int(reason[0]), k=int(k[0]), mfe=mfe[0], mae=mae[0], ambig=bool(amb[0]), fill=fill[0])


FLAT = (100, 100.05, 99.95, 100)


def test_long_target():
    a = arr([FLAT, (100, 100.1, 99.9, 100), (100, 102, 100, 101.9)])
    x = one(a, +1)
    assert x["fill"] == pytest.approx(100.2)                 # ask = bid + spread
    assert x["reason"] == 2 and x["k"] == 2
    assert x["r"] == pytest.approx((1.5 - COMM) / (1 + COMM))


def test_long_stop_full_minus_one_r():
    a = arr([FLAT, (100, 100.1, 99.9, 100), (100, 100, 98, 98.5)])
    x = one(a, +1)
    assert x["reason"] == 0 and x["r"] == pytest.approx(-1.0)


def test_ambiguous_bar_stop_wins():
    a = arr([FLAT, (100, 100.1, 99.9, 100), (100, 103, 97, 100)])
    x = one(a, +1)
    assert x["reason"] == 0 and x["ambig"] and x["r"] == pytest.approx(-1.0)


def test_gap_through_stop_fills_at_open():
    a = arr([FLAT, (100, 100.1, 99.9, 100), (98.5, 98.6, 98.0, 98.2)])
    x = one(a, +1)
    assert x["reason"] == 1
    assert x["r"] == pytest.approx((98.5 - 100.2 - COMM) / (1 + COMM))


def test_gap_past_target_fills_at_better_open():
    a = arr([FLAT, (100, 100.1, 99.9, 100), (102.5, 102.6, 102.4, 102.5)])
    x = one(a, +1)
    assert x["reason"] == 2 and x["r"] == pytest.approx((102.5 - 100.2 - COMM) / (1 + COMM))


def test_time_exit_at_close_after_H_bars():
    bars = [FLAT] + [(100, 100.3, 99.9, 100.1)] * 10
    a = arr(bars)
    x = one(a, +1, H=5)
    assert x["reason"] == 5 and x["k"] == 5                  # j=1 .. 5 = 5 bars held
    assert x["r"] == pytest.approx((100.1 - 100.2 - COMM) / (1 + COMM))


def test_short_uses_ask_for_exit():
    # short fills at bid 100; stop at 101 checked on ask = bid + 0.2 -> bid high 100.85 triggers
    a = arr([FLAT, (100, 100.1, 99.9, 100), (100, 100.85, 100, 100.5)])
    x = one(a, -1)
    assert x["fill"] == pytest.approx(100.0)
    assert x["reason"] == 0 and x["r"] == pytest.approx(-1.0)


def test_forced_flat_and_data_gap():
    bars = [FLAT] + [(100, 100.3, 99.9, 100.1)] * 10
    x = one(arr(bars, flat_after=3), +1, H=8)                 # bar 3 opens at flat time
    assert x["reason"] == 3 and x["k"] == 3
    y = one(arr(bars, gaps={4: 45}), +1, H=8)                 # bar 4 is 45 min after bar 3
    assert y["reason"] == 4 and y["k"] == 3


def test_gross_has_no_costs():
    a = arr([FLAT, (100, 100.1, 99.9, 100), (100, 102, 100, 101.9)])
    x = one(a, +1, gross=True)
    assert x["fill"] == pytest.approx(100.0) and x["r"] == pytest.approx(1.5)


def test_mirror_symmetry_gross():
    rng = np.random.default_rng(1)
    c = 100 + rng.normal(0, 0.3, 400).cumsum()
    o = np.r_[c[0], c[:-1]]
    hi, lo = np.maximum(o, c) + 0.1, np.minimum(o, c) - 0.1
    up = arr(list(zip(o, hi, lo, c)))
    dn = arr(list(zip(-o, -lo, -hi, -c)))
    js = np.arange(1, 300, 7)
    r1 = label(up, js, +1, 0.8, 1.5, 30, COMM, gross=True)[0]
    r2 = label(dn, js, -1, 0.8, 1.5, 30, COMM, gross=True)[0]
    np.testing.assert_allclose(r1, r2, atol=1e-12)
