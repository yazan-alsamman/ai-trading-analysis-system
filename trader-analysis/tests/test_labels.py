"""Candidates and triple-barrier labels: synthetic bars with known answers."""

from datetime import datetime

import numpy as np
import pytest

from ml import lockbox, splits
from ml.data import integrity as it
from ml.labels import barriers, pipeline
from ml.labels import series as series_mod
from ml.labels.series import CODE, Series
from ml.labels.weights import uniqueness
from tests.ml_support import CONFIG, flat_table, minutes, open_minutes

H_SCALP, H_SHORT, H_INTRADAY = (CONFIG.horizons[n] for n in ("H-scalp", "H-short", "H-intraday"))


# --- barriers: first touch --------------------------------------------------------------------
def touch(high, low, spread=None, entry_spread=0.0, direction=1, x=1.0, scale=1.0, costed=False):
    """One entry at 100.00 with R = 1; the cost-free main label unless ``costed``."""
    high, low = np.array([high], float), np.array([low], float)
    spread = np.zeros_like(high) if spread is None else np.array([spread], float)
    out = barriers.first_touch(
        high, low, spread, np.array([100.0]), np.array([entry_spread]), np.array([1.0]),
        direction, x, scale, costed=costed,
    )  # fmt: skip
    return int(out[0][0]), int(out[1][0]), float(out[2][0])


FLAT_H, FLAT_L = [100.3] * 5, [99.7] * 5


def with_bar(i, h=None, lo=None):
    high, low = list(FLAT_H), list(FLAT_L)
    if h is not None:
        high[i] = h
    if lo is not None:
        low[i] = lo
    return high, low


def test_long_profit_first_loss_first_timeout_and_ambiguous():
    assert touch(*with_bar(1, h=101.0)) == (barriers.PROFIT, 2, 100.0)
    assert touch(*with_bar(2, lo=99.0)) == (barriers.LOSS, 3, 100.0)
    assert touch(FLAT_H, FLAT_L) == (barriers.TIMEOUT, 5, 100.0)
    assert touch(*with_bar(3, h=101.5, lo=98.5))[:2] == (barriers.AMBIGUOUS, 4)
    high, low = with_bar(1, lo=98.9)
    high[3] = 101.2  # loss first, profit later: a loss
    assert touch(high, low)[:2] == (barriers.LOSS, 2)


def test_the_cost_free_short_is_the_mirror_of_the_long_on_the_same_bid_path():
    # profit for the short is a bid LOW at 99.0; its loss is a bid HIGH at 101.0
    assert touch(*with_bar(1, lo=99.0), direction=-1)[:2] == (barriers.PROFIT, 2)
    assert touch(*with_bar(2, h=101.0), direction=-1)[:2] == (barriers.LOSS, 3)
    assert touch(FLAT_H, FLAT_L, direction=-1)[:2] == (barriers.TIMEOUT, 5)
    assert touch(*with_bar(0, h=101.5, lo=98.5), direction=-1)[:2] == (barriers.AMBIGUOUS, 1)
    # a spread changes nothing in the main label, entry is the bid close for both
    assert touch(*with_bar(1, h=101.0), spread=[0.5] * 5, entry_spread=0.5)[2] == 100.0
    assert (
        touch(*with_bar(1, lo=99.0), spread=[0.5] * 5, entry_spread=0.5, direction=-1)[2] == 100.0
    )
    assert touch(*with_bar(1, h=101.0), spread=[0.5] * 5, entry_spread=0.5)[0] == barriers.PROFIT


def test_the_cost_inclusive_spread_moves_a_long_entry_and_both_of_its_barriers():
    # entry at the ask 100.30: profit needs a bid high of 101.30, loss a bid low of 99.30
    assert touch(*with_bar(1, h=101.2), costed=True)[0] == barriers.PROFIT  # no spread yet
    assert touch(*with_bar(1, h=101.2), entry_spread=0.3, costed=True)[0] == barriers.TIMEOUT
    assert touch(*with_bar(1, lo=99.2), costed=True)[0] == barriers.TIMEOUT
    assert touch(*with_bar(1, lo=99.2), entry_spread=0.3, costed=True)[0] == barriers.LOSS
    assert touch(FLAT_H, FLAT_L, entry_spread=0.3, costed=True)[2] == pytest.approx(100.3)


