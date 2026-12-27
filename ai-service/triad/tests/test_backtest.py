import numpy as np
import pandas as pd
import pytest

from tsr.backtest import one_at_a_time, simulate
from tsr.costs import CostModel

FREE = CostModel(commission_per_lot_side=0, spread_add=0, min_spread=0, slip_market=0, slip_stop=0)
T0 = pd.Timestamp("2024-01-02 10:00", tz="UTC")


def bars(rows, spread=0.0):
    idx = pd.date_range(T0, periods=len(rows), freq="1min")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx, dtype=float)
    df["spread"] = spread
    return df


def order(**kw):
    base = {"ts": T0, "side": 1}
    base.update(kw)
    return pd.DataFrame([base])


FLAT = [100, 100, 100, 100]


def run(rows, cost=FREE, spread=0.0, **kw):
    return simulate(bars(rows, spread), order(**kw), cost).iloc[0]


def test_long_market_tp():
    t = run([FLAT, [100, 101, 99.5, 100.5], [100.5, 102.5, 100.2, 102]], sl_dist=1, tp_r=2)
    assert t.reason == "tp" and t.entry_px == 100 and t.r == pytest.approx(2)


def test_sl_wins_when_both_touched_in_one_bar():
    t = run([FLAT, [100, 103, 98.5, 101]], sl_dist=1, tp_r=2)
    assert t.reason == "sl" and t.r == pytest.approx(-1)


def test_short_stops_on_ask():
    # bid high 100.6 + spread 0.5 = ask 101.1 touches SL 101
    t = run([FLAT, [100, 100.6, 99.8, 100]], spread=0.5, side=-1, sl_dist=1, tp_r=2)
    assert t.entry_px == 100 and t.reason == "sl" and t.exit_px == 101 and t.r == pytest.approx(-1)


def test_gap_through_stop_fills_at_open():
    t = run([FLAT, [100, 100.5, 99.5, 100], [98, 98.5, 97.5, 98]], sl_dist=1, tp_r=2)
    assert t.reason == "sl" and t.exit_px == 98 and t.r == pytest.approx(-2)


def test_breakeven_move_applies_from_next_bar():
    t = run([FLAT, [100, 101.2, 99.5, 101], [101, 101.1, 99.8, 99.9]], sl_dist=1, tp_r=3, be_trigger_r=1)
    assert t.reason == "managed_stop" and t.r == pytest.approx(0)


def test_limit_entry_no_tp_on_fill_bar():
    rows = [FLAT, [100, 100.2, 99.5, 100], [99.6, 102, 98.9, 100], [100, 101, 99.5, 100.5]]
    t = run(rows, entry_type="limit", entry_price=99, expiry_bars=5, sl=98, tp=101)
    assert t.entry_px == 99 and t.entry_time == T0 + pd.Timedelta(minutes=2)
    assert t.reason == "tp" and t.exit_time == T0 + pd.Timedelta(minutes=3) and t.r == pytest.approx(2)


def test_limit_expires_unfilled():
    t = run([FLAT, [100, 100.2, 99.5, 100], [100, 100.2, 99.5, 100]], entry_type="limit",
            entry_price=99, expiry_bars=2, sl=98, tp=101)
    assert t.reason == "unfilled" and not t.filled


def test_time_stop_exits_next_open():
    rows = [FLAT, [100, 100.3, 99.7, 100], [100, 100.3, 99.7, 100.1], [100.2, 100.3, 99.7, 100]]
    t = run(rows, sl_dist=1, tp_r=2, time_stop_bars=2)
    assert t.reason == "time" and t.exit_px == 100.2 and t.bars_held == 3


def test_partial_then_tp():
    rows = [FLAT, [100, 101, 99.5, 100.5], [100.5, 102, 100.2, 101.5]]
    t = run(rows, sl_dist=1, tp_r=2, partial_r=1, partial_frac=0.5)
    assert t.reason == "tp" and t.r == pytest.approx(1.5)


def test_commission_reduces_r():
    cost = CostModel(commission_per_lot_side=3.5, spread_add=0, min_spread=0, slip_market=0, slip_stop=0)
    t = run([FLAT, [100, 101, 99.5, 100.5], [100.5, 102.5, 100.2, 102]], cost=cost, sl_dist=1, tp_r=2)
    assert t.r == pytest.approx(2 - 0.07) and t.r_gross == pytest.approx(2)


def test_invalidation_close_exits_next_open():
    rows = [FLAT, [100, 100.3, 99.6, 99.65], [99.7, 99.8, 99.5, 99.6]]
    t = run(rows, sl_dist=1, tp_r=2, invalidation=99.7)
    assert t.reason == "invalidation" and t.exit_px == 99.7


def test_swap_counts_calendar_nights():
    from tsr.backtest import apply_swap
    ny = lambda s: pd.Timestamp(s, tz="America/New_York").tz_convert("UTC")  # noqa: E731
    t = pd.DataFrame({"entry_time": [ny("2024-05-06 10:00"), ny("2024-05-10 10:00"), ny("2024-05-06 10:00")],
                      "exit_time": [ny("2024-05-08 10:00"), ny("2024-05-13 10:00"), ny("2024-05-06 16:00")],
                      "side": [1, 1, -1], "entry_px": 100.0, "risk": 1.0, "r": 0.0, "pnl": 0.0, "filled": True})
    s = apply_swap(t, long_pct_year=-36.5, short_pct_year=-36.5)
    assert s.nights.tolist() == [2, 3, 0]                 # Mon→Wed; Fri→Mon (3 calendar nights); intraday
    assert s.swap_r.tolist() == pytest.approx([0.2, 0.3, 0.0])  # 0.1% of 100 per night, risk 1
    assert s.r.tolist() == pytest.approx([-0.2, -0.3, 0.0])


def test_one_at_a_time_drops_overlaps():
    b = bars([FLAT] + [[100, 100.3, 99.8, 100]] * 10)
    o = pd.DataFrame({"ts": [T0, T0 + pd.Timedelta(minutes=2), T0 + pd.Timedelta(minutes=6)],
                      "side": 1, "sl_dist": 1.0, "time_stop_bars": 4})
    t = simulate(b, o, FREE)
    kept = one_at_a_time(t)
    assert list(kept.index) == [0, 2]
    assert np.all(kept.entry_idx.to_numpy()[1:] > kept.exit_idx.to_numpy()[:-1])
