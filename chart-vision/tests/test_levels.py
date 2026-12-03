"""The labels must be the backend engine's levels: compare with its own source."""

import ast
from pathlib import Path

import numpy as np
import pytest

from chartvision import levels

ENGINE = Path(__file__).resolve().parents[2] / "backend" / "app" / "vision" / "engine.py"
NAMES = {"Bars", "Levels", "ema", "atr", "trend_of", "pivots", "cluster", "compute_levels"}
CONSTS = {"PIVOT", "MERGE_ATR", "ZONE_ATR", "MAX_LEVELS"}


def backend():
    """The backend's level functions, taken from engine.py without importing the backend."""
    tree = ast.parse(ENGINE.read_text())
    keep = [
        n
        for n in tree.body
        if (isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in NAMES)
        or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") in CONSTS for t in n.targets))
    ]
    ns: dict = {}
    head = "from dataclasses import dataclass, field\nfrom typing import Literal, Any\n"
    exec(compile(head, "head", "exec"), ns)  # noqa: S102  (the backend source, to compare)
    exec(compile(ast.Module(keep, []), str(ENGINE), "exec"), ns)  # noqa: S102  (the backend source, to compare)
    return ns


def walk(seed: int, n: int = 300):
    rng = np.random.default_rng(seed)
    close = 2000 + np.cumsum(rng.normal(0, 2, n))
    high = close + rng.uniform(0, 3, n)
    low = close - rng.uniform(0, 3, n)
    return [float(v) for v in high], [float(v) for v in low], [float(v) for v in close]


def test_constants_match():
    ns = backend()
    for name in CONSTS:
        assert getattr(levels, name) == ns[name], name


@pytest.mark.parametrize("seed", range(20))
def test_same_levels_as_backend(seed):
    ns = backend()
    h, lo, c = walk(seed, 60 + seed * 12)
    ours = levels.compute_levels(levels.Bars(h, lo, c))
    theirs = ns["compute_levels"](ns["Bars"](h, lo, c))
    assert ours.support == theirs.support
    assert ours.resistance == theirs.resistance
    assert ours.atr == theirs.atr
    assert ours.trend == theirs.trend


def test_pivot_indices_agree_with_pivots():
    h, lo, c = walk(7)
    bars = levels.Bars(h, lo, c)
    hi_i, lo_i = levels.pivot_indices(bars)
    assert levels.pivots(bars) == ([h[i] for i in hi_i], [lo[i] for i in lo_i])
    assert backend()["pivots"](bars) == levels.pivots(bars)


def test_pivot_needs_k_bars_after_it():
    """A swing is only confirmed PIVOT bars later: the last PIVOT bars are never swings."""
    h, lo, c = walk(3, 100)
    h[-1] = max(h) + 50  # a new high on the last bar
    hi_i, _ = levels.pivot_indices(levels.Bars(h, lo, c))
    assert all(i < 100 - levels.PIVOT for i in hi_i)