def test_the_cost_inclusive_ask_path_moves_the_barriers_of_a_short():
    ask = [0.3] * 5
    kw = {"spread": ask, "direction": -1, "costed": True}
    # profit at ask low <= 99: bid low 98.8 + 0.3 = 99.1 does not reach it; half the spread does
    assert touch(*with_bar(1, lo=98.8), **kw)[0] == barriers.TIMEOUT
    assert touch(*with_bar(1, lo=98.8), scale=0.5, **kw)[0] == barriers.PROFIT
    # loss at ask high >= 101: bid high 100.8 + 0.3 = 101.1 reaches it; without the spread no
    assert touch(*with_bar(1, h=100.8), **kw)[0] == barriers.LOSS
    assert touch(*with_bar(1, h=100.8), direction=-1, costed=True)[0] == barriers.TIMEOUT
    assert touch(FLAT_H, FLAT_L, entry_spread=0.3, **kw)[2] == 100.0  # the bid close


def test_the_x2_variant_needs_twice_the_move():
    assert touch(*with_bar(1, h=101.5), x=1.0)[0] == barriers.PROFIT
    assert touch(*with_bar(1, h=101.5), x=2.0)[0] == barriers.TIMEOUT
    assert touch(*with_bar(1, h=102.0), x=2.0)[0] == barriers.PROFIT
    assert touch(*with_bar(1, lo=98.0), direction=-1, x=2.0)[0] == barriers.PROFIT


def random_paths(seed=11, n=20000, window=12):
    rng = np.random.default_rng(seed)
    mid = 100 + np.cumsum(rng.normal(0, 0.4, (n, window)), axis=1)
    high = mid + rng.uniform(0, 0.6, (n, window))
    low = mid - rng.uniform(0, 0.6, (n, window))
    spread = rng.uniform(0, 0.5, (n, window))
    return high, low, spread, np.full(n, 100.0), spread[:, 0], rng.uniform(0.3, 1.5, n)


def test_cost_free_long_and_short_are_never_both_one_and_exactly_one_when_decided():
    high, low, spread, close, entry_spread, r = random_paths()
    args = (high, low, spread, close, entry_spread, r)
    long_out, *_ = barriers.first_touch(*args, 1, 1.0, 1.0, costed=False)
    short_out, *_ = barriers.first_touch(*args, -1, 1.0, 1.0, costed=False)
    long_one, short_one = long_out == barriers.PROFIT, short_out == barriers.PROFIT
    assert not (long_one & short_one).any()
    decided = ~np.isin(long_out, [barriers.TIMEOUT, barriers.AMBIGUOUS]) & ~np.isin(
        short_out, [barriers.TIMEOUT, barriers.AMBIGUOUS]
    )
    assert decided.sum() > 1000 and ((long_one ^ short_one)[decided]).all()
    # they are exact mirrors: the same ambiguity and timeout, profit and loss swapped
    assert ((long_out == barriers.TIMEOUT) == (short_out == barriers.TIMEOUT)).all()
    assert ((long_out == barriers.AMBIGUOUS) == (short_out == barriers.AMBIGUOUS)).all()
    assert ((long_out == barriers.PROFIT) == (short_out == barriers.LOSS)).all()


def test_cost_inclusive_long_and_short_are_never_both_one_either():
    high, low, spread, close, entry_spread, r = random_paths(seed=12)
    for scale in (0.5, 1.0, 2.0):
        args = (high, low, spread, close, entry_spread, r)
        a, *_ = barriers.first_touch(*args, 1, 1.0, scale, costed=True)
        b, *_ = barriers.first_touch(*args, -1, 1.0, scale, costed=True)
        assert not ((a == barriers.PROFIT) & (b == barriers.PROFIT)).any()


