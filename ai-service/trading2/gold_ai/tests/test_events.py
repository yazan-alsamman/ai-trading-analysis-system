"""Leakage test for statistical events on REAL data (spec: gold_ai/plans/EVENTS_RICHNESS_SPEC.md section 5)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from gold_ai.features import cross
from gold_ai.settings import M1_PATH

pytestmark = pytest.mark.skipif(not M1_PATH.exists(), reason="market data not available")
SLICE = ("2022-01-03", "2022-04-29")


@pytest.fixture(scope="module")
def base():
    from gold_ai.data.bars import load_m1
    from gold_ai.labeling.sampler import prepare_bars
    b = prepare_bars(load_m1().loc[SLICE[0]:SLICE[1]])
    drivers = {s: cross.load_close(s).loc[SLICE[0]:SLICE[1]] for s in cross.SYMBOLS.values()}
    return b, drivers


@pytest.mark.parametrize("q", [0.4, 0.75])
def test_events_do_not_see_the_future(base, q):
    from gold_ai.experiments.events_richness import EVENTS, detect
    b, drivers = base
    cut = b.index[int(len(b) * q)]
    rng = np.random.default_rng(3)
    b2 = b.copy()
    fut = b2.index > cut
    k = 1 + rng.normal(0, 0.01, fut.sum())
    for col in ("open", "high", "low", "close"):
        b2.loc[fut, col] = b2.loc[fut, col].to_numpy() * k
    b2.loc[fut, "tick_volume"] = b2.loc[fut, "tick_volume"].to_numpy() * 9
    d2 = {}
    for s, x in drivers.items():
        x = x.copy()
        f = x.index > cut
        x[f] = x[f].to_numpy() * (1 + rng.normal(0, 0.01, f.sum()))
        d2[s] = x
    e1, e2 = detect(b, drivers), detect(b2, d2)
    i_cut = int(b.index.searchsorted(cut, side="right"))
    assert 0 < i_cut < len(b)
    changed_after = False
    for name in EVENTS:
        a, da = e1[name]
        z, dz = e2[name]
        assert np.array_equal(a[a < i_cut], z[z < i_cut]), f"{name}: events before the cut changed"
        assert np.array_equal(da[a < i_cut], dz[z < i_cut]), f"{name}: directions before the cut changed"
        changed_after |= not np.array_equal(a[a >= i_cut], z[z >= i_cut])
        assert len(a) > 0, f"{name}: no events in the slice"
    assert changed_after, "scramble had no effect after the cut"
