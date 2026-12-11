"""Leakage tests for features_brk_v1 on REAL data (same harness as test_features.py)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from gold_ai.features.breaks import FEATURES, NAMES, break_features, mirror
from gold_ai.settings import M1_PATH

pytestmark = pytest.mark.skipif(not M1_PATH.exists(), reason="market data not available")
SLICE = ("2023-01-02", "2023-04-29")


@pytest.fixture(scope="module")
def base():
    from gold_ai.data.bars import load_m1
    from gold_ai.labeling.sampler import decision_grid, prepare_bars
    b = prepare_bars(load_m1().loc[SLICE[0]:SLICE[1]])
    return b, decision_grid(b)


def _scramble_after(b, t_cut, seed=1):
    rng = np.random.default_rng(seed)
    b2 = b.copy()
    fut = b2.index > t_cut
    k = 1 + rng.normal(0, 0.01, fut.sum())
    for col in ("open", "high", "low", "close"):
        b2.loc[fut, col] = b2.loc[fut, col].to_numpy() * k
    return b2


def _check(base, q, leak=False):
    b, g = base
    i_cut = int(g["i"].iloc[int(len(g) * q)])
    t_cut = b.index[i_cut]

    def feats(bb):
        F = break_features(bb, g)
        if leak:
            F["leak"] = bb["close"].shift(-1).to_numpy()[g["i"].to_numpy()]
        return F
    F0, F1 = feats(b), feats(_scramble_after(b, t_cut))
    past = g["i"].to_numpy() <= i_cut
    a, c = F0[past], F1[past]
    same = (a == c) | (a.isna() & c.isna()) | np.isclose(a, c, rtol=1e-9, atol=1e-9)
    bad = [col for col in a.columns if not same[col].all()]
    later = not ((F0[~past] == F1[~past]) | (F0[~past].isna() & F1[~past].isna())).all().all()
    return bad, later


@pytest.mark.parametrize("q", [0.35, 0.62, 0.9])
def test_no_break_feature_sees_the_future(base, q):
    bad, later = _check(base, q)
    assert bad == [], f"features changed by future data: {bad}"
    assert later, "scramble had no effect"


def test_planted_leak_is_caught(base):
    bad, _ = _check(base, 0.5, leak=True)
    assert bad == ["leak"]


def test_registry_and_values(base):
    b, g = base
    F = break_features(b, g)
    assert list(F.columns) == NAMES and len(NAMES) == 12
    assert (F[["n_up_today", "n_dn_today"]] >= 0).all().all()
    assert F.notna().any().all(), "a feature is never defined"


def test_mirror_roundtrip(base):
    b, g = base
    F = break_features(b, g)
    pd.testing.assert_frame_equal(mirror(mirror(F)), F)
    assert set(FEATURES) == set(NAMES)


def test_break_definition_by_hand(base):
    """Brute-force R25 and PD breaks for every bar of 5 days; must equal break_flags exactly."""
    from gold_ai.features.breaks import break_flags
    b, _ = base
    ups, dns = break_flags(b)
    days = pd.Index(b["tday"].unique())
    td = b["tday"].to_numpy()
    for day in days[[10, 25, 40, 55, 70]]:
        k_idx = np.flatnonzero(td == day)
        prev = b[b["tday"] == days[days.get_loc(day) - 1]]
        ph, pl = prev["high"].max(), prev["low"].min()
        c = b["close"].to_numpy()
        for k in k_idx[1:]:
            a, z = c[k - 1], c[k]
            mults = np.arange(np.floor(min(a, z) / 25) * 25 - 25, max(a, z) + 50, 25)
            assert ups["r25"][k] == any(a <= L < z for L in mults), k
            assert dns["r25"][k] == any(a >= L > z for L in mults), k
            assert ups["pd"][k] == (a <= ph < z), k
            assert dns["pd"][k] == (a >= pl > z), k
        assert not ups["r25"][k_idx[0]] and not dns["pd"][k_idx[0]]      # first bar of the day never breaks
