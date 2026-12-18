"""Leakage tests of the features: truncation, perturbation, forming bars, the allow-list."""

from datetime import datetime

import numpy as np
import pytest

from ml.features import compute, spec
from ml.features.spec import levels
from tests.ml_support import (
    CONFIG,
    feature_context,
    minutes,
    open_minutes,
    walk_edits,
    walk_table,
)

TIMES = open_minutes(datetime(2023, 1, 15, 23), datetime(2023, 3, 31, 21))
EDITS = walk_edits(TIMES, seed=7)
FULL = feature_context(walk_table(TIMES, EDITS))
LATE = minutes(datetime(2023, 3, 30, 13, 5))  # five minutes into an H4 bar of the server clock
LOOKBACK = 1300 * 60  # minutes: more than the longest window any feature reads (about 1,170 h)


def same(a: dict, b: dict) -> list[str]:
    return [k for k in a if not np.array_equal(a[k], b[k], equal_nan=True)]


def sample(horizon: str, n: int = 12) -> np.ndarray:
    rng = np.random.default_rng(5)
    grid = CONFIG.horizons[horizon].entry_grid_minutes
    t = LATE - 3600 * 6 + grid * rng.integers(0, 2000, 4 * n)
    ok = FULL.s.open_mask[t - FULL.s.base] & FULL.s.open_mask[t - 1 - FULL.s.base]
    return np.unique(t[ok])[:n]


@pytest.mark.parametrize("horizon", list(CONFIG.horizons))
def test_truncation_features_from_bars_before_t_equal_those_from_the_full_series(horizon):
    t = sample(horizon)
    full = compute.base_features(FULL, t, horizon)
    for i, moment in enumerate(t):
        cut = feature_context(
            walk_table(TIMES, EDITS, upto=int(moment), since=int(moment) - LOOKBACK)
        )
        part = compute.base_features(cut, np.array([moment]), horizon)
        bad = [k for k in full if not np.array_equal(full[k][i : i + 1], part[k], equal_nan=True)]
        assert not bad, (horizon, moment, bad)
    assert sum(np.isfinite(v).all() for v in full.values()) > 40  # not an empty comparison


@pytest.mark.parametrize("horizon", list(CONFIG.horizons))
def test_perturbation_changing_any_bar_at_or_after_t_never_changes_a_feature_of_t(horizon):
    rng = np.random.default_rng(9)
    for moment in sample(horizon, 6):
        base = compute.base_features(FULL, np.array([moment]), horizon)
        for _ in range(3):
            edits = dict(EDITS)
            for m in TIMES[TIMES >= moment]:
                edits[int(m)] = {
                    "o": 1900 + rng.normal(0, 60), "c": 1900 + rng.normal(0, 60),
                    "h": 2100 + abs(rng.normal(0, 60)), "l": 1700 - abs(rng.normal(0, 60)),
                    "sp": int(rng.integers(0, 90)),
                }  # fmt: skip
            other = feature_context(walk_table(TIMES, edits))
            assert not same(base, compute.base_features(other, np.array([moment]), horizon))


def altered(lo: int, hi: int):
    """The walk with every bar that opens in [lo, hi) replaced by a wild one."""
    edits = dict(EDITS)
    for m in TIMES[(TIMES >= lo) & (TIMES < hi)]:
        edits[int(m)] = {"o": 1950.0, "c": 1990.0, "h": 2050.0, "l": 1850.0, "sp": 10}
    return feature_context(walk_table(TIMES, edits))


def level_names(k: int) -> list[str]:
    return [d.name for d in spec.feature_defs(CONFIG) if d.level == k]


def moved_levels(horizon: str, lo: int, hi: int, t: int = LATE) -> set[int]:
    """The levels whose features change when the M1 bars opening in [lo, hi) are replaced."""
    base = compute.base_features(FULL, np.array([t]), horizon)
    wild = compute.base_features(altered(lo, hi), np.array([t]), horizon)
    changed = same(base, wild)
    return {k for k in (0, 1, 2) if any(n in changed for n in level_names(k))}


