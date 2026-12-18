"""The real feature set (needs the private folder): structure, truncation on real bars."""

import json
import os
from datetime import timedelta
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from ml import lockbox, splits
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
    cut = splits.cutoffs(CONFIG)
    assert t.max() < np.datetime64(cut.validation_embargo_from)
    assert report["embargo"]["trading_hours"] == CONFIG.embargo.total_seconds() / 3600 == 124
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


def _check_moments(folder: str, period: str, picks: list) -> int:
    """Worker: for each (moment, {horizon: stored values}) rebuild the features from the bars
    OPENING BEFORE the moment only (and not older than ``longest``) and count the differences."""
    import time

    from app.news.calendar import CalendarError

    for attempt in range(8):  # six workers open the calendar files at once: a lock is transient
        try:
            calendar_index()
            break
        except CalendarError:
            if attempt == 7:
                raise
            time.sleep(0.5 * (attempt + 1))
    lockbox.close_final_test()
    store = BarStore.find(Path(folder), config=CONFIG)
    start, end = (
        (CONFIG.train_start, CONFIG.train_end)
        if period == "train"
        else (CONFIG.validation_start, CONFIG.validation_end)
    )
    pad = timedelta(days=CONFIG.features["lookback_pad_days"])
    full = store.read(start - pad, end, purpose="features", include_unusable=True)
    ts = full["ts_utc"].to_numpy().astype("datetime64[m]").astype(np.int64)
    longest = timedelta(days=420)  # more than any window a feature reads: 250 trading days + C01
    bad = 0
    for moment, stored_by_horizon in picks:
        a = np.searchsorted(ts, moment - int(longest.total_seconds() // 60))
        b = np.searchsorted(ts, moment)  # bars opening BEFORE t only
        ctx = compute.Context(
            Series.from_table(full.slice(a, b - a), CONFIG), CONFIG, calendar_index()
        )
        for horizon, stored_values in stored_by_horizon.items():
            base = compute.base_features(ctx, np.array([moment]), horizon)
            for name, stored in stored_values.items():
                value = np.float32(base[name][0])
                if name == "session":
                    value = spec.SESSION_NAMES[int(base[name][0])]
                same = (stored == value) or (
                    isinstance(stored, float) and np.isnan(stored) and np.isnan(value)
                )
                bad += not same
    return bad


def test_truncation_on_real_bars_at_least_2000_candidates_per_horizon(built):
    from concurrent.futures import ProcessPoolExecutor

    folder, report, path = built
    table = read_derived(path)
    t_all = table["t"].to_numpy().astype("datetime64[m]")
    h_all = np.array(table["horizon"].to_pylist())
    d_all = table["direction"].to_numpy()
    labels = read_derived(
        folder / "ml" / "labels" / f"labels_{report['feature_set']['label_set_id']}.parquet",
        ["period"],
    )
    period = np.array(labels["period"].to_pylist())
    names = [n for n in spec.feature_names(CONFIG) if n not in ("horizon", "direction")]
    columns = {n: table[n].to_pylist() for n in names}
    rng = np.random.default_rng(2024)
    jobs, checked = [], {h: 0 for h in CONFIG.horizons}
    for p in ("train", "validation"):
        # entry minutes that are candidates (long rows) of EVERY horizon: one context serves the
        # three, so that 1,000 per period and horizon are checked in reasonable time
        rows = {}
        for h in CONFIG.horizons:
            index = np.flatnonzero((h_all == h) & (period == p) & (d_all == 1))
            minutes_of = (t_all[index] - EPOCH).astype(np.int64)
            rows[h] = {int(m): int(i) for m, i in zip(minutes_of, index, strict=True)}
        common = sorted(set.intersection(*(set(r) for r in rows.values())))
        assert len(common) >= SAMPLES // 2
        moments = rng.choice(np.array(common), size=SAMPLES // 2, replace=False)
        picks = [
            (
                int(m),
                {h: {n: columns[n][rows[h][int(m)]] for n in names} for h in CONFIG.horizons},
            )
            for m in moments
        ]
        for h in CONFIG.horizons:
            checked[h] += len(picks)
        step = 40
        jobs += [(p, picks[i : i + step]) for i in range(0, len(picks), step)]
    with ProcessPoolExecutor(max_workers=6) as pool:  # at most 8 cores
        bad = list(pool.map(_check_moments, [str(folder)] * len(jobs), *zip(*jobs, strict=True)))
    assert sum(bad) == 0, sum(bad)
    assert all(v >= SAMPLES for v in checked.values()) and names
