"""The training bar loader: parsing, UTC conversion, the summary-bar rule, gaps, integrity flags."""

from datetime import date, datetime, timedelta

import numpy as np
import pyarrow.parquet as pq
import pytest

from ml.data import bars as bars_mod
from ml.data import integrity as it
from tests.ml_support import (
    CONFIG,
    break_edges,
    minutes,
    ny_to_utc,
    raw_arrays,
    row,
    server_minute,
    write_export,
)


def load(path):
    return bars_mod.build_bars(bars_mod.read_export(path, CONFIG), CONFIG)


# --- parsing ---------------------------------------------------------------------------------
def test_columns_are_parsed(tmp_path):
    path = write_export(
        tmp_path / "x.csv",
        [
            "2023.01.10\t10:00:00\t1900.10\t1900.50\t1899.90\t1900.30\t42\t10500\t23",
            "2023.01.10\t10:01:00\t1900.30\t1900.60\t1900.20\t1900.40\t7\t1750\t19",
        ],
    )
    raw = bars_mod.read_export(path, CONFIG)
    assert raw["server_min"].tolist() == [
        server_minute(2023, 1, 10, 10, 0),
        server_minute(2023, 1, 10, 10, 1),
    ]
    assert raw["open"].tolist() == [1900.10, 1900.30]
    assert raw["high"][0] == 1900.50 and raw["low"][0] == 1899.90 and raw["close"][1] == 1900.40
    assert raw["tick"].tolist() == [42, 7] and raw["vol"].tolist() == [10500, 1750]
    assert raw["spread"].tolist() == [23, 19]  # points of $0.01, not converted
    assert raw["dropped"].tolist() == [0]


def test_bars_before_the_first_date_are_left_out_and_counted(tmp_path):
    path = write_export(
        tmp_path / "x.csv",
        [
            "2016.01.18\t23:59:00\t1.00\t1.10\t0.90\t1.00\t5\t1250\t20",
            "2016.01.19\t01:00:00\t1089.00\t1089.10\t1089.00\t1089.10\t15\t3750\t20",
        ],
    )
    raw = bars_mod.read_export(path, CONFIG)
    assert len(raw["server_min"]) == 1 and raw["dropped"].tolist() == [1]


@pytest.mark.parametrize(
    "header, rows",
    [
        ("<DATE>\t<TIME>\t<OPEN>", ["2023.01.10\t10:00:00\t1"]),
        (None, ["2023.01.10\t10:00:00\tabc\t1\t1\t1\t1\t1\t1"]),
        (None, ["2023.01.10\t10:00:30\t1\t1\t1\t1\t1\t1\t1"]),
        (None, ["2023.13.10\t10:00:00\t1\t1\t1\t1\t1\t1\t1"]),
        (None, ["2023.01.10\t10:00:00\t1\t1\t1\t1\t1\t1\t"]),
    ],
)
def test_a_bad_file_is_refused(tmp_path, header, rows):
    path = write_export(tmp_path / "x.csv", rows, *([header] if header else []))
    with pytest.raises(ValueError):
        bars_mod.read_export(path, CONFIG)


# --- time ------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "first, last, offsets",
    [
        (date(2023, 3, 6), date(2023, 4, 7), {2, 3}),  # US DST on 03-12, EU DST on 03-26
        (date(2023, 10, 23), date(2023, 11, 10), {2, 3}),  # EU back on 10-29, US back on 11-05
    ],
)
def test_utc_conversion_follows_the_measured_clock_across_dst(tmp_path, first, last, offsets):
    utc = break_edges(first, last)
    path = write_export(tmp_path / "x.csv", [row(t) for t in utc])
    bars = load(path)
    assert bars.ts_utc.tolist() == [minutes(t) for t in utc]  # exactly the true UTC times
    assert {p.offset_hours for p in bars.clock_table.periods} == offsets
    assert not bars.clock_table.unexplained
    assert not bars.clock_table.differing  # the measured clock is the reference zone's
    # both clocks are kept
    assert (bars.ts_server - bars.ts_utc).min() == 120 and (
        bars.ts_server - bars.ts_utc
    ).max() == 180


