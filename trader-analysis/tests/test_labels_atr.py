"""R is the ATR of rule C01: checked against the production code (app/context)."""

from datetime import datetime, timedelta

import numpy as np
import pytest

from app.context.frames import Frames
from app.context.indicators import atr
from app.market.candles import Bar, MemorySource
from ml import splits
from ml.labels import series as series_mod
from ml.labels.series import Series
from tests.ml_support import CONFIG, EPOCH, flat_table, minutes, open_minutes

TIMES = open_minutes(datetime(2023, 1, 8, 23), datetime(2023, 1, 12, 0))  # Sun 18:00 NY - Wed


def random_walk_table():
    rng = np.random.default_rng(42)
    n = len(TIMES)
    close = 1900 + np.cumsum(rng.normal(0, 0.4, n))
    edits = {}
    for i, m in enumerate(TIMES):
        o = close[i - 1] if i else close[0]
        spread = abs(rng.normal(0.5, 0.3))
        edits[int(m)] = {
            "o": o, "c": close[i], "h": max(o, close[i]) + spread, "l": min(o, close[i]) - spread,
            "sp": int(rng.integers(5, 30)),
        }  # fmt: skip
    return flat_table(TIMES, edits=edits), edits


@pytest.mark.parametrize("name", ["H-scalp", "H-short", "H-intraday"])
def test_r_equals_the_production_atr_of_the_closed_bars(name):
    horizon = CONFIG.horizons[name]
    table, edits = random_walk_table()
    bars = [
        Bar(EPOCH + timedelta(minutes=int(m)), e["o"], e["h"], e["l"], e["c"], 10, 2500, 0.1)
        for m, e in edits.items()
    ]
    frames = Frames(MemorySource(bars, CONFIG.market), "Europe/Athens", CONFIG.context)
    s = Series.from_table(table, CONFIG)
    start = minutes(datetime(2023, 1, 11, 6, 0))
    t = np.arange(start, start + 600, 5, dtype=np.int64)
    ev = series_mod.evaluate(s, t, np.full(len(t), splits.TRAIN, np.int8), horizon, CONFIG)
    assert ev.kept.sum() > 50
    for i in np.flatnonzero(ev.kept)[::7]:
        when = EPOCH + timedelta(minutes=int(t[i]))
        closed = frames.closed_bars(horizon.timeframe, when, CONFIG.context["warmup_bars"])
        expected = atr(closed, CONFIG.context["atr_period"])[-1]
        assert ev.r[i] == pytest.approx(expected * CONFIG.labels["r_atr_multiple"], rel=1e-12)
        # the entry bar is the M1 bar that closed at t
        assert ev.close[i] == pytest.approx(edits[int(t[i]) - 1]["c"])
        assert ev.spread[i] == pytest.approx(edits[int(t[i]) - 1]["sp"] * 0.01)
