"""Simulator tests on hand-made bars. Every expected number is worked out in
the comment next to it. Run: python -m pytest research/tests -q"""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.config import Costs  # noqa: E402
from engine.data import Arrays  # noqa: E402
from engine.sim import Manage, simulate  # noqa: E402

COSTS = Costs(commission_lot_rt=7.0, slippage_pts=0.0)   # commission 0.07 per ounce
SP = 0.10                                                # spread in price


def make(bars, start="2024-01-08 10:00", blocked=None, spread=SP):
    t = pd.date_range(start, periods=len(bars), freq="1min")
    o, h, l, c = (np.array(x, float) for x in zip(*bars))
    return Arrays(time=t.to_numpy(), open=o, high=h, low=l, close=c, spread=np.full(len(bars), spread),
                  mod=(t.hour * 60 + t.minute).to_numpy(), dow=t.dayofweek.to_numpy(),
                  blocked=np.array(blocked if blocked else [False] * len(bars)),
                  mins_to_a=np.full(len(bars), np.inf))


def sig(bar=0, side=1, kind="market", price=np.nan, sl=99.0, tp=np.nan, expiry=1, atr=np.nan):
    return pd.DataFrame([{"bar": bar, "side": side, "kind": kind, "price": price, "sl": sl, "tp": tp,
                          "expiry": expiry, "atr": atr, "tag": "t", "grade": 1.0}])


NOFLAT = dict(flat_minute=None, friday_flat_minute=None)
FLAT = (100, 100, 100, 100)


def run(arr, s, **m):
    return simulate(arr, s, Manage(**{**NOFLAT, **m}), COSTS)


def test_long_take_profit():
    # fill = ask at open 100 + 0.10 = 100.10; R_px = 1.10 + 0.07 = 1.17
    # TP 101.0 -> pnl = 101.0 - 100.10 - 0.07 = 0.83 -> r = 0.7094
    arr = make([FLAT, (100, 100.5, 99.8, 100.2), (100.2, 101.2, 100.4, 101.0)])
    t = run(arr, sig(tp=101.0)).iloc[0]
    assert t.reason == "tp" and t.entry == pytest.approx(100.10)
    assert t.r == pytest.approx(0.83 / 1.17)


def test_stop_wins_when_both_in_same_bar():
    # bar 1 touches 101.5 (TP) and 98.5 (SL): stop counts -> r = -1
    arr = make([FLAT, (100, 101.5, 98.5, 100)])
    t = run(arr, sig(tp=101.0)).iloc[0]
    assert t.reason == "sl" and t.r == pytest.approx(-1.0)


def test_gap_through_stop_fills_at_open():
    # bar 2 opens 98.5 below SL 99 -> exit 98.5 -> pnl = 98.5 - 100.10 - 0.07 = -1.67 -> r = -1.4274
    arr = make([FLAT, (100, 100.3, 99.5, 100), (98.5, 98.8, 98.2, 98.6)])
    t = run(arr, sig()).iloc[0]
    assert t.reason == "stop_gap" and t.r == pytest.approx(-1.67 / 1.17)


def test_short_stop_triggers_on_ask():
    # short fills at bid 100.0, SL 100.5; bar high 100.45 + spread 0.10 = 100.55 ask -> stopped
    # pnl = 100.0 - 100.5 - 0.07 = -0.57, R_px = 0.5 + 0.07 -> r = -1
    arr = make([FLAT, (100, 100.45, 99.9, 100.1)])
    t = run(arr, sig(side=-1, sl=100.5)).iloc[0]
    assert t.entry == pytest.approx(100.0) and t.reason == "sl" and t.r == pytest.approx(-1.0)


def test_break_even_move_applies_next_bar():
    # BE at +1R needs bid >= 100.10 + 0.07 + 1.17 = 101.34; bar 1 high 101.4 -> stop to 100.17 (net 0)
    # bar 2 drops to 100.0 -> exit at 100.17 -> r = 0
    arr = make([FLAT, (100, 101.4, 100.2, 101.0), (101.0, 101.0, 100.0, 100.1)])
    t = run(arr, sig(), be_at_r=1.0).iloc[0]
    assert t.reason == "stop_moved" and t.r == pytest.approx(0.0, abs=1e-9)


def test_partial_then_target():
    # partial 50% at +0.5R: level = 100.10 + 0.07 + 0.585 = 100.755 -> 0.5 * 0.585 = 0.2925
    # TP 102.0 for the rest: 0.5 * (102 - 100.10 - 0.07) = 0.915 -> total 1.2075 -> r = 1.0321
    arr = make([FLAT, (100, 100.8, 100.2, 100.7), (100.7, 102.1, 100.9, 102.0)])
    t = run(arr, sig(tp=102.0), partial_at_r=0.5, partial_frac=0.5).iloc[0]
    assert t.reason == "tp" and t.pnl_px == pytest.approx(1.2075)


def test_news_block_cancels_entry():
    arr = make([FLAT, (100, 101, 99.5, 100)], blocked=[False, True])
    assert run(arr, sig()).empty


def test_buy_stop_gap_fills_at_open_ask():
    # buy stop 101.0; bar 1 opens 101.3 -> ask 101.4 -> fill 101.4; max_bars=1 exits at close bid 101.5
    arr = make([FLAT, (101.3, 101.6, 101.2, 101.5), (101.5, 101.6, 101.4, 101.5)])
    t = run(arr, sig(kind="stop", price=101.0, sl=100.0), max_bars=1).iloc[0]
    assert t.entry == pytest.approx(101.4) and t.reason == "max_bars" and t.exit == pytest.approx(101.5)


def test_session_flat_exits_at_close():
    arr = make([FLAT, (100, 100.2, 99.9, 100.1), (100.1, 100.3, 100.0, 100.2)])
    t = simulate(arr, sig(), Manage(flat_minute=10 * 60 + 2, friday_flat_minute=None), COSTS).iloc[0]
    assert t.reason == "session" and t.exit == pytest.approx(100.2)


def test_forbidden_entry_window():
    arr = make([FLAT, FLAT], start="2024-01-08 23:29")
    assert run(arr, sig()).empty


def test_one_position_at_a_time():
    arr = make([FLAT, (100, 100.2, 99.9, 100.1), (100.1, 100.2, 100.0, 100.1), (100.1, 100.2, 100, 100.1)])
    s = pd.concat([sig(bar=0), sig(bar=1)])
    tr = run(arr, s, max_bars=3)
    assert len(tr) == 1


def test_trailing_stop():
    # trail starts at +0.5R (bid >= 100.10+0.07+0.585 = 100.755), distance 0.5
    # bar 1 high 101.5 -> stop = 101.5 - 0.5 = 101.0 from bar 2; bar 2 low 100.9 -> exit 101.0
    # pnl = 101.0 - 100.10 - 0.07 = 0.83
    arr = make([FLAT, (100, 101.5, 100.2, 101.3), (101.3, 101.4, 100.9, 101.0)])
    t = run(arr, sig(atr=0.5), trail_start_r=0.5, trail_atr=1.0).iloc[0]
    assert t.reason == "stop_moved" and t.pnl_px == pytest.approx(0.83)


def test_wrong_side_stop_is_skipped():
    arr = make([FLAT, (100, 100.2, 99.9, 100.1)])
    assert run(arr, sig(sl=101.0)).empty
