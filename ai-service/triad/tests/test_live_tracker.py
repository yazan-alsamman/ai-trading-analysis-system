"""Tracker fill / exit rules match the backtest simulator conventions."""
import pandas as pd

from tsr.live.engine import Signal
from tsr.live.tracker import Tracker

T0 = pd.Timestamp("2025-03-04 10:00", tz="UTC")


def sig(side=1, sl=2.0, tp=None, book="V12", fe=T0 + pd.Timedelta(hours=5)):
    return Signal(book=book, ts=T0 + pd.Timedelta(minutes=1), bar_ts=T0, side=side, ref_price=100.0, sl_dist=sl,
                  tp_dist=tp, weight=1.0, force_exit=fe, info={})


def bar(k):
    return T0 + pd.Timedelta(minutes=k)


def test_fill_next_open_and_stop(tmp_path):
    tr = Tracker(tmp_path, fresh=True)
    p, why = tr.accept(sig())
    assert why is None
    tr.on_bar(bar(1), 100.5, 101.0, 100.0, 100.8, 0.2)       # fill at 100.5 + spread
    assert abs(p.entry - 100.7) < 1e-9 and p.r is None
    ev = tr.on_bar(bar(2), 100.0, 100.2, 98.0, 98.5, 0.2)    # low 98.0 ≤ SL 98.7
    assert ev and ev[0].reason == "sl" and abs(ev[0].r + 1.0) < 1e-9


def test_stop_first_when_both_touched_and_target(tmp_path):
    tr = Tracker(tmp_path, fresh=True)
    tr.accept(sig(tp=2.0))
    tr.on_bar(bar(1), 100.0, 100.1, 99.9, 100.0, 0.0)
    ev = tr.on_bar(bar(2), 100.0, 103.0, 97.0, 100.0, 0.0)   # both touched → stop
    assert ev[0].reason == "sl"
    tr.accept(sig(tp=2.0))
    tr.on_bar(bar(3), 100.0, 100.1, 99.9, 100.0, 0.0)
    ev = tr.on_bar(bar(4), 100.0, 102.5, 99.5, 102.0, 0.0)
    assert ev[0].reason == "tp" and abs(ev[0].r - 1.0) < 1e-9


def test_forced_exit_at_open_and_limits(tmp_path):
    tr = Tracker(tmp_path, fresh=True)
    tr.accept(sig(side=-1, fe=bar(3)))
    tr.on_bar(bar(1), 100.0, 100.2, 99.8, 100.0, 0.3)         # short fills at bid 100.0
    tr.on_bar(bar(2), 100.0, 100.2, 99.8, 100.0, 0.3)
    ev = tr.on_bar(bar(3), 99.0, 99.2, 98.8, 99.0, 0.3)       # forced at open, short exits at ask 99.3
    assert ev[0].reason == "time" and abs(ev[0].exit - 99.3) < 1e-9
    for _ in range(3):
        assert tr.accept(sig())[0] is not None
    assert tr.accept(sig())[0] is None                        # 4th V12 position refused
    assert tr.accept(sig(side=-1, book="REV2"))[1] is not None  # REV2 opposite an open V12 → skipped