def test_forming_bar_a_higher_timeframe_bar_still_open_at_t_is_never_used():
    start = minutes(datetime(2023, 3, 30, 13, 0))  # H4 (server clock), H1 and M15 bars open here
    assert LATE == start + 5
    # H-intraday = M15 / H1 / H4: the bars forming at t are all open, so the M1 bars inside them
    # (13:00-13:05) are used by no level
    assert moved_levels("H-intraday", start, LATE) == set()
    # H-short = M5 / M15 / H1: the M5 bar 13:00-13:05 is CLOSED at t, the M15 and H1 are forming
    assert moved_levels("H-short", start, LATE) == {0}
    # at 13:35 the M15 bar 13:15-13:30 is closed, the M5 before 13:30 too, the H1 bar still forming
    t = minutes(datetime(2023, 3, 30, 13, 35))
    assert moved_levels("H-short", start + 15, start + 30, t) == {0, 1}
    assert moved_levels("H-short", start + 30, t, t) == {0}  # M5 closed, M15 and H1 forming
    assert moved_levels("H-short", start, start + 15, t) == {0, 1}  # nor does a closed M15 reach H1
    # the closed H1 bar 12:00-13:00 does reach tf2 at 13:05 (the check is not blind)
    assert 2 in moved_levels("H-short", minutes(datetime(2023, 3, 30, 12, 0)), start)
    # H-intraday at 13:05: the H4 bar before 13:00 (server clock) is closed and reaches tf2
    assert 2 in moved_levels("H-intraday", minutes(datetime(2023, 3, 30, 9, 0)), start)


def test_a_bar_closing_exactly_at_t_is_used_and_one_opening_at_t_is_not():
    t = minutes(datetime(2023, 3, 30, 13, 15))  # M15 and M5 bars close here; the H1 and H4 do not
    base = compute.base_features(FULL, np.array([t]), "H-short")
    last_m5 = altered(t - 5, t)  # the M5 bar that closes at t
    assert any(
        n.startswith("tf0_")
        for n in same(base, compute.base_features(last_m5, np.array([t]), "H-short"))
    )
    opening = altered(t, t + 5)  # the bar that opens at t
    assert same(base, compute.base_features(opening, np.array([t]), "H-short")) == []


# --- the allow-list ---------------------------------------------------------------------
ALLOWED = [
    *[
        f"tf{k}_{name}"
        for k in (0, 1, 2)
        for name in (
            "ema_dist", "ema_slope", "trend_state", "ret_1", "ret_3", "ret_6", "ret_12",
            "range_pos_20", "range_pos_60", "swing_high_dist", "swing_low_dist", "atr_pctile",
        )
    ],
    "tf0_atr_ratio", "session_range_ratio", "tf0_ext_sma", "tf0_consec_candles",
    "session", "min_since_session_open", "dow_ny", "min_since_week_open",
    "min_to_high_event", "min_since_high_event", "min_to_medium_event", "min_since_medium_event",
    "direction", "horizon",
]  # fmt: skip
FORBIDDEN_PARTS = {
    "spread", "tick", "tickvol", "vol", "volume", "price", "year", "date", "time", "timestamp",
    "ts", "stamp", "trader", "account", "label", "outcome", "weight", "entry", "barrier",
    "profit", "loss", "dollar", "usd", "t", "r",
}  # fmt: skip
FORBIDDEN_NAMES = {"open", "high", "low", "close"}


def test_the_feature_names_are_exactly_the_allow_list_and_none_is_forbidden():
    names = spec.feature_names(CONFIG)
    assert sorted(names) == sorted(ALLOWED) and len(names) == 50 == len(set(names))
    bad = [n for n in names if n in FORBIDDEN_NAMES or set(n.split("_")) & FORBIDDEN_PARTS]
    assert not bad, bad
    # the keys of the table are not features
    assert set(spec.KEYS) & set(names) == {"horizon", "direction"}


def test_the_timeframes_of_every_horizon_are_its_own_and_the_two_above():
    assert levels(CONFIG, "H-scalp") == ["M1", "M5", "M15"]
    assert levels(CONFIG, "H-short") == ["M5", "M15", "H1"]
    assert levels(CONFIG, "H-intraday") == ["M15", "H1", "H4"]
    for name, h in CONFIG.horizons.items():
        assert levels(CONFIG, name)[0] == h.timeframe