def test_labels():
    out = np.array([barriers.PROFIT, barriers.LOSS, barriers.TIMEOUT, barriers.AMBIGUOUS])
    assert barriers.label_of(out).tolist() == [1, 0, 0, -1]


def test_variants_are_the_cost_free_main_x2_and_the_three_cost_inclusive_ones():
    spec = pipeline.variants(CONFIG)
    assert list(spec) == ["main", "x2", "cost_x05", "cost_x1", "cost_x2"]
    assert spec["main"] == (1.0, 1.0, False) and spec["x2"] == (2.0, 1.0, False)
    assert [spec[v] for v in ("cost_x05", "cost_x1", "cost_x2")] == [
        (1.0, 0.5, True), (1.0, 1.0, True), (1.0, 2.0, True),
    ]  # fmt: skip


# --- weights ------------------------------------------------------------------------------------
def test_uniqueness_weights():
    t, end = np.array([0, 2, 100, 100]), np.array([4, 6, 104, 104])
    counted = np.array([True, True, True, True])
    w = uniqueness(t, end, counted)
    assert w[:2].tolist() == [0.75, 0.75]  # share two of four minutes with one other sample
    assert w[2:].tolist() == [0.5, 0.5]  # a long and a short of the same window
    assert uniqueness(np.array([0]), np.array([5]), np.array([True])).tolist() == [1.0]
    w = uniqueness(t, end, np.array([True, False, True, True]))  # ambiguous: not counted
    assert w.tolist() == [1.0, 0.0, 0.5, 0.5]


# --- the pipeline on synthetic bars -------------------------------------------------------------
BARS = open_minutes(datetime(2023, 1, 9, 23), datetime(2023, 1, 11, 22))  # Mon 18:00 - Wed 17:00 NY
T0 = minutes(datetime(2023, 1, 10, 15, 0))  # Tue 10:00 New York
T_SHORT = minutes(datetime(2023, 1, 10, 20, 30))  # 15:30 NY: 90 trading minutes to the break
BREAK = minutes(datetime(2023, 1, 10, 22, 0))  # 17:00 NY
REOPEN = minutes(datetime(2023, 1, 10, 23, 0))  # 18:00 NY


def run(table, entries, horizon=H_SCALP, period=splits.TRAIN):
    s = Series.from_table(table, CONFIG)
    t = np.asarray(entries, dtype=np.int64)
    ev = series_mod.evaluate(s, t, np.full(len(t), period, np.int8), horizon, CONFIG)
    return ev, pipeline.label_kept(s, ev, horizon, CONFIG) if ev.kept.any() else None


def outcomes(lab, variant="main"):
    n = len(lab.t) // 2
    return barriers.NAMES[int(lab.outcome[variant][0])], barriers.NAMES[
        int(lab.outcome[variant][n])
    ]


def test_a_quiet_path_is_a_timeout_in_both_directions_with_r_from_the_atr():
    ev, lab = run(flat_table(BARS), [T0])
    assert ev.kept.all() and ev.r[0] == pytest.approx(1.0) and ev.close[0] == 1900.0
    assert outcomes(lab) == ("timeout", "timeout")
    assert lab.t_end["main"].tolist() == [T0 + 15, T0 + 15]


def test_profit_first_for_the_long_is_a_loss_for_the_short():
    ev, lab = run(flat_table(BARS, edits={T0 + 3: {"h": 1901.2}}), [T0])
    assert outcomes(lab) == ("profit", "loss")
    assert lab.t_end["main"].tolist() == [T0 + 4, T0 + 4]  # the end of the touching bar
    assert lab.entry.tolist() == [1900.0, 1900.0]  # the bid close, for both directions


def test_loss_first_for_the_long_is_a_profit_for_the_short():
    _, lab = run(flat_table(BARS, edits={T0 + 2: {"l": 1898.8}}), [T0])
    assert outcomes(lab) == ("loss", "profit")


