"""Leakage tests for E6 raw sequences on REAL data (plan: gold_ai/plans/E6_PLAN.md section 2)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import torch

from gold_ai.features import cross
from gold_ai.repr.sequences import CH, NEG, SWAP, Source, bar_arrays, valid
from gold_ai.settings import M1_PATH

pytestmark = pytest.mark.skipif(not M1_PATH.exists(), reason="market data not available")
SLICE = ("2023-01-02", "2023-04-29")


@pytest.fixture(scope="module")
def base():
    from gold_ai.data.bars import load_m1
    from gold_ai.labeling.sampler import decision_grid, prepare_bars
    b = prepare_bars(load_m1().loc[SLICE[0]:SLICE[1]])
    g = decision_grid(b)
    drivers = {s: cross.load_close(s).loc[SLICE[0]:SLICE[1]] for s in cross.SYMBOLS.values()}
    return b, g, drivers


def _scramble_after(b, drivers, t_cut, seed=1):
    rng = np.random.default_rng(seed)
    b2 = b.copy()
    fut = b2.index > t_cut
    k = 1 + rng.normal(0, 0.01, fut.sum())
    for col in ("open", "high", "low", "close"):
        b2.loc[fut, col] = b2.loc[fut, col].to_numpy() * k
    b2.loc[fut, "spread_px"] = b2.loc[fut, "spread_px"].to_numpy() * 3
    b2.loc[fut, "tick_volume"] = b2.loc[fut, "tick_volume"].to_numpy() * 7
    d2 = {}
    for s, x in drivers.items():
        x = x.copy()
        f = x.index > t_cut
        x[f] = x[f].to_numpy() * (1 + rng.normal(0, 0.01, f.sum()))
        d2[s] = x
    return b2, d2


def _windows(b, drivers, idx, shift=0):
    src = Source(bar_arrays(b, drivers), "cpu")
    x1, x15 = src.windows(torch.as_tensor(idx + shift))
    return torch.cat([x1.flatten(1), x15.flatten(1)], 1).numpy()


@pytest.mark.parametrize("q", [0.35, 0.62, 0.9])
def test_windows_do_not_see_the_future(base, q):
    b, g, drivers = base
    i = g["i"].to_numpy()
    i = i[valid(bar_arrays(b, drivers), i)]
    i_cut = int(i[int(len(i) * q)])
    b2, d2 = _scramble_after(b, drivers, b.index[i_cut])
    past, fut = i[i <= i_cut][-3000:], i[i > i_cut][:500]
    assert np.array_equal(_windows(b, drivers, past), _windows(b2, d2, past)), "a window changed with future data"
    assert not np.array_equal(_windows(b, drivers, fut), _windows(b2, d2, fut)), "scramble had no effect"


def test_planted_leak_is_caught(base):
    b, g, drivers = base
    i = g["i"].to_numpy()
    i = i[valid(bar_arrays(b, drivers), i)]
    i_cut = int(i[len(i) // 2])
    b2, d2 = _scramble_after(b, drivers, b.index[i_cut])
    past = i[i <= i_cut][-50:]
    assert not np.array_equal(_windows(b, drivers, past, 1), _windows(b2, d2, past, 1))


def test_mirror_roundtrip_and_rules(base):
    b, g, drivers = base
    src = Source(bar_arrays(b, drivers), "cpu")
    i = g["i"].to_numpy()
    i = torch.as_tensor(i[valid(bar_arrays(b, drivers), i)][:200])
    x1, x15 = src.windows(i)
    m1, m15 = src.windows(i, mirror=True)
    for x, m in ((x1, m1), (x15, m15)):
        back = m[..., src.perm] * src.neg
        assert torch.equal(back, x)
        for c in NEG:
            assert torch.equal(m[..., c], -x[..., c])
        assert torch.equal(m[..., SWAP[0]], x[..., SWAP[1]])
    mixed1, _ = src.windows(i, mirror=torch.arange(len(i)) % 2 == 0)
    assert torch.equal(mixed1[0::2], m1[0::2]) and torch.equal(mixed1[1::2], x1[1::2])
    assert len(CH) == 13