def test_the_utc_time_of_a_bar_is_its_open(tmp_path):
    utc = break_edges(date(2023, 1, 9), date(2023, 1, 20))
    bars = load(write_export(tmp_path / "x.csv", [row(t) for t in utc]))
    reopen = minutes(ny_to_utc(date(2023, 1, 10), 18))
    assert reopen in bars.ts_utc.tolist()
    assert (bars.ts_server[bars.ts_utc == reopen] % 1440).item() == 60 * 1  # 01:00 Athens (winter)


# --- the summary-bar rule (B30) --------------------------------------------------------------
def test_summary_bar_rule_is_vol_zero_and_many_ticks():
    t = [server_minute(2023, 1, 10, 10, m) for m in range(6)]
    raw = raw_arrays(
        t,
        vol=[0, 0, 0, 100, 0, 100],
        tick=[6000, 5000, 5001, 9000, 20, 9000],
    )
    bars = bars_mod.build_bars(raw, CONFIG)
    summary = (bars.flags & it.F_SUMMARY) != 0
    # VOL == 0 and ticks > 5000: bars 0 and 2 only
    assert summary.tolist() == [True, False, True, False, False, False]
    assert not bars.usable[0] and not bars.usable[2] and bars.usable[1]


def test_removed_summary_bars_become_gaps_without_prices(tmp_path):
    t = [server_minute(2023, 1, 10, 10, m) for m in range(3)]
    bars = bars_mod.build_bars(raw_arrays(t, vol=[2500, 0, 2500], tick=[10, 70000, 10]), CONFIG)
    table = bars_mod.to_table(bars, {"dataset": {"id": "x"}})
    assert table.num_rows == 3  # kept as a row: never silently deleted
    middle = table.slice(1, 1).to_pylist()[0]
    assert middle["flags"] & it.F_SUMMARY and middle["usable"] is False
    assert all(middle[k] is None for k in ("open", "high", "low", "close", "tick_volume", "volume"))
    first = table.slice(0, 1).to_pylist()[0]
    assert first["open"] == 1900.0 and first["usable"] is True


# --- gaps versus closed market ---------------------------------------------------------------
def grid_for(first: datetime, last: datetime) -> it.OpenMinutes:
    return it.OpenMinutes(minutes(first), minutes(last), CONFIG.market)


def run(start: datetime, end: datetime) -> np.ndarray:
    return np.arange(minutes(start), minutes(end), dtype=np.int64)


def test_daily_break_and_weekend_are_closed_market_not_gaps():
    day = date(2023, 1, 10)  # a Tuesday, winter
    present = np.concatenate(
        [
            run(ny_to_utc(day, 16, 0), ny_to_utc(day, 17, 0)),
            run(ny_to_utc(day, 18, 0), ny_to_utc(day, 19, 0)),
        ]
    )
    grid = grid_for(ny_to_utc(day, 15), ny_to_utc(day, 20))
    assert len(it.find_gaps(present, grid)[0]) == 0
    friday, sunday = date(2023, 1, 13), date(2023, 1, 15)
    week = np.concatenate(
        [
            run(ny_to_utc(friday, 16, 0), ny_to_utc(friday, 17, 0)),
            run(ny_to_utc(sunday, 18, 0), ny_to_utc(sunday, 19, 0)),
        ]
    )
    assert len(it.find_gaps(week, grid_for(ny_to_utc(friday, 15), ny_to_utc(sunday, 20)))[0]) == 0