def test_both_barriers_in_one_bar_is_ambiguous_and_has_no_label():
    _, lab = run(flat_table(BARS, edits={T0 + 4: {"h": 1901.5, "l": 1898.5}}), [T0])
    assert outcomes(lab) == ("ambiguous", "ambiguous")
    assert barriers.label_of(lab.outcome["main"]).tolist() == [-1, -1]


def test_the_main_label_ignores_the_spread_and_the_cost_variants_do_not():
    quiet = flat_table(BARS, spread_points=30, edits={T0 + 3: {"h": 1901.2}})
    _, lab = run(quiet, [T0])
    assert outcomes(lab)[0] == "profit"  # cost-free: 1901.0 barrier
    assert outcomes(lab, "cost_x1")[0] == "timeout"  # ask 1900.30: barrier 1901.30
    assert outcomes(lab, "cost_x05")[0] == "profit"  # half the spread: barrier 1901.15
    assert (
        outcomes(lab, "cost_x2")[0] == "loss"
    )  # entry 1900.60: the loss barrier 1899.60 is inside
    assert lab.spread_points.tolist() == [30, 30]
    _, lab = run(flat_table(BARS, spread_points=30, edits={T0 + 3: {"l": 1898.8}}), [T0])
    # the cost-inclusive short's profit barrier is an ASK low <= 1899: 1898.8 + 0.30 does not reach
    assert outcomes(lab)[1] == "profit" and outcomes(lab, "cost_x1")[1] == "timeout"
    assert outcomes(lab, "cost_x05")[1] == "profit"
    _, same = run(flat_table(BARS, spread_points=0, edits={T0 + 3: {"l": 1898.8}}), [T0])
    assert outcomes(same) == outcomes(lab)  # the main label does not depend on the spread at all


def test_x2_variant_is_stored_in_the_same_pass():
    _, lab = run(flat_table(BARS, edits={T0 + 3: {"h": 1901.5}}), [T0])
    assert outcomes(lab) == ("profit", "loss") and outcomes(lab, "x2")[0] == "timeout"
    assert lab.t_end["x2"][0] == T0 + 15


# --- windows in trading time ------------------------------------------------------------------
def open_minutes_between(a: int, b: int) -> int:
    s = Series.from_table(flat_table(BARS), CONFIG)
    return int(s.open_mask[a - s.base : b - s.base].sum())


def test_a_window_crossing_the_daily_break_completes_t_in_trading_minutes():
    ev, lab = run(flat_table(BARS), [T_SHORT], H_SHORT)
    assert ev.kept.all() and ev.crosses_break.all()
    end = int(lab.t_end["main"][0])
    assert outcomes(lab) == ("timeout", "timeout")
    # 90 minutes before the break + 30 after the reopen = T of 120 trading minutes
    assert end == REOPEN + 30 and end - T_SHORT == 120 + 60
    assert open_minutes_between(T_SHORT, end) == 120


def test_a_reopening_gap_that_touches_a_barrier_counts():
    gap_down = {REOPEN: {"o": 1890.0, "h": 1890.5, "l": 1889.5, "c": 1890.0}}
    _, lab = run(flat_table(BARS, edits=gap_down), [T_SHORT], H_SHORT)
    assert outcomes(lab) == ("loss", "profit")
    assert lab.t_end["main"].tolist() == [REOPEN + 1] * 2  # the first bar after the reopen
    gap_up = {REOPEN: {"o": 1910.0, "h": 1910.5, "l": 1909.5, "c": 1910.0}}
    _, lab = run(flat_table(BARS, edits=gap_up), [T_SHORT], H_SHORT)
    assert outcomes(lab) == ("profit", "loss")


def test_a_touch_before_the_break_ends_the_window_before_the_closed_hour():
    _, lab = run(flat_table(BARS, edits={BREAK - 1: {"h": 1901.5}}), [T_SHORT], H_SHORT)
    assert outcomes(lab) == ("profit", "loss") and lab.t_end["main"][0] == BREAK


def test_the_closed_hour_of_the_break_is_not_scanned_for_an_entry_that_never_crosses_it():
    ev, lab = run(flat_table(BARS), [minutes(datetime(2023, 1, 10, 19, 0))], H_SHORT)
    assert ev.kept.all() and not ev.crosses_break.any()
    assert lab.t_end["main"][0] == minutes(datetime(2023, 1, 10, 21, 0))


