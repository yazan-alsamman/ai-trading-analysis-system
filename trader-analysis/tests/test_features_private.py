"""The real feature set (needs the private folder): structure, truncation on real bars."""

import json
import os
from datetime import timedelta
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from ml import lockbox
from ml.data.access import BarStore, read_derived
from ml.features import build as features_build
from ml.features import compute, spec
from ml.labels.series import Series
from tests.ml_support import CONFIG, calendar_index

pytestmark = pytest.mark.candles
EPOCH = np.datetime64("1970-01-01T00:00", "m")
SAMPLES = 2000  # per horizon, across both periods


@pytest.fixture(scope="module")
def built():
    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    if not folder or not list((Path(folder) / "ml").glob("bars_m1_ds-*.parquet")):
        pytest.skip("no bar dataset")
    if not list((Path(folder) / "ml" / "labels").glob("labels_ls-*.parquet")):
        pytest.skip("no label set")
    lockbox.close_final_test()
    report = features_build.build(Path(folder))
    fid = report["feature_set"]["id"]
    return Path(folder), report, Path(folder) / "ml" / "features" / f"features_{fid}.parquet"


def test_the_table_has_exactly_the_allowed_columns_and_the_label_rows(built):
    folder, report, path = built
    table = read_derived(path)
    assert table.column_names == ["t", "horizon", "direction", *[
        n for n in spec.feature_names(CONFIG) if n not in ("horizon", "direction")
    ]]  # fmt: skip
    assert set(table.column_names) - {"t"} <= set(spec.feature_names(CONFIG))
    labels = read_derived(
        folder / "ml" / "labels" / f"labels_{report['feature_set']['label_set_id']}.parquet",
        ["t", "horizon", "direction", "period"],
    )
    for key in ("t", "horizon", "direction"):
        assert table[key].to_pylist() == labels[key].to_pylist() if key != "t" else True
    assert np.array_equal(table["t"].to_numpy(), labels["t"].to_numpy())
    assert table.num_rows == labels.num_rows
    meta = pq.read_schema(path).metadata
    assert json.loads(meta[b"feature_set"])["id"] == report["feature_set"]["id"]
    assert json.loads(meta[b"timeframes"])["H-intraday"] == ["M15", "H1", "H4"]


def test_only_training_and_validation_candidates_and_the_embargo_is_the_configured_one(built):
    _, report, path = built
    t = read_derived(path, ["t"])["t"].to_numpy()
    assert t.max() < np.datetime64(CONFIG.validation_end - CONFIG.embargo)
    assert report["embargo"]["hours"] == CONFIG.embargo.total_seconds() / 3600
    assert report["embargo"]["required_feature_lookback_hours"] <= 877
    assert not lockbox.is_open()


def test_long_and_short_rows_are_negatives_for_directional_features(built):
    _, _, path = built
    table = read_derived(path)
    direction = table["direction"].to_numpy()
    h = np.array(table["horizon"].to_pylist())
    rows = np.flatnonzero((h == "H-short") & (direction == 1))
    other = np.flatnonzero((h == "H-short") & (direction == -1))
    assert (
        len(rows) == len(other)
        and (table["t"].to_numpy()[rows] == table["t"].to_numpy()[other]).all()
    )
    directional = {d.name for d in spec.feature_defs(CONFIG) if d.directional}
    for d in spec.feature_defs(CONFIG):
        if d.name in ("horizon", "direction", "session"):
            continue
        a = table[d.name].to_numpy(zero_copy_only=False)[rows]
        b = table[d.name].to_numpy(zero_copy_only=False)[other]
        assert np.array_equal(a, -b if d.name in directional else b, equal_nan=True), d.name


def test_truncation_on_real_bars_at_least_2000_candidates_per_horizon(built):
    folder, report, path = built
    store = BarStore.find(folder, config=CONFIG)
    table = read_derived(path)
    t_all = table["t"].to_numpy().astype("datetime64[m]")
    h_all = np.array(table["horizon"].to_pylist())
    d_all = table["direction"].to_numpy()
    labels = read_derived(
        folder / "ml" / "labels" / f"labels_{report['feature_set']['label_set_id']}.parquet",
        ["period"],
    )
    period = np.array(labels["period"].to_pylist())
    pad = timedelta(days=CONFIG.features["lookback_pad_days"])
    rng = np.random.default_rng(2024)
    longest = timedelta(hours=1300)  # more than any window of a feature reads
    names = [n for n in spec.feature_names(CONFIG) if n not in ("horizon", "direction")]
    checked = {}
    for p, (start, end) in (
        ("train", (CONFIG.train_start, CONFIG.train_end)),
        ("validation", (CONFIG.validation_start, CONFIG.validation_end)),
    ):
        full = store.read(start - pad, end, purpose="features", include_unusable=True)
        ts = full["ts_utc"].to_numpy().astype("datetime64[m]").astype(np.int64)
        for horizon in CONFIG.horizons:
            rows = np.flatnonzero((h_all == horizon) & (period == p) & (d_all == 1))
            pick = rng.choice(rows, size=SAMPLES // 2, replace=False)
            bad = 0
            for i in pick:
                moment = int((t_all[i] - EPOCH).astype(np.int64))
                a = np.searchsorted(ts, moment - int(longest.total_seconds() // 60))
                b = np.searchsorted(ts, moment)  # bars opening BEFORE t only
                cut = full.slice(a, b - a)
                ctx = compute.Context(Series.from_table(cut, CONFIG), CONFIG, calendar_index())
                base = compute.base_features(ctx, np.array([moment]), horizon)
                for d in spec.feature_defs(CONFIG):
                    if d.name in ("horizon", "direction"):
                        continue
                    stored = table[d.name][int(i)].as_py()
                    value = np.float32(base[d.name][0])
                    if d.name == "session":
                        value = spec.SESSION_NAMES[int(base[d.name][0])]
                    ok = (stored == value) or (
                        isinstance(stored, float) and np.isnan(stored) and np.isnan(value)
                    )
                    bad += not ok
            assert bad == 0, (p, horizon, bad)
            checked[(p, horizon)] = len(pick)
    assert all(v == SAMPLES // 2 for v in checked.values()) and len(checked) == 6
    assert names  # the features compared are the whole dictionary
