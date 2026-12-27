"""Tests for the portfolio simulator and the report skeleton on hand-made bars.
Run: python -m pytest research/design/evaluation -q"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
from engine.config import Costs  # noqa: E402
from engine.data import Arrays  # noqa: E402
from engine.sim import Manage, simulate  # noqa: E402
from portfolio import RiskSettings, simulate_portfolio  # noqa: E402
import report as rp  # noqa: E402

COSTS = Costs(commission_lot_rt=7.0, slippage_pts=0.0)
SP = 0.10
FLAT = (100, 100, 100, 100)
NOFLAT = dict(flat_minute=None, friday_flat_minute=None)


def make(bars, times=None, start="2024-01-08 10:00", mins_to_a=None):
    t = pd.DatetimeIndex(times) if times is not None else pd.date_range(start, periods=len(bars), freq="1min")
    o, h, l, c = (np.array(x, float) for x in zip(*bars))
    return Arrays(time=t.to_numpy(), open=o, high=h, low=l, close=c, spread=np.full(len(bars), SP),
                  mod=(t.hour * 60 + t.minute).to_numpy(), dow=t.dayofweek.to_numpy(),
                  blocked=np.zeros(len(bars), bool),
                  mins_to_a=np.array(mins_to_a, float) if mins_to_a is not None else np.full(len(bars), np.inf))


def cand(rows):
    base = dict(side=1, entry_kind="market", entry_price=np.nan, tp=np.nan, expiry=1, max_bars=np.nan,
                atr_ref=np.nan, p_win=0.6, grade="B", selected=True, setup="x")
    out = []
    for i, r in enumerate(rows):
        out.append({**base, "event_id": i, **r})
    return pd.DataFrame(out)


def run(arr, c, risk=None, **m):
    return simulate_portfolio(arr, c, Manage(**{**NOFLAT, **m}), COSTS, risk or RiskSettings())


def reasons(res):
    return dict(zip(res["blocked"]["event_id"], res["blocked"]["reason"]))


# ------------------------------------------------------------------ parity with the engine
def test_single_positions_match_engine():
    bars = [FLAT, (100, 100.5, 99.8, 100.2), (100.2, 101.2, 100.4, 101.0), FLAT, FLAT,
            (100, 100.45, 99.9, 100.1), FLAT, (100, 101.5, 98.5, 100), FLAT, FLAT]
    arr = make(bars)
    sig = pd.DataFrame([
        {"bar": 0, "side": 1, "kind": "market", "price": np.nan, "sl": 99.0, "tp": 101.0, "expiry": 1, "atr": np.nan},
        {"bar": 4, "side": -1, "kind": "market", "price": np.nan, "sl": 100.5, "tp": np.nan, "expiry": 1, "atr": np.nan},
        {"bar": 6, "side": 1, "kind": "market", "price": np.nan, "sl": 99.0, "tp": 101.0, "expiry": 1, "atr": np.nan},
    ]).assign(tag="t", grade=1.0)
    eng = simulate(arr, sig, Manage(**NOFLAT, max_bars=3), COSTS)
    c = cand([{"pos": s.bar, "side": s.side, "sl": s.sl, "tp": s.tp} for s in sig.itertuples()])
    pf = run(arr, c, max_bars=3)["trades"]
    assert len(eng) == len(pf) == 3
    assert list(eng["reason"]) == list(pf["reason"]) == ["tp", "sl", "sl"]
    assert np.allclose(eng["r"], pf["r"]) and (eng["exit_time"].to_numpy() == pf["exit_time"].to_numpy()).all()


# ------------------------------------------------------------------ sizing
def test_lot_formula_spec_example():
    # SPEC section 3: 10,000 at 1%, stop 5$ -> loss per lot 500 + 7 = 507 -> 0.197 -> 0.19
    arr = make([FLAT, FLAT, FLAT])
    c = cand([{"pos": 0, "sl": 95.10}])                       # fill = ask 100.10 -> stop distance 5.00
    t = run(arr, c, max_bars=1)["trades"].iloc[0]
    assert t.lots == pytest.approx(0.19)


@pytest.mark.parametrize("grade,risk_pct,lots", [("A", 1.0, 0.29), ("C", 1.0, 0.09), ("A", 2.0, 0.39)])
def test_grade_multiplier_and_max_risk_per_trade(grade, risk_pct, lots):
    # A: 150/507 = 0.295 -> 0.29; C: 50/507 -> 0.09; A at 2%: 3% capped to MaxRiskPerTrade 2% -> 200/507 -> 0.39
    arr = make([FLAT, FLAT, FLAT])
    c = cand([{"pos": 0, "sl": 95.10, "grade": grade}])
    t = run(arr, c, RiskSettings(risk_pct=risk_pct), max_bars=1)["trades"].iloc[0]
    assert t.lots == pytest.approx(lots)


def test_lot_below_minimum_is_skipped_not_rounded_up():
    arr = make([FLAT, FLAT, FLAT])
    res = run(arr, cand([{"pos": 0, "sl": 95.10}]), RiskSettings(start_balance=100.0), max_bars=1)
    assert res["trades"].empty and reasons(res) == {0: "lot_min"}


# ------------------------------------------------------------------ caps
def test_max_positions():
    arr = make([FLAT] * 12)
    c = cand([{"pos": i, "sl": 95.10} for i in range(4)])
    risk = RiskSettings(scale_in_rule="none", max_open_risk=100, max_positions=3)
    res = run(arr, c, risk, max_bars=8)
    assert len(res["trades"]) == 3 and reasons(res) == {3: "max_positions"}


def test_max_open_risk():
    # grade A = 1.5% each -> two use ~2.96%, the third would exceed 3%
    arr = make([FLAT] * 12)
    c = cand([{"pos": i, "sl": 95.10, "grade": "A"} for i in range(3)])
    res = run(arr, c, RiskSettings(scale_in_rule="none", max_positions=5), max_bars=8)
    assert len(res["trades"]) == 2 and reasons(res) == {2: "open_risk"}


def test_scale_in_only_after_break_even():
    # trade 0: fill 100.10, SL 99.0 -> R_px 1.17; BE at +0.5R needs bid >= 100.10 + 0.07 + 0.585 = 100.755
    # bar 3 high 100.8 -> stop moves to 100.17 from bar 4. Candidate 1 (fills bar 2) is refused,
    # candidate 2 (fills bar 5) is accepted.
    bars = [FLAT, FLAT, FLAT, (100, 100.8, 100, 100.5), (100.5, 100.6, 100.4, 100.5), (100.5, 100.6, 100.4, 100.5),
            (100.5, 100.6, 100.4, 100.5), (100.5, 100.6, 100.4, 100.5)]
    arr = make(bars)
    c = cand([{"pos": 0, "sl": 99.0}, {"pos": 1, "sl": 99.0}, {"pos": 4, "sl": 99.0}])
    res = run(arr, c, be_at_r=0.5, max_bars=3)
    assert reasons(res) == {1: "scale_in_not_be"}
    assert sorted(res["trades"]["event_id"]) == [0, 2]


def test_hedge_blocked_or_allowed():
    arr = make([FLAT] * 6)
    c = cand([{"pos": 0, "sl": 95.10}, {"pos": 1, "side": -1, "sl": 105.0}])
    assert reasons(run(arr, c, max_bars=3)) == {1: "hedge"}
    assert len(run(arr, c, RiskSettings(hedge_policy="allow"), max_bars=3)["trades"]) == 2


def test_daily_loss_blocks_rest_of_day_only():
    # each loss ~ -1.98% (2% risk, floored lots); after two the day is below -3.5% -> blocked until next day
    t1 = pd.date_range("2024-01-08 10:00", periods=8, freq="1min")
    t2 = pd.date_range("2024-01-09 10:00", periods=4, freq="1min")
    drop = (100, 100, 94, 95)
    bars = [FLAT, FLAT, drop, FLAT, FLAT, drop, FLAT, FLAT] + [FLAT, FLAT, FLAT, FLAT]
    arr = make(bars, times=t1.append(t2))
    c = cand([{"pos": 0, "sl": 95.10}, {"pos": 3, "sl": 95.10}, {"pos": 6, "sl": 95.10}, {"pos": 8, "sl": 95.10}])
    res = run(arr, c, RiskSettings(risk_pct=2.0, max_daily_loss=3.5), max_bars=2)
    assert reasons(res) == {2: "daily_loss"}
    assert sorted(res["trades"]["event_id"]) == [0, 1, 3]


def test_max_drawdown_halts_for_good():
    t1 = pd.date_range("2024-01-08 10:00", periods=8, freq="1min")
    t2 = pd.date_range("2024-01-09 10:00", periods=4, freq="1min")
    drop = (100, 100, 94, 95)
    bars = [FLAT, FLAT, drop, FLAT, FLAT, drop, FLAT, FLAT] + [FLAT] * 4
    arr = make(bars, times=t1.append(t2))
    c = cand([{"pos": 0, "sl": 95.10}, {"pos": 3, "sl": 95.10}, {"pos": 8, "sl": 95.10}])
    res = run(arr, c, RiskSettings(risk_pct=2.0, max_drawdown=3.0, max_daily_loss=50), max_bars=2)
    assert res["halted"] and reasons(res) == {2: "halted"}


def test_entry_checked_at_open_before_intrabar_stop():
    # position 0 is stopped INSIDE bar 2; candidate 1 fills at the OPEN of bar 2 -> still sees 1 open position
    # (MaxPositions 1 -> refused). Candidate 2 fills at bar 3 -> accepted.
    bars = [FLAT, FLAT, (100, 100, 94, 95), (95, 95, 95, 95), (95, 95, 95, 95)]
    arr = make(bars)
    c = cand([{"pos": 0, "sl": 95.10}, {"pos": 1, "sl": 90.0}, {"pos": 2, "sl": 90.0}])
    res = run(arr, c, RiskSettings(max_positions=1), max_bars=2)
    assert reasons(res) == {1: "max_positions"} and sorted(res["trades"]["event_id"]) == [0, 2]


def test_same_bar_priority_is_p_win():
    arr = make([FLAT] * 5)
    c = cand([{"pos": 0, "sl": 95.10, "p_win": 0.55}, {"pos": 0, "sl": 95.10, "p_win": 0.70}])
    res = run(arr, c, RiskSettings(max_positions=1), max_bars=2)
    assert list(res["trades"]["event_id"]) == [1] and reasons(res) == {0: "max_positions"}


def test_partial_respects_lot_rounding():
    # partial 50% at +0.5R; TP later. 0.19 lots -> 0.09 closed at the partial; 0.01 lot cannot be split
    bars = [FLAT, (100, 100.2, 100, 100.1), (100.1, 102.8, 100.1, 102.6), (102.6, 106, 102.6, 105)]
    arr = make(bars)
    c = cand([{"pos": 0, "sl": 95.10, "tp": 105.0}])
    big = run(arr, c, partial_at_r=0.5, partial_frac=0.5)["trades"].iloc[0]
    small = run(arr, c, RiskSettings(start_balance=600.0), partial_at_r=0.5, partial_frac=0.5)["trades"].iloc[0]
    assert big.partial_lots == pytest.approx(0.09) and small.partial_lots == 0.0
    assert small.r == pytest.approx((105.0 - 100.10 - 0.07) / 5.07)        # whole position at the target
    assert big.r < small.r                                                    # the partial gave up some upside


def test_news_be_does_not_skip_max_bars():
    # engine bug (sim.py:183-193): the BE branch of news_policy="be" skips max_bars in the same bar
    bars = [FLAT, (100, 101, 100, 100.9), (100.9, 101, 100.8, 100.9), (100.9, 101, 100.8, 100.9), FLAT]
    arr = make(bars, mins_to_a=[np.inf, 10, 9, 8, 7])
    c = cand([{"pos": 0, "sl": 95.10}])
    t = run(arr, c, news_policy="be", max_bars=2)["trades"].iloc[0]
    assert t.reason == "max_bars" and t.bars == 2


# ------------------------------------------------------------------ report
def test_wilson():
    lo, hi = rp.wilson(50, 100)
    assert lo == pytest.approx(0.4038, abs=1e-4) and hi == pytest.approx(0.5962, abs=1e-4)


def _tr(r, days=None):
    t = pd.date_range("2024-01-08 10:00", periods=len(r), freq="h") if days is None else pd.DatetimeIndex(days)
    return pd.DataFrame({"entry_time": t, "exit_time": t + pd.Timedelta(minutes=30), "r": r})


def test_trade_stats_numbers():
    s = rp.trade_stats(_tr([1.0, -1.0, 0.02, 2.0, -1.0]))
    assert s["win%"] == 40 and s["be%"] == 20 and s["loss%"] == 40
    assert s["exp_r"] == pytest.approx(0.204) and s["pf"] == pytest.approx(3.02 / 2)
    assert s["payoff"] == pytest.approx(1.5) and s["be_win%"] == pytest.approx(40.0)
    assert rp.longest_loss_streak(np.array([-1, 0.0, -1, 1, -1])) == 2


def test_daily_stats_counts_zero_days():
    days = pd.date_range("2024-01-08", periods=5, freq="D")
    tr = _tr([1.0, -1.0, 1.0], days=["2024-01-08 10:00", "2024-01-08 11:00", "2024-01-10 10:00"])
    d = rp.daily_stats(tr, days)
    assert d["zero_trade_days%"] == 60 and d["tpd_max"] == 2 and d["trades/day"] == pytest.approx(0.6)


def test_calibration_of_calibrated_probs():
    rng = np.random.default_rng(1)
    p = rng.uniform(0.3, 0.8, 50_000)
    y = rng.random(50_000) < p
    _, c = rp.calibration(p, y)
    assert c["ece"] < 0.01 and abs(c["cal_slope"] - 1) < 0.05 and abs(c["cal_intercept"]) < 0.05


def test_icc_extremes():
    day = np.repeat(np.arange(200), 10)
    same = np.repeat(np.random.default_rng(0).random(200) < 0.5, 10)
    indep = np.random.default_rng(1).random(2000) < 0.5
    assert rp.intraday_icc(same, day)["icc"] > 0.95
    assert abs(rp.intraday_icc(indep, day)["icc"]) < 0.05


def test_bootstrap_and_cusum():
    rng = np.random.default_rng(2)
    days = pd.bdate_range("2024-01-01", periods=120)
    t = np.sort(rng.choice(days.to_numpy(), 300)) + np.timedelta64(10, "h")
    tr = _tr(np.where(rng.random(300) < 0.55, 1.0, -1.0), days=t)
    b = rp.day_block_bootstrap(tr, days, n_boot=200)
    assert b.loc["exp_r", 0.05] <= b.loc["exp_r", 0.5] <= b.loc["exp_r", 0.95]
    h = rp.cusum_threshold(tr["r"].to_numpy(), mu_good=0.10, horizon=300, n_sim=300)
    bad = np.where(rng.random(400) < 0.45, 1.0, -1.0)
    assert h > 0 and rp.cusum(bad, 0.10).max() > h


def test_gates_unknown_fails():
    g = rp.check_gates({("VAL", "exp_r"): 0.12, ("VAL", "pf"): 1.2})
    g = g.set_index("gate")["pass"]
    assert g["SPEC12 expectancy"] and not g["SPEC12 profit factor"]
    assert not g["SPEC12 sample size"] and not g["DEV acceptable: expectancy"]


def test_standard_report_runs():
    rng = np.random.default_rng(3)
    days = pd.bdate_range("2023-01-02", periods=300)
    t = np.sort(rng.choice(days.to_numpy(), 800)) + np.timedelta64(11, "h")
    tr = _tr(np.where(rng.random(800) < 0.5, 1.2, -1.0), days=t)
    tr["setup"] = rng.choice(["a", "b"], len(tr))
    cands = tr.assign(p_win=rng.uniform(0.4, 0.7, len(tr)))
    md = rp.standard_report(tr, days, "demo", cands=cands, n_boot=50)
    assert "## 4. Day-block bootstrap" in md and "## 6. Calibration" in md and "by setup" in md