def test_weights_are_measured_on_the_trading_minute_grid():
    first, second = T_SHORT, minutes(datetime(2023, 1, 10, 21, 0))  # 15:30 and 16:00 NY
    ev, lab = run(flat_table(BARS), [first, second], H_SHORT)
    assert ev.kept.all() and ev.crosses_break.all()
    from ml.data import integrity as integrity_mod

    grid = integrity_mod.OpenMinutes(int(BARS[0]), int(BARS[-1]), CONFIG.market)
    w = pipeline.weights(lab, grid)
    # on the trading grid: 30 minutes shared by 2 samples, 90 by 4, 30 by 2 -> (15 + 22.5) / 120
    assert w.tolist() == pytest.approx([0.3125] * 4)


# --- exclusions ---------------------------------------------------------------------------------
def reason(table, t, horizon=H_SCALP):
    ev, _ = run(table, [t], horizon)
    return series_mod.REASONS.get(int(ev.reason[0]), "kept"), ev


def test_closed_market_and_the_daily_break_window():
    table = flat_table(BARS)
    assert reason(table, minutes(datetime(2023, 1, 10, 22, 0)))[0] == "market_closed"  # 17:00 NY
    assert reason(table, minutes(datetime(2023, 1, 10, 22, 30)))[0] == "market_closed"
    assert reason(table, minutes(datetime(2023, 1, 10, 21, 29)))[0] == "kept"  # 16:29 NY
    assert reason(table, minutes(datetime(2023, 1, 10, 21, 31)))[0] == "daily_break_window"
    assert reason(table, minutes(datetime(2023, 1, 10, 23, 5)))[0] == "daily_break_window"
    assert reason(table, minutes(datetime(2023, 1, 10, 23, 29)))[0] == "daily_break_window"
    assert reason(table, minutes(datetime(2023, 1, 10, 23, 30)))[0] == "kept"  # 18:30 NY


def test_weekend_crossings_stay_excluded_but_the_daily_break_does_not():
    friday = open_minutes(datetime(2023, 1, 12, 23), datetime(2023, 1, 14))
    fri = flat_table(friday)
    at = minutes(datetime(2023, 1, 13, 20, 30))  # 15:30 NY: a 2 h window reaches the weekend
    assert reason(fri, at, H_SHORT)[0] == "label_window_crosses_weekend"
    assert reason(fri, minutes(datetime(2023, 1, 13, 19, 0)), H_SHORT)[0] == "kept"
    assert reason(flat_table(BARS), T_SHORT, H_SHORT)[0] == "kept"  # a Tuesday: only the break


def test_a_holiday_or_early_close_is_a_gap_and_excludes_the_window():
    # the schedule has no holidays: a day with no bars at all is a gap in scheduled-open minutes
    early = BARS[(BARS < minutes(datetime(2023, 1, 10, 20, 0))) | (BARS >= BREAK)]
    why = reason(flat_table(early), minutes(datetime(2023, 1, 10, 19, 0)), H_SHORT)[0]
    assert why == "gap_or_flagged_bar_in_label_window"


def test_a_missing_bar_a_summary_bar_or_a_flagged_bar_in_the_label_window_excludes_the_entry():
    dropped = BARS[BARS != T0 + 5]
    assert reason(flat_table(dropped), T0)[0] == "gap_or_flagged_bar_in_label_window"
    summary = flat_table(BARS, flags={T0 + 5: it.F_SUMMARY})  # removed summary bar: a gap
    assert reason(summary, T0)[0] == "gap_or_flagged_bar_in_label_window"
    jump = flat_table(BARS, flags={T0 + 5: it.F_JUMP})
    assert reason(jump, T0)[0] == "gap_or_flagged_bar_in_label_window"
    assert reason(flat_table(BARS, flags={T0 + 15: it.F_JUMP}), T0)[0] == "kept"  # after the window