def test_missing_minutes_in_open_hours_are_gaps_and_counted():
    day = date(2023, 1, 10)
    present = np.concatenate(
        [
            run(ny_to_utc(day, 10, 0), ny_to_utc(day, 10, 30)),
            run(ny_to_utc(day, 10, 35), ny_to_utc(day, 11, 0)),  # 5 minutes missing
        ]
    )
    start, stop, missing = it.find_gaps(present, grid_for(ny_to_utc(day, 9), ny_to_utc(day, 12)))
    assert missing.tolist() == [5]
    assert start[0] == minutes(ny_to_utc(day, 10, 30)) and stop[0] == minutes(
        ny_to_utc(day, 10, 35)
    )


def test_a_gap_that_runs_into_the_break_counts_only_its_open_part():
    day = date(2023, 1, 10)
    present = np.concatenate(
        [
            run(ny_to_utc(day, 16, 0), ny_to_utc(day, 16, 50)),
            run(ny_to_utc(day, 18, 0), ny_to_utc(day, 18, 30)),
        ]
    )
    _, _, missing = it.find_gaps(present, grid_for(ny_to_utc(day, 15), ny_to_utc(day, 20)))
    assert missing.tolist() == [10]  # 16:50-16:59 open; 17:00-17:59 closed


def test_gap_buckets():
    assert it.bucket(np.array([1, 2, 5, 6, 59, 60, 900]), [1, 5, 59]).tolist() == [
        0,
        1,
        1,
        2,
        2,
        3,
        3,
    ]
    assert it.bucket_labels([1, 5, 59]) == ["1", "2-5", "6-59", "60+"]


# --- integrity flags -------------------------------------------------------------------------
def test_duplicate_and_out_of_order_rows_are_flagged_and_kept():
    t = [server_minute(2023, 1, 10, 10, m) for m in (0, 1, 1, 3, 2)]
    bars = bars_mod.build_bars(raw_arrays(t), CONFIG)
    assert len(bars) == 5  # nothing deleted
    assert np.all(np.diff(bars.ts_server) >= 0)  # sorted
    dup = (bars.flags & it.F_DUPLICATE) != 0
    assert dup.sum() == 1 and bars.ts_server[dup][0] == server_minute(2023, 1, 10, 10, 1)
    assert not bars.usable[dup][0]
    late = (bars.flags & it.F_OUT_OF_ORDER) != 0  # the row that came after a later time
    assert late.sum() == 1 and bars.ts_server[late][0] == server_minute(2023, 1, 10, 10, 2)


def test_ohlc_sanity_flags():
    o = np.array([10.0, 10.0, 10.0, 10.0, 10.0, -1.0, 10.0])
    h = np.array([11.0, 11.0, 9.0, 11.0, 11.0, 11.0, 11.0])
    lo = np.array([9.0, 10.5, 9.0, 9.0, 9.0, -2.0, 9.0])
    c = np.array([10.5, 10.5, 9.5, 11.5, 10.0, 0.5, np.nan])
    assert it.ohlc_invalid(o, h, lo, c).tolist() == [False, True, True, True, False, True, True]
    t = [server_minute(2023, 1, 10, 10, m) for m in range(2)]
    bars = bars_mod.build_bars(raw_arrays(t, low=[1899.8, 1901.0]), CONFIG)
    assert (bars.flags[1] & it.F_OHLC) and not bars.usable[1] and bars.usable[0]


def _series(n=400, seed=1):
    rng = np.random.default_rng(seed)
    return 1900 + np.cumsum(rng.normal(0, 0.15, n))


def test_an_isolated_extreme_jump_that_reverts_is_flagged():
    close = _series()
    times = np.arange(len(close)) + 100_000
    close[200] += 20  # 1 %, back at the next bar
    flagged = it.extreme_jumps(times, close, np.ones(len(close), bool), CONFIG.data)
    assert np.flatnonzero(flagged).tolist() == [200]


