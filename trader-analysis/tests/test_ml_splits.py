"""Periods, purging and the embargo."""

from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np
import pytest

from ml import splits
from ml.config import MODEL_PATH, load_model_config
from tests.ml_support import CONFIG

E = CONFIG.embargo  # 124 trading hours
CUT = splits.cutoffs(CONFIG)
M = timedelta(minutes=1)
SCALP, SHORT, INTRADAY = (CONFIG.horizons[n].barrier for n in ("H-scalp", "H-short", "H-intraday"))


def code(entry: datetime, barrier: timedelta) -> int:
    return int(splits.assign(np.array([entry], dtype="datetime64[s]"), barrier, CONFIG)[0])


def test_the_configured_periods_and_embargo():
    assert (CONFIG.train_start, CONFIG.train_end) == (datetime(2021, 9, 1), datetime(2024, 9, 1))
    assert (CONFIG.validation_start, CONFIG.validation_end) == (
        datetime(2024, 9, 1),
        datetime(2025, 7, 1),
    )
    assert CONFIG.test_start == datetime(2025, 7, 1)
    assert CONFIG.longest_barrier == timedelta(hours=8)
    # 124 trading hours = the longest label window incl. the break (9 h) + a trading week (115 h)
    assert E == timedelta(hours=124)
    assert {h.timeframe: h.barrier for h in CONFIG.horizons.values()} == {
        "M1": timedelta(minutes=15), "M5": timedelta(hours=2), "M15": timedelta(hours=8),
    }  # fmt: skip


def test_the_embargo_is_a_label_window_plus_a_trading_week_and_is_checked(tmp_path):
    text = MODEL_PATH.read_text().replace("trading_hours = 124", "trading_hours = 100")
    path = tmp_path / "m.toml"
    path.write_text(text)
    with pytest.raises(ValueError, match="label window plus a trading week"):
        load_model_config(path)


def test_the_embargo_cutoffs_are_124_open_minutes_from_each_boundary():
    from ml.data import integrity as it

    epoch = datetime(1970, 1, 1)
    first = int((CONFIG.train_end - timedelta(days=30) - epoch).total_seconds() // 60)
    last = int((CONFIG.validation_end + timedelta(days=30) - epoch).total_seconds() // 60)
    grid = it.OpenMinutes(first, last, CONFIG.market)

    def minute(d):
        return int((d - epoch).total_seconds() // 60)

    want = 124 * 60
    assert (
        grid.between(
            np.array([minute(CUT.train_embargo_from)]), np.array([minute(CONFIG.train_end)])
        )[0]
        == want
    )
    assert (
        grid.between(
            np.array([minute(CONFIG.validation_start)]),
            np.array([minute(CUT.validation_embargo_to)]),
        )[0]
        == want
    )
    assert (
        grid.between(
            np.array([minute(CUT.validation_embargo_from)]),
            np.array([minute(CONFIG.validation_end)]),
        )[0]
        == want
    )
    # in calendar time it is longer than 124 hours (weekends and daily breaks do not count)
    assert CONFIG.train_end - CUT.train_embargo_from > timedelta(hours=124)
    assert CUT.validation_embargo_to - CONFIG.validation_start > timedelta(hours=124)


def test_train_validation_and_test_with_the_gap_on_both_sides_of_validation():
    v_start, v_end = CONFIG.validation_start, CONFIG.validation_end
    assert code(CONFIG.train_start - M, SCALP) == splits.OUTSIDE
    assert code(CONFIG.train_start, SCALP) == splits.TRAIN
    assert code(CUT.train_embargo_from - M, SCALP) == splits.TRAIN
    assert code(CUT.train_embargo_from, SCALP) == splits.EMBARGO  # the gap before validation
    assert code(v_start - M, SCALP) == splits.EMBARGO
    assert code(v_start, SCALP) == splits.EMBARGO  # and after the boundary
    assert code(CUT.validation_embargo_to - M, SCALP) == splits.EMBARGO
    assert code(CUT.validation_embargo_to, SCALP) == splits.VALIDATION
    assert code(CUT.validation_embargo_from - M, INTRADAY) == splits.VALIDATION
    assert code(CUT.validation_embargo_from, SCALP) == splits.EMBARGO  # before the sealed test
    assert code(v_end - M, SCALP) == splits.EMBARGO
    assert code(CONFIG.test_start, SCALP) == splits.TEST


def test_purging_drops_a_label_window_that_crosses_the_boundary_from_the_earlier_period():
    t_end = CONFIG.train_end
    last_train = CUT.train_embargo_from - M
    assert code(last_train, INTRADAY) == splits.TRAIN  # 8 h barrier stays inside
    long_barrier = timedelta(days=12)  # a barrier longer than the gap
    assert code(last_train, long_barrier) == splits.PURGED
    assert code(CUT.validation_embargo_from - M, long_barrier) == splits.PURGED
    assert code(last_train, t_end - last_train) == splits.TRAIN  # ends exactly at the boundary


def test_no_label_window_of_any_horizon_crosses_a_period_boundary_or_the_gap():
    for horizon in CONFIG.horizons.values():
        for boundary in (CONFIG.train_end, CONFIG.validation_start, CONFIG.validation_end):
            starts = boundary + np.arange(-3000, 3000, 7) * M  # minutes around the boundary
            starts = np.array(starts, dtype="datetime64[s]")
            out = splits.assign(starts, horizon.barrier, CONFIG)
            ends = starts + np.timedelta64(int(horizon.barrier.total_seconds()), "s")
            train, val = out == splits.TRAIN, out == splits.VALIDATION
            assert (ends[train] <= np.datetime64(CONFIG.train_end, "s")).all()
            assert (ends[val] <= np.datetime64(CONFIG.validation_end, "s")).all()
            # the gap E is kept on both sides of validation
            assert (starts[train] < np.datetime64(CUT.train_embargo_from, "s")).all()
            assert (starts[val] >= np.datetime64(CUT.validation_embargo_to, "s")).all()
            assert (starts[val] < np.datetime64(CUT.validation_embargo_from, "s")).all()


def test_a_long_and_a_short_candidate_of_one_timestamp_always_share_a_period():
    rng = np.random.default_rng(3)
    base = np.datetime64("2024-08-20", "s")
    around = base + (rng.integers(0, 24 * 3600 * 400, 20000)).astype("timedelta64[s]")
    for barrier in (SCALP, SHORT, INTRADAY):
        long_side = splits.assign(around, barrier, CONFIG)
        short_side = splits.assign(around, barrier, CONFIG)
        assert (long_side == short_side).all()
    # even if the two barriers differed, the pair is decided together, with the longer one
    longer = timedelta(days=12)
    pair = splits.assign_pairs(around, SCALP, longer, CONFIG)
    assert (pair == splits.assign(around, longer, CONFIG)).all()
    shorter = splits.assign(around, SCALP, CONFIG)
    assert (pair != shorter).any()  # the longer barrier does purge some that the short one keeps


def test_names():
    assert splits.name(splits.PURGED) == "purged" and splits.name(splits.TEST) == "test"
    assert replace(CONFIG).embargo == E
