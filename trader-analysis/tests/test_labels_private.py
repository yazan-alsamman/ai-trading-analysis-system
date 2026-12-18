"""The real label set (needs the private folder): counts and structure only."""

import os
from datetime import datetime
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from ml import lockbox
from ml.labels import build as labels_build
from tests.ml_support import CONFIG

pytestmark = pytest.mark.candles


@pytest.fixture(scope="module")
def built():
    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    if not folder or not list((Path(folder) / "ml").glob("bars_m1_ds-*.parquet")):
        pytest.skip("no bar dataset")
    lockbox.close_final_test()
    report = labels_build.build(Path(folder))
    path = Path(folder) / "ml" / "labels" / f"labels_{report['label_set']['id']}.parquet"
    return report, pq.read_table(path)


def test_only_training_and_validation_and_nothing_reaches_the_boundaries(built):
    _, table = built
    t = table["t"].to_numpy()
    end = table["t_end"].to_numpy()
    period = np.array(table["period"].to_pylist())
    assert set(period) == {"train", "validation"}
    train, val = period == "train", period == "validation"
    c = CONFIG
    as64 = lambda d: np.datetime64(d, "s")  # noqa: E731
    assert t[train].min() >= as64(c.train_start) and end[train].max() <= as64(c.train_end)
    assert t[val].min() >= as64(c.validation_start + c.embargo)
    assert t[train].max() < as64(c.train_end - c.embargo)
    assert end[val].max() <= as64(
        c.validation_end - c.embargo + max(c.window_span(h) for h in c.horizons.values())
    )
    assert end.max() < as64(datetime(2025, 7, 1))
    assert not lockbox.is_open()


def test_weights_pairs_and_the_main_label(built):
    _, table = built
    weight, label = table["weight"].to_numpy(), table["label"].to_numpy(zero_copy_only=False)
    assert ((weight >= 0) & (weight <= 1)).all()
    outcome = np.array(table["outcome"].to_pylist())
    assert (weight[outcome == "ambiguous"] == 0).all() and (
        weight[outcome != "ambiguous"] > 0
    ).all()
    direction = table["direction"].to_numpy()
    horizon = np.array(table["horizon"].to_pylist())
    t = table["t"].to_numpy().astype("datetime64[s]").astype(np.int64)
    for name in ("H-scalp", "H-short", "H-intraday"):
        h = horizon == name
        long_ones = set(t[h & (direction == 1) & (label == 1)])
        short_ones = set(t[h & (direction == -1) & (label == 1)])
        assert not (long_ones & short_ones)
        # the cost-free main label: where neither side is a timeout or ambiguous, exactly one wins
        lo, sh = h & (direction == 1), h & (direction == -1)
        order_l, order_s = np.argsort(t[lo], kind="stable"), np.argsort(t[sh], kind="stable")
        ol, os_ = outcome[lo][order_l], outcome[sh][order_s]
        decided = np.isin(ol, ["profit", "loss"]) & np.isin(os_, ["profit", "loss"])
        assert decided.sum() > 1000
        assert ((ol == "profit")[decided] != (os_ == "profit")[decided]).all()
        # both directions of a kept time are always present together
        assert set(t[h & (direction == 1)]) == set(t[h & (direction == -1)])


def test_the_atr_matches_the_production_code_on_real_bars(built):
    report, _ = built
    for horizon in report["horizons"].values():
        check = horizon["atr_check_vs_production_code_train"]
        assert check["samples"] > 0 and check["max_relative_difference"] < 1e-9