def test_a_gap_or_flagged_bar_in_the_atr_lookback_excludes_the_entry():
    assert reason(flat_table(BARS[BARS != T0 - 10]), T0)[0] == "gap_or_flagged_bar_in_atr_lookback"
    flagged = flat_table(BARS, flags={T0 - 10: it.F_OHLC})
    assert reason(flagged, T0)[0] == "gap_or_flagged_bar_in_atr_lookback"
    assert reason(flat_table(BARS[BARS != T0 - 300]), T0)[0] == "kept"  # outside the ATR's bars
    # a removed summary bar at a CLOSED minute (where it sits in the real export) is no gap
    closed_minute = minutes(datetime(2023, 1, 10, 22, 0))
    table = flat_table(np.sort(np.append(BARS, closed_minute)), flags={closed_minute: it.F_SUMMARY})
    assert reason(table, minutes(datetime(2023, 1, 10, 23, 40)))[0] == "kept"


def test_the_minute_before_a_closure_is_not_a_gap_but_any_other_missing_minute_is():
    edge = minutes(datetime(2023, 1, 10, 21, 59))  # 16:59 NY, the last minute before the break
    after = minutes(datetime(2023, 1, 10, 23, 40))  # 18:40 NY, the ATR lookback spans the break
    why, ev = reason(flat_table(BARS[BARS != edge]), after)
    assert why == "kept" and ev.edge_dependent[0]
    other = BARS[BARS != minutes(datetime(2023, 1, 10, 21, 40))]
    assert reason(flat_table(other), after)[0] == "gap_or_flagged_bar_in_atr_lookback"
    # the same minute inside a label window that ends at the break: no tick, no touch
    ev, lab = run(flat_table(BARS[BARS != edge]), [minutes(datetime(2023, 1, 10, 20, 0))], H_SHORT)
    assert ev.kept.all() and outcomes(lab) == ("timeout", "timeout")


def test_embargo_and_purged_candidates_are_dropped_before_any_path_is_read():
    table = flat_table(BARS)
    for code, name in (
        (splits.EMBARGO, "embargo"),
        (splits.PURGED, "purged_label_window_crosses_period_boundary"),
    ):
        ev, lab = run(table, [T0], period=code)
        assert series_mod.REASONS[int(ev.reason[0])] == name and lab is None


def test_a_candidate_in_the_sealed_period_raises():
    s = Series.from_table(flat_table(BARS), CONFIG)
    with pytest.raises(lockbox.LockboxSealedError):
        series_mod.evaluate(s, np.array([T0]), np.array([splits.TEST], np.int8), H_SCALP, CONFIG)


# --- point in time: nothing after t or after the label window can matter -------------------------
def noisy(times, after_minute, seed=5, spread_points=0):
    """The same bars, but every bar at or after ``after_minute`` gets different prices."""
    rng = np.random.default_rng(seed)
    edits = {
        int(m): {
            "h": 1900.5 + abs(rng.normal(0, 3)),
            "l": 1899.5 - abs(rng.normal(0, 3)),
            "c": 1900 + rng.normal(0, 1),
            "sp": int(rng.integers(0, 60)),
        }
        for m in times
        if m >= after_minute
    }
    return flat_table(times, edits=edits, spread_points=spread_points)


def test_changing_bars_at_or_after_t_never_changes_r_the_entry_price_or_the_spread():
    for horizon, t in ((H_SCALP, T0), (H_SHORT, minutes(datetime(2023, 1, 10, 17, 0)))):
        base, _ = run(flat_table(BARS, spread_points=12), [t], horizon)
        for seed in (1, 2, 3):
            ev, _ = run(noisy(BARS, t, seed, spread_points=12), [t], horizon)
            assert ev.kept.all() and ev.r[0] == base.r[0]
            assert ev.close[0] == base.close[0] and ev.spread[0] == base.spread[0]
            assert ev.close[0] == 1900.0 and ev.r[0] == pytest.approx(1.0)


