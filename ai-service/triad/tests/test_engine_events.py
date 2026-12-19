"""Causality of every event family: events up to bar `cut` must not change when the future is removed or altered."""
import numpy as np
import pandas as pd
import pytest

from tsr import calendar as cal_mod
from tsr.data import load_bars
from tsr.engine.events import FAMILIES, Ctx, all_events


CUTS = ["2024-03-20 14:37",   # inside an M5 bar
        "2024-02-02 13:31",   # one minute after NFP
        "2024-03-08 21:58",   # just before the daily close
        "2024-02-16 08:07",   # inside the London-open window
        "2024-03-15 20:59"]   # Friday, last hour of the week


@pytest.fixture(scope="module")
def base():
    bars = load_bars("XAUUSD", "2024-01-01", "2024-04-15")
    cal = cal_mod.load()
    return bars, cal, all_events(Ctx(bars, cal))


@pytest.fixture(scope="module", params=CUTS)
def data(request, base):
    bars, cal, full = base
    cut_pos = int(bars.index.searchsorted(pd.Timestamp(request.param, tz="UTC"))) - 1
    return bars, cal, cut_pos, full


def _upto(e: pd.DataFrame, cut_pos: int) -> pd.DataFrame:
    return e[e.i <= cut_pos].reset_index(drop=True)


def test_every_family_fires(data):
    *_, full = data
    assert set(full.family) == set(FAMILIES)


def test_truncated_future_changes_nothing(data):
    bars, cal, cut_pos, full = data
    trunc = all_events(Ctx(bars.iloc[:cut_pos + 1], cal))
    pd.testing.assert_frame_equal(_upto(full, cut_pos), _upto(trunc, cut_pos))


def test_altered_future_changes_nothing(data):
    bars, cal, cut_pos, full = data
    b2 = bars.copy()
    n = len(b2) - cut_pos - 1
    shift = np.linspace(0, 120, n)
    for k in ("open", "high", "low", "close"):
        b2.iloc[cut_pos + 1:, b2.columns.get_loc(k)] += shift
    b2.iloc[cut_pos + 1:, b2.columns.get_loc("tick_volume")] *= 5
    alt = all_events(Ctx(b2, cal))
    pd.testing.assert_frame_equal(_upto(full, cut_pos), _upto(alt, cut_pos))
    assert not _upto(full, len(bars)).equals(_upto(alt, len(bars)))   # the future really was different


def test_sides_and_eligibility(data):
    bars, _, _, full = data
    assert full.side.isin([-1, 1]).all()
    assert np.isfinite(full.strength).all()
    ctrl = full[full.family == "CONTROL"]
    assert 0.3 < (ctrl.side > 0).mean() < 0.7
