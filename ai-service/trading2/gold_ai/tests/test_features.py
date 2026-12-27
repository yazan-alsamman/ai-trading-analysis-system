"""Leakage tests for features_v1 on REAL data (needs the M1 file and the driver files).

Main test = future-perturbation invariance: scramble every gold and driver price after a cut
bar, recompute all features, and require every decision with i <= cut to be unchanged.
A planted leak (next bar's close) must be caught by the same harness.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from gold_ai import registry
from gold_ai.features import cross
from gold_ai.features.build import compute
from gold_ai.features.registry import FEATURES, NAMES, mirror
from gold_ai.settings import M1_PATH

pytestmark = pytest.mark.skipif(not M1_PATH.exists(), reason="market data not available")
SLICE = ("2023-01-02", "2023-04-29")


@pytest.fixture(autouse=True)
def _tmp_registry(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "REGISTRY", tmp_path)
    yield


@pytest.fixture(scope="module")
def base():
    from gold_ai.data.bars import load_m1
    from gold_ai.labeling.sampler import decision_grid, prepare_bars
    m = load_m1().loc[SLICE[0]:SLICE[1]]
    b = prepare_bars(m)
    g = decision_grid(b)
    drivers = {s: cross.load_close(s).loc[SLICE[0]:SLICE[1]] for s in cross.SYMBOLS.values()}
    return b, g, drivers


def _features(b, g, drivers, monkeypatch, leak=False):
    monkeypatch.setattr(cross, "load_close", lambda s: drivers[s])
    F = compute(b, g)
    if leak:
        F["leak"] = b["close"].shift(-1).to_numpy()[g["i"].to_numpy()]
    return F


def _scramble_after(b, drivers, t_cut, seed=1):
    """Different prices, spreads and volumes for every bar that opens after t_cut."""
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


def _check_cut(base, monkeypatch, q, leak=False):
    b, g, drivers = base
    row = int(len(g) * q)
    i_cut = int(g["i"].iloc[row])
    t_cut = b.index[i_cut]                        # bar i_cut is the last bar known at its decision
    F0 = _features(b, g, drivers, monkeypatch, leak)
    b2, d2 = _scramble_after(b, drivers, t_cut)
    F1 = _features(b2, g, d2, monkeypatch, leak)
    past = g["i"].to_numpy() <= i_cut
    a, c = F0[past], F1[past]
    same = (a == c) | (a.isna() & c.isna()) | np.isclose(a, c, rtol=1e-6, atol=1e-6)
    bad = [col for col in a.columns if not same[col].all()]
    later_changed = not ((F0[~past] == F1[~past]) | (F0[~past].isna() & F1[~past].isna())).all().all()
    return bad, later_changed


@pytest.mark.parametrize("q", [0.35, 0.62, 0.9])
def test_no_feature_sees_the_future(base, monkeypatch, q):
    bad, later_changed = _check_cut(base, monkeypatch, q)
    assert bad == [], f"features changed by future data: {bad}"
    assert later_changed, "scramble had no effect: the test is not testing anything"


def test_planted_leak_is_caught(base, monkeypatch):
    bad, _ = _check_cut(base, monkeypatch, 0.5, leak=True)
    assert bad == ["leak"]


def test_registry_matches_output(base, monkeypatch):
    b, g, drivers = base
    F = _features(b, g, drivers, monkeypatch)
    assert list(F.columns) == NAMES
    assert F.dtypes.eq(np.float32).all()
    assert not np.isinf(F.to_numpy()).any()


def test_mirror_rules():
    for name, spec in FEATURES.items():
        r = spec["mirror"]
        assert r in ("none", "neg", "one_minus") or (r.startswith("swap:") and FEATURES[r[5:]]["mirror"] == "swap:" + name), name
    df = pd.DataFrame({n: [0.3] for n in NAMES})
    df["dhi_60"], df["dlo_60"] = 1.0, 2.0
    m = mirror(df)
    assert m["ret_15"].iloc[0] == -0.3 and m["pos_60"].iloc[0] == pytest.approx(0.7)
    assert m["dhi_60"].iloc[0] == 2.0 and m["dlo_60"].iloc[0] == 1.0 and m["tod_sin"].iloc[0] == 0.3
    pd.testing.assert_frame_equal(mirror(m), df, rtol=1e-12)   # mirror twice = identity