def test_changing_bars_after_the_end_of_the_label_window_never_changes_the_label():
    for horizon, t, hit in ((H_SCALP, T0, T0 + 3), (H_SHORT, T_SHORT, REOPEN + 5)):
        base_table = flat_table(BARS, edits={hit: {"h": 1901.2 + (hit > REOPEN) * 10}})
        _, base = run(base_table, [t], horizon)
        edits = {int(m): {"h": 1950.0, "l": 1850.0} for m in BARS if m > hit}  # after t_end
        edits[hit] = {"h": 1901.2 + (hit > REOPEN) * 10}
        _, lab = run(flat_table(BARS, edits=edits), [t], horizon)
        assert outcomes(base) == outcomes(lab) == ("profit", "loss")
        assert base.t_end["main"].tolist() == lab.t_end["main"].tolist()


def test_changing_bars_after_the_end_of_the_time_barrier_changes_nothing_at_all():
    cases = (
        (H_SCALP, T0, T0 + 15),
        (H_SHORT, minutes(datetime(2023, 1, 10, 16, 0)), minutes(datetime(2023, 1, 10, 18, 0))),
        (H_SHORT, T_SHORT, REOPEN + 30),  # a window that crosses the daily break
    )
    for horizon, t, end in cases:
        ev0, lab0 = run(flat_table(BARS), [t], horizon)
        ev1, lab1 = run(noisy(BARS, end), [t], horizon)
        assert ev0.reason.tolist() == ev1.reason.tolist() and ev0.kept.all()
        for a, b in ((ev0.r, ev1.r), (ev0.close, ev1.close), (ev0.spread, ev1.spread)):
            assert a.tolist() == b.tolist()
        for v in lab0.outcome:
            assert lab0.outcome[v].tolist() == lab1.outcome[v].tolist()
            assert lab0.t_end[v].tolist() == lab1.t_end[v].tolist()
        assert lab0.entry.tolist() == lab1.entry.tolist()


# --- the lockbox ---------------------------------------------------------------------------------
class NoReads:
    config = CONFIG

    def read(self, *args, **kwargs):  # pragma: no cover - must not be reached
        raise AssertionError("bars were requested")


@pytest.fixture(autouse=True)
def sealed():
    lockbox.close_final_test()
    yield
    lockbox.close_final_test()


@pytest.mark.parametrize(
    "entry, horizon",
    [
        (datetime(2025, 7, 1, 0, 0), "H-scalp"),  # in the sealed period
        (datetime(2025, 7, 3, 12, 0), "H-short"),
        (datetime(2025, 6, 30, 23, 50), "H-scalp"),  # the label window reaches it
        (datetime(2025, 6, 30, 20, 0), "H-intraday"),
        (datetime(2025, 6, 30, 22, 55), "H-scalp"),  # T plus a daily break could reach it
    ],
)
def test_labelling_a_candidate_in_or_reaching_the_sealed_period_raises_before_reading(
    entry, horizon
):
    with pytest.raises(lockbox.LockboxSealedError):
        pipeline.label_entries(NoReads(), [entry], horizon)
    assert not lockbox.is_open()


def test_purging_uses_the_longest_calendar_window_and_the_embargo_covers_it():
    from datetime import timedelta

    assert CONFIG.window_span(H_INTRADAY) == timedelta(hours=9)
    assert CONFIG.window_span(H_SCALP) == timedelta(minutes=75)
    cut = splits.cutoffs(CONFIG)
    for horizon in CONFIG.horizons.values():
        assert CONFIG.window_span(horizon) <= CONFIG.embargo  # nothing is purged by the gap alone
        for boundary, start in (
            (CONFIG.train_end, cut.train_embargo_from),
            (CONFIG.validation_end, cut.validation_embargo_from),
        ):
            span = CONFIG.window_span(horizon)
            around = np.array(
                [start - timedelta(minutes=1), boundary - span], dtype="datetime64[s]"
            )
            codes = splits.assign(around, span, CONFIG)
            assert codes[0] in (splits.TRAIN, splits.VALIDATION) and codes[1] == splits.EMBARGO
    assert CODE["embargo"] and not series_mod.KEPT