def test_features_are_scale_free_gold_at_twice_the_price_gives_the_same_ones():
    t = LATE + np.arange(0, 600, 5)
    scaled = {k: dict(v) for k, v in EDITS.items()}
    for v in scaled.values():
        for key in ("o", "c", "h", "l"):
            v[key] *= 2.0  # the price doubles, the percentage moves stay
    base = compute.base_features(FULL, t, "H-short")
    other = compute.base_features(feature_context(walk_table(TIMES, scaled)), t, "H-short")
    for name in ("tf0_ema_dist", "tf1_ret_3", "tf1_range_pos_20", "tf0_ema_dist"):
        assert np.isfinite(base[name]).any()
    # ATR-unit and percent features are not the same here (the walk's steps do not double), but
    # unit-free ones of a pure scaling are: positions in a range and trend state
    for name in ("tf0_range_pos_20", "tf1_range_pos_60", "tf2_range_pos_20"):
        assert np.allclose(base[name], other[name], equal_nan=True, atol=1e-9)
    for name in (
        "tf0_ema_dist",
        "tf0_ema_slope",
        "tf0_trend_state",
        "tf1_ret_6",
        "tf2_swing_low_dist",
    ):
        assert np.allclose(base[name], other[name], equal_nan=True, rtol=1e-9, atol=1e-9)


# --- the regime-relative ATR percentile -----------------------------------------------------
def stub_regime(values: np.ndarray, config=CONFIG):
    """A stand-in with ``regime`` = hourly samples (all open, rank = minutes) of ``values``."""
    from types import SimpleNamespace

    end = 10_000_000 + 60 * np.arange(len(values), dtype=np.int64)
    rank = 60 * np.arange(len(values), dtype=np.int64)
    return SimpleNamespace(config=config, regime=lambda tf: (end, rank, values)), end


def percentile(stub, t, current):
    return compute.Context.atr_percentile(stub, "M5", np.asarray(t), np.asarray(current, float))


def test_the_atr_percentile_is_the_rank_in_the_previous_250_trading_days():
    rng = np.random.default_rng(3)
    values = rng.gamma(4.0, 0.02, 9000)
    values[::17] = np.nan
    stub, end = stub_regime(values)
    width = 250 * 115 * 60 // 5
    for i in (6500, 7000, 8000, 8999):
        t = end[i] + 25  # between two samples
        cur = float(rng.gamma(4.0, 0.02))
        top = np.searchsorted(end, t, side="left")
        window = values[
            (np.arange(len(values)) < top) & (60 * np.arange(len(values)) > 60 * (top - 1) - width)
        ]
        window = window[~np.isnan(window)]
        want = ((window < cur).sum() + 0.5 * (window == cur).sum()) / len(window)
        assert percentile(stub, [t], [cur])[0] == pytest.approx(want, abs=1e-12)
    assert np.isnan(percentile(stub, [end[8000] + 3], [np.nan])[0])


def test_the_atr_percentile_uses_only_samples_strictly_before_t():
    rng = np.random.default_rng(4)
    values = rng.gamma(4.0, 0.02, 7000)
    stub, end = stub_regime(values)
    t, cur = int(end[6500]), 0.08  # t is exactly an H1 close: that sample is not used
    base = percentile(stub, [t], [cur])[0]
    for later in (6500, 6501, 6800, 6999):  # the sample at t and everything after it
        other = values.copy()
        other[later:] = 5.0 if later == 6500 else other[later:]
        other[later] = 99.0
        stub2, _ = stub_regime(other)
        assert percentile(stub2, [t], [cur])[0] == base, later
    low, high = values.copy(), values.copy()
    low[6499], high[6499] = -1.0, 99.0  # the last sample BEFORE t does count
    assert (
        percentile(stub_regime(low)[0], [t], [cur])[0]
        != percentile(stub_regime(high)[0], [t], [cur])[0]
    )


def test_the_atr_percentile_is_nan_without_enough_history():
    values = np.random.default_rng(5).gamma(4.0, 0.02, 1500)  # far under half of 250 days
    stub, end = stub_regime(values)
    assert np.isnan(percentile(stub, [end[1400] + 5], [0.08])).all()
    assert np.isnan(percentile(stub, [end[0] - 5], [0.08])).all()  # nothing before