def test_a_level_shift_or_a_jump_across_a_gap_is_not_a_jump_that_reverts():
    close = _series()
    times = np.arange(len(close)) + 100_000
    shifted = close.copy()
    shifted[200:] += 20  # stays
    ok = np.ones(len(close), bool)
    assert not it.extreme_jumps(times, shifted, ok, CONFIG.data).any()
    gap = close.copy()
    gap[200] += 20
    times_gap = times.copy()
    times_gap[200:] += 30  # the bar before the spike is not the previous minute
    assert not it.extreme_jumps(times_gap, gap, ok, CONFIG.data).any()
    small = close.copy()
    small[200] += 1.0  # 0.05 %: ordinary
    assert not it.extreme_jumps(times, small, ok, CONFIG.data).any()


def test_invalid_bars_are_not_used_to_judge_jumps():
    close = _series()
    times = np.arange(len(close)) + 100_000
    close[200] += 20
    valid = np.ones(len(close), bool)
    valid[200] = False  # already flagged as unusable
    assert not it.extreme_jumps(times, close, valid, CONFIG.data).any()


# --- the dataset and its version -------------------------------------------------------------
def test_dataset_version_depends_on_source_code_and_config(tmp_path):
    a = bars_mod.dataset_version("a" * 64, CONFIG)
    assert a == bars_mod.dataset_version("a" * 64, CONFIG)
    assert a["id"] != bars_mod.dataset_version("b" * 64, CONFIG)["id"]
    assert a["id"].startswith("ds-") and a["code_version"].startswith("ml-")
    assert a["source_sha256"] == "a" * 64 and a["config_sha256"] == CONFIG.sha256


def test_the_dataset_records_its_version_in_its_metadata(tmp_path):
    t = [server_minute(2023, 1, 10, 10, m) for m in range(3)]
    bars = bars_mod.build_bars(raw_arrays(t), CONFIG)
    meta = {"dataset": bars_mod.dataset_version("c" * 64, CONFIG)}
    path = tmp_path / "ml" / "bars_m1_x.parquet"
    bars_mod.write_dataset(bars, meta, path, CONFIG)
    stored = pq.read_schema(path).metadata[b"bars_dataset"]
    assert meta["dataset"]["id"] in stored.decode()
    assert pq.read_table(path).num_rows == 3


def test_sha256_of_a_file(tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"abc")
    assert (
        bars_mod.sha256_of(path)
        == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )
    assert timedelta(0) == timedelta(0)


# --- time-check verdict and the tick diagnostic ----------------------------------------------
def test_the_time_check_passes_on_range_alone():
    from ml.data import timecheck

    good = {"evaluated": 20, "range_jump_pct": 100.0, "range_peak_within_1_minute_pct": 40.0,
            "control_range_jump_pct": 0.0, "tick_jump_pct": 0.0}  # fmt: skip
    bad = dict(good, range_jump_pct=60.0)
    noisy = dict(good, control_range_jump_pct=50.0)  # the test cannot tell a release from chance
    p = CONFIG.time_check
    assert timecheck.range_verdict({"per_year": {"2024": good}}, p)["pass"] is True  # ticks ignored
    assert timecheck.range_verdict({"per_year": {"2024": good, "2025": bad}}, p)["pass"] is False
    assert timecheck.range_verdict({"per_year": {"2024": noisy}}, p)["pass"] is False
    assert timecheck.range_verdict({"per_year": {}}, p)["pass"] is False


def test_a_structural_break_in_a_monthly_level_is_found():
    from ml.data import verify

    months = np.arange(600, 640)
    levels = np.where(months < 620, 100.0, 40.0) * (1 + 0.02 * np.sin(months))
    found = verify._level_break(months, levels, CONFIG.data)
    assert (
        found["first_month"] == str(np.datetime64(620, "M"))
        and found["ratio_after_over_before"] < 0.5
    )
    assert verify._level_break(months, 100 * (1 + 0.02 * np.sin(months)), CONFIG.data) is None


def test_tick_volume_is_declared_excluded_from_features():
    assert CONFIG.raw["features_excluded"]["columns"] == ["tick_volume", "volume"]
