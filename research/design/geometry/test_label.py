"""Tests for label.py. Synthetic bars (numbers worked out in comments) plus a
trade-by-trade cross-check against research/engine/sim.py on real DEV bars.
Run: python -m pytest research/design/geometry/test_label.py -q"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
from engine.config import Costs  # noqa: E402
from label import Market, label_events, label_grid, label_managed  # noqa: E402

COSTS = Costs(commission_lot_rt=7.0, slippage_pts=0.0)   # commission 0.07
SP = 0.10
FLAT = (100, 100, 100, 100)


def mk(bars, start="2024-01-08 10:00", spread=SP):
    t = pd.date_range(start, periods=len(bars), freq="1min")
    o, h, l, c = (np.array(x, float) for x in zip(*bars))
    return Market.from_arrays(t.to_numpy(), o, h, l, c, np.full(len(bars), spread),
                              (t.hour * 60 + t.minute).to_numpy(), t.dayofweek.to_numpy(),
                              flat_minute=None, friday_flat_minute=None)


def ev(**kw):
    d = dict(pos=0, side=1, sl=99.0, tp=np.nan, max_bars=100)
    d.update(kw)
    return pd.DataFrame([d])


def one(m, **kw):
    return label_events(m, ev(**kw), COSTS).iloc[0]


def test_long_tp():
    # fill 100.10, R_px 1.17, TP 101.0 -> (101-100.1-0.07)/1.17
    m = mk([FLAT, (100, 100.5, 99.8, 100.2), (100.2, 101.2, 100.4, 101.0)])
    t = one(m, tp=101.0)
    assert t.exit_reason == "tp" and t.r == pytest.approx(0.83 / 1.17) and t.win == 1 and t.bars == 2


def test_both_in_bar_stop_wins_and_flagged():
    m = mk([FLAT, (100, 101.5, 98.5, 100)])
    t = one(m, tp=101.0)
    assert t.exit_reason == "sl" and t.r == pytest.approx(-1.0) and t.amb


def test_gap_through_stop():
    m = mk([FLAT, (100, 100.3, 99.5, 100), (98.5, 98.8, 98.2, 98.6)])
    t = one(m)
    assert t.exit_reason == "sl_gap" and t.r == pytest.approx(-1.67 / 1.17)


def test_short_stop_on_ask():
    m = mk([FLAT, (100, 100.45, 99.9, 100.1)])
    t = one(m, side=-1, sl=100.5)
    assert t.fill == pytest.approx(100.0) and t.exit_reason == "sl" and t.r == pytest.approx(-1.0)


def test_short_tp_on_ask():
    # short fill 100.0, TP 99.0 needs ask <= 99.0 -> bid low <= 98.9
    m = mk([FLAT, (100, 100.2, 98.95, 99.5), (99.5, 99.6, 98.85, 99.0)])
    t = one(m, side=-1, sl=101.0, tp=99.0)
    assert t.exit_reason == "tp" and t.bars == 2
    assert t.r == pytest.approx((1.0 - 0.07) / 1.07)


def test_time_barrier_exit_at_close():
    # max_bars 2 -> exit at close of bar 2 (bid 100.4): (100.4-100.1-0.07)/1.17
    m = mk([FLAT, (100, 100.3, 99.9, 100.2), (100.2, 100.5, 100.1, 100.4), (100.4, 102, 100.4, 101.9)])
    t = one(m, tp=101.5, max_bars=2)
    assert t.exit_reason == "max_bars" and t.r == pytest.approx(0.23 / 1.17) and t.win == 1


def test_forced_exit_before_data_gap():
    t = pd.DatetimeIndex(["2024-01-08 10:00", "2024-01-08 10:01", "2024-01-08 10:02", "2024-01-08 11:30"])
    o = np.array([100, 100, 100.2, 101.0]); h = o + 0.3; l = o - 0.1; c = o + 0.1
    m = Market.from_arrays(t.to_numpy(), o, h, l, c, np.full(4, SP), (t.hour * 60 + t.minute).to_numpy(),
                           t.dayofweek.to_numpy(), flat_minute=None, friday_flat_minute=None)
    r = one(m, tp=105.0)
    assert r.exit_reason == "forced" and r.bars == 2      # exits at close of the bar before the gap


def test_stop_entry_no_tp_on_fill_bar():
    # buy stop 100.5 fills on bar 1 (ask high 100.7); bar-1 bid high 101.2 >= TP but TP not allowed there
    m = mk([FLAT, (100, 101.2, 99.95, 100.6), (100.6, 101.3, 100.5, 101.0)])
    e = ev(entry_kind="stop", entry_price=100.5, expiry=3, sl=99.5, tp=101.1)
    t = label_events(m, e, COSTS).iloc[0]
    assert t.fill == pytest.approx(100.5) and t.exit_reason == "tp" and t.bars == 2


def test_blocked_entry_no_fill():
    m = mk([FLAT, (100, 100.5, 99.8, 100.2)], start="2024-01-08 23:10")     # forbidden 23:00-01:00
    t = one(m, tp=101.0)
    assert t.exit_reason == "no_fill" and np.isnan(t.win)


def test_fill_anchored_geometry():
    # sl_dist 1.0, tp_dist 1.0 from fill 100.10 -> SL 99.10, TP 101.10
    m = mk([FLAT, (100, 100.5, 99.8, 100.2), (100.2, 101.2, 100.4, 101.0)])
    e = pd.DataFrame([dict(pos=0, side=1, sl_dist=1.0, tp_dist=1.0, max_bars=50)])
    t = label_events(m, e, COSTS, anchor="fill").iloc[0]
    assert t.sl_px == pytest.approx(99.10) and t.tp_px == pytest.approx(101.10) and t.exit_reason == "tp"
    assert t.r == pytest.approx(0.93 / 1.07)


def test_break_even_next_bar():
    m = mk([FLAT, (100, 101.4, 100.2, 101.0), (101.0, 101.0, 100.0, 100.1)])
    t = label_managed(m, ev(), COSTS, be_at_r=1.0).iloc[0]
    assert t.exit_reason == "be_stop" and t.r == pytest.approx(0.0, abs=1e-9)


def test_partial_then_stop():
    # partial 50% at +0.5R: level = 100.10 + 0.07 + 0.585 = 100.755 -> +0.5R on half = 0.25R
    # then stop -1R on the other half -> -0.25R total
    m = mk([FLAT, (100, 100.8, 100.0, 100.5), (100.5, 100.5, 98.8, 99.0)])
    t = label_managed(m, ev(), COSTS, partial_at_r=0.5).iloc[0]
    assert t.partial and t.r == pytest.approx(-0.25)


def test_grid_matches_events():
    rng = np.random.default_rng(0)
    n = 3000
    c = 100 + np.cumsum(rng.normal(0, 0.15, n))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.exponential(0.08, n)
    l = np.minimum(o, c) - rng.exponential(0.08, n)
    t = pd.date_range("2024-01-08 02:00", periods=n, freq="1min")
    m = Market.from_arrays(t.to_numpy(), o, h, l, c, np.full(n, SP), (t.hour * 60 + t.minute).to_numpy(),
                           t.dayofweek.to_numpy())
    pos = np.arange(10, n - 300, 7)
    side = np.where(np.arange(len(pos)) % 2, 1, -1)
    atr = np.full(len(pos), 1.2)
    g = label_grid(m, pos, side, atr, COSTS, [0.5, 1.0], [0.75, 1.5], [30, 120])
    sel = g[(g.m == 1.0) & (g.q == 1.5) & (g.h == 120)].sort_values("cand")
    e = pd.DataFrame({"pos": pos, "side": side, "sl_dist": 1.2, "tp_dist": 1.8, "max_bars": 120})
    lab = label_events(m, e, COSTS, anchor="fill")
    lab = lab[lab.exit_reason != "no_fill"]
    assert np.allclose(sel["r"].to_numpy(), lab["r"].to_numpy(), atol=1e-5)


def test_matches_engine():
    """Non-overlapping random signals on 2019 DEV bars: label_events == engine.simulate."""
    from engine.data import load_market, Arrays
    from engine.sim import Manage, simulate
    costs = Costs()
    df = load_market(costs, start=pd.Timestamp("2019-03-01"), end=pd.Timestamp("2019-06-30"))
    rng = np.random.default_rng(1)
    pos = np.arange(100, len(df) - 400, 150)
    side = rng.choice([-1, 1], len(pos))
    c = df["close"].to_numpy()
    d = 0.8 + rng.random(len(pos)) * 2
    sig = pd.DataFrame({"bar": pos, "side": side, "kind": "market", "price": np.nan,
                        "sl": c[pos] - side * d, "tp": c[pos] + side * 1.3 * d, "expiry": 1,
                        "atr": np.nan, "tag": "x", "grade": 1.0})
    tr = simulate(Arrays.from_frame(df), sig, Manage(max_bars=120), costs)
    mkt = Market.from_frame(df, costs)
    lab = label_events(mkt, pd.DataFrame({"pos": pos, "side": side, "sl": sig.sl, "tp": sig.tp,
                                          "max_bars": 120}), costs)
    lab = lab[lab.exit_reason.isin(["sl", "sl_gap", "tp", "max_bars", "forced"])].reset_index(drop=True)
    tr = tr.reset_index(drop=True)
    assert len(lab) == len(tr) and len(tr) > 300
    assert np.allclose(lab["r"], tr["r"], atol=1e-9)
    assert (lab["bars"].to_numpy() == tr["bars"].to_numpy()).all()
    assert np.allclose(lab["mfe_r"], tr["mfe_r"], atol=1e-9) and np.allclose(lab["mae_r"], tr["mae_r"], atol=1e-9)


@pytest.mark.parametrize("kw", [dict(be_at_r=0.5), dict(partial_at_r=0.5), dict(be_at_r=1.0, partial_at_r=0.6)])
def test_managed_matches_engine(kw):
    from engine.data import load_market, Arrays
    from engine.sim import Manage, simulate
    costs = Costs()
    df = load_market(costs, start=pd.Timestamp("2021-01-04"), end=pd.Timestamp("2021-04-30"))
    rng = np.random.default_rng(2)
    pos = np.arange(100, len(df) - 400, 150)
    side = rng.choice([-1, 1], len(pos))
    c = df["close"].to_numpy()
    d = 0.8 + rng.random(len(pos)) * 2
    sig = pd.DataFrame({"bar": pos, "side": side, "kind": "market", "price": np.nan,
                        "sl": c[pos] - side * d, "tp": c[pos] + side * 1.5 * d, "expiry": 1,
                        "atr": np.nan, "tag": "x", "grade": 1.0})
    tr = simulate(Arrays.from_frame(df), sig, Manage(max_bars=120, **kw), costs).reset_index(drop=True)
    lab = label_managed(Market.from_frame(df, costs), pd.DataFrame({"pos": pos, "side": side, "sl": sig.sl,
                        "tp": sig.tp, "max_bars": 120}), costs, **kw)
    lab = lab[lab.exit_reason != "no_fill"].reset_index(drop=True)
    assert len(lab) == len(tr) and len(tr) > 300
    assert np.allclose(lab["r"], tr["r"], atol=1e-9)
    assert (lab["bars"].to_numpy() == tr["bars"].to_numpy()).all()


def test_tp_r_from_fill():
    # fill 100.10, SL 99.0 -> dist 1.10, tp_r 1 -> TP 101.20 (bar 2 high 101.2 reaches it)
    m = mk([FLAT, (100, 100.5, 99.8, 100.2), (100.2, 101.2, 100.4, 101.0)])
    e = pd.DataFrame([dict(pos=0, side=1, sl=99.0, tp_r=1.0, max_bars=50)])
    t = label_events(m, e, COSTS).iloc[0]
    assert t.tp_px == pytest.approx(101.20) and t.exit_reason == "tp"


def test_news_close_matches_engine():
    from engine.data import load_market, Arrays
    from engine.sim import Manage, simulate
    costs = Costs()
    df = load_market(costs, start=pd.Timestamp("2019-01-02"), end=pd.Timestamp("2019-12-31"))
    t = df.index
    pos = np.flatnonzero((t.minute == 0) & (t.hour == 14) & (t.dayofweek == 4))   # Fridays 14:00, NFP at 15:30
    side = np.ones(len(pos), int)
    c = df["close"].to_numpy()
    sig = pd.DataFrame({"bar": pos, "side": side, "kind": "market", "price": np.nan, "sl": c[pos] - 5.0,
                        "tp": c[pos] + 5.0, "expiry": 1, "atr": np.nan, "tag": "x", "grade": 1.0})
    tr = simulate(Arrays.from_frame(df), sig, Manage(max_bars=180, news_policy="close", news_lead_min=15), costs)
    lab = label_events(Market.from_frame(df, costs, news_close_min=15),
                       pd.DataFrame({"pos": pos, "side": side, "sl": sig.sl, "tp": sig.tp, "max_bars": 180}), costs)
    lab = lab[lab.exit_reason != "no_fill"].reset_index(drop=True)
    assert len(lab) == len(tr) and (tr.reason == "news").sum() > 5
    assert np.allclose(lab["r"], tr["r"].to_numpy(), atol=1e-9)


def test_standard_geometry_vu_matches_cached_candidates():
    """vu_at in label.py == the VU used in the studies (cached candidates), on a DEV slice."""
    from engine.data import load_market
    from common import candidates
    costs = Costs(spread_model="profile")
    df = load_market(costs, end=pd.Timestamp("2023-12-31 23:59"))
    c = candidates().iloc[200000:201000]
    g = __import__("label").standard_geometry(df, c.pos.to_numpy(), np.ones(len(c), int))
    ref = np.sqrt(c.atr_m5_14 * c.seas_h1_20).to_numpy()
    assert np.allclose(g.atr_ref.to_numpy(), ref, equal_nan=True)
