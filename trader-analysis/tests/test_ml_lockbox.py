"""The lockbox: sealed by default, opened only by a frozen model, every opening logged."""

import json
from datetime import datetime, timedelta

import numpy as np
import pytest

from ml import ROOT, lockbox
from ml.data import bars as bars_mod
from ml.data.access import BarStore
from tests.ml_support import CONFIG, raw_arrays, server_minute

SEALED = datetime(2025, 7, 1)
MINUTE = timedelta(minutes=1)


@pytest.fixture(autouse=True)
def sealed():
    lockbox.close_final_test()
    yield
    lockbox.close_final_test()


@pytest.fixture
def frozen(tmp_path):
    folder = tmp_path / "frozen"
    folder.mkdir()
    (folder / "model_x.json").write_text(json.dumps({"model_version": "model_x"}))
    return folder


def test_sealed_by_default_and_the_boundary_is_exclusive():
    assert not lockbox.is_open()
    lockbox.guard(datetime(2016, 1, 1), SEALED)  # ends exactly at the seal: allowed
    lockbox.guard(SEALED - MINUTE, SEALED)  # the last bar before it
    for start, end in [
        (SEALED, SEALED + MINUTE),
        (SEALED - MINUTE, SEALED + MINUTE),
        (datetime(2016, 1, 1), datetime(2026, 12, 1)),
        (datetime(2026, 1, 1), datetime(2026, 1, 2)),
    ]:
        with pytest.raises(lockbox.LockboxSealedError):
            lockbox.guard(start, end)


def test_numpy_times_are_guarded_too():
    lockbox.guard_timestamps(np.array(["2025-06-30T23:59"], dtype="datetime64[m]"))
    with pytest.raises(lockbox.LockboxSealedError):
        lockbox.guard_timestamps(
            np.array(["2025-06-30T23:59", "2025-07-01T00:00"], dtype="datetime64[m]")
        )


def small_dataset(tmp_path):
    first = server_minute(2025, 6, 30, 20, 0)
    t = [first + i for i in range(300)]  # crosses the seal (server time is UTC + 3)
    bars = bars_mod.build_bars(
        raw_arrays(t, vol=[2500] * 299 + [0], tick=[10] * 299 + [70000]), CONFIG
    )
    path = tmp_path / "ml" / "bars_m1_ds-test.parquet"
    bars_mod.write_dataset(bars, {"dataset": {"id": "ds-test"}}, path, CONFIG)
    return BarStore(path, CONFIG)


def test_the_access_layer_refuses_the_sealed_period(tmp_path):
    store = small_dataset(tmp_path)
    for purpose in sorted(lockbox.PURPOSES):
        with pytest.raises(lockbox.LockboxSealedError):
            store.read(datetime(2025, 6, 30), datetime(2025, 7, 2), purpose=purpose)
    with pytest.raises(lockbox.LockboxSealedError):
        store.read(SEALED, SEALED + timedelta(hours=1), purpose="features")
    with pytest.raises(lockbox.LockboxSealedError):
        store.read_window(
            SEALED + timedelta(hours=1), timedelta(hours=2)
        )  # the window ends after the seal
    with pytest.raises(ValueError):
        store.read(datetime(2025, 6, 1), datetime(2025, 6, 2), purpose="peeking")


def test_the_access_layer_reads_before_the_seal_and_leaves_out_unusable_bars(tmp_path):
    store = small_dataset(tmp_path)
    table = store.read(datetime(2025, 6, 30), SEALED, purpose="training")
    assert table.num_rows > 0 and table["ts_utc"].to_pylist()[-1] < SEALED
    assert all(table["usable"].to_pylist())
    everything = store.read(
        datetime(2025, 6, 30), SEALED, purpose="training", include_unusable=True
    )
    assert everything.num_rows >= table.num_rows
    assert store.version == "ds-test"


def test_opening_works_only_with_the_frozen_marker_and_is_logged(tmp_path, frozen):
    log = tmp_path / "log" / "lockbox_log.jsonl"
    with pytest.raises(lockbox.LockboxError):  # no marker for this version
        lockbox.open_final_test("final test", "model_y", frozen_dir=frozen, log_path=log)
    assert not lockbox.is_open() and not log.exists()
    with pytest.raises(lockbox.LockboxError):
        lockbox.open_final_test("  ", "model_x", frozen_dir=frozen, log_path=log)
    with pytest.raises(lockbox.LockboxError):  # not a path out of the folder
        lockbox.open_final_test("r", "../frozen/model_x", frozen_dir=frozen, log_path=log)
    (frozen / "model_z.json").write_text(json.dumps({"model_version": "other"}))
    with pytest.raises(lockbox.LockboxError):  # the marker names another model
        lockbox.open_final_test("r", "model_z", frozen_dir=frozen, log_path=log)
    assert not lockbox.is_open() and not log.exists()

    lockbox.open_final_test(
        "final evaluation of the frozen model", "model_x", frozen_dir=frozen, log_path=log
    )
    assert lockbox.is_open()
    lockbox.guard(datetime(2026, 1, 1), datetime(2026, 1, 2))  # now allowed
    lines = log.read_text().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert set(entry) == {"date", "reason", "model_version", "code_version"}
    assert entry["model_version"] == "model_x" and entry["code_version"].startswith("ml-")
    assert entry["reason"] == "final evaluation of the frozen model"
    lockbox.open_final_test("again", "model_x", frozen_dir=frozen, log_path=log)
    assert len(log.read_text().splitlines()) == 2  # each opening is appended


def test_an_opening_that_cannot_be_logged_does_not_open(tmp_path, frozen):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder")
    with pytest.raises(lockbox.LockboxError):
        lockbox.open_final_test("r", "model_x", frozen_dir=frozen, log_path=blocker / "log.jsonl")
    assert not lockbox.is_open()


def test_opening_in_this_repo_needs_a_marker_that_is_not_there_yet():
    log = ROOT / "ml" / "lockbox_log.jsonl"
    before = log.read_bytes()
    with pytest.raises(lockbox.LockboxError):
        lockbox.open_final_test("a development run", "model_v1")
    assert not lockbox.is_open() and log.read_bytes() == before
    assert not list((ROOT / "ml" / "frozen").glob("*.json"))


def test_the_committed_log_holds_only_log_entries():
    for line in (ROOT / "ml" / "lockbox_log.jsonl").read_text().splitlines():
        assert set(json.loads(line)) == {"date", "reason", "model_version", "code_version"}
