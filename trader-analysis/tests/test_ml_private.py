"""The real export (outside the repo): counts only. Skipped without TRADER_ANALYSIS_PRIVATE_DIR."""

import os
from datetime import datetime
from pathlib import Path

import pytest

from app.news import load_calendar
from ml import lockbox
from ml.data import bars as bars_mod
from ml.data import verify
from ml.data.access import BarStore
from tests.ml_support import CONFIG

pytestmark = pytest.mark.candles


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    files = sorted(Path(folder).glob(CONFIG.market["file_pattern"])) if folder else []
    if not files:
        pytest.skip("no candle export")
    bars = bars_mod.build_bars(bars_mod.read_export(files[-1], CONFIG), CONFIG)
    return bars, tmp_path_factory.mktemp("ml")


def test_the_export_is_clean_and_its_clock_is_athens(built):
    bars, _ = built
    assert len(bars) > 3_000_000
    assert bars.clock_table.periods and not bars.clock_table.unexplained
    assert not bars.clock_table.differing
    report = verify.verify_summary_rule(bars, load_calendar(), CONFIG)
    assert report["removed"] > 0 and report["removed_near_high_events"]["count"] == 0
    assert report["appears_to_remove_only_fake_bars"]


def test_the_dataset_round_trips_and_the_sealed_years_stay_sealed(built):
    bars, folder = built
    path = folder / "bars_m1_ds-real.parquet"
    bars_mod.write_dataset(bars, {"dataset": {"id": "ds-real"}}, path, CONFIG)
    store = BarStore(path, CONFIG)
    lockbox.close_final_test()
    table = store.read(datetime(2024, 1, 2), datetime(2024, 1, 3), purpose="training")
    assert 0 < table.num_rows <= 1440
    with pytest.raises(lockbox.LockboxSealedError):
        store.read(datetime(2025, 6, 30), datetime(2025, 7, 2), purpose="evaluation")
