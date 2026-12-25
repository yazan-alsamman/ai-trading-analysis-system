"""Behaviour detectors (guide Section 5, decision 71): a planted episode is found, a history
without one gives none. Hand-worked on the score_v2 values and structures (kept as the record);
the v3 structures are tested in test_detectors_v3.py, the shipped v3 values in test_score_v3.py."""

from app.trader.engine.config import V2_PATH, load_engine_config
from app.trader.engine.derive import derive
from app.trader.engine.detectors import (
    grid,
    martingale,
    no_stop,
    overtrading,
    revenge,
    run_detectors,
    stop_moved_away,
    tilt,
)
from tests.trader.engine_support import history, trade

CONFIG = load_engine_config(V2_PATH)
S = {**CONFIG.detectors, "loss_beyond_sl_r": CONFIG.features["loss_beyond_sl_r"]}


def d(trades, **kw):
    return derive(history(trades, **kw))


def pad(first: int, count: int, start: float, gap: float = 300):
    """Quiet winners far apart, to reach the detectors' minimum of 10 trades."""
    return [trade(first + k, start=start + k * gap, hold=10, net=10) for k in range(count)]


# --- revenge ---------------------------------------------------------------------------------


def revenge_history(follow_gap: float):
    trades, start = [], 0
    for k in range(4):
        trades.append(trade(2 * k, start=start, hold=10, net=-100))
        trades.append(trade(2 * k + 1, start=start + 10 + follow_gap, hold=10, net=20))
        start += 300
    return trades + pad(8, 2, start)


def test_revenge_found():
    # each loss is followed 5 min later by a trade in the same direction; after the wins the
    # next trade comes hours later: rate 1, baseline 0 -> strength 1, four episodes
    result = revenge(d(revenge_history(5)), S)
    assert result.flag is True and result.episodes == 4 and result.strength == 1.0
    assert result.trade_ids[:2] == ("000", "001")
    assert result.details["baseline_rate"] == 0


def test_revenge_not_found_when_the_reentry_is_slow():
    result = revenge(d(revenge_history(60)), S)
    assert result.flag is False and result.episodes == 0 and result.strength == 0


def test_a_fast_scalper_is_not_flagged_for_speed():
    # a re-entry 2 min after every close, losses and wins alike: baseline = rate -> strength 0
    trades, start = [], 0
    for i in range(12):
        trades.append(trade(i, start=start, hold=10, net=-10 if i % 2 else 10))
        start += 12
    assert revenge(d(trades), S).flag is False


# --- martingale and grid ---------------------------------------------------------------------


def doubling(first: int, start: float, base: float = 0.1) -> list:
    """One losing streak that escalates: base loses, 2 x base loses, 4 x base wins."""
    return [
        trade(first, start=start, hold=10, volume=base, net=-10),
        trade(first + 1, start=start + 20, hold=10, volume=2 * base, net=-20),
        trade(first + 2, start=start + 40, hold=10, volume=4 * base, net=40),
    ]


def test_martingale_found():
    # v2 (C1): three escalating streaks; each has 2 steps (0.2 and 0.4, both >= 1.5 x the last
    # loss and >= 1.5 x the median volume 0.1); 3 episodes of 3 streaks of 2+ losses -> rate 1
    trades = doubling(0, 0) + doubling(3, 300) + doubling(6, 600) + pad(9, 9, 1000)
    result = martingale(d(trades), S)
    assert result.flag is True and result.episodes == 3
    assert result.details == {"losing_streaks_2_plus": 3, "escalation_rate": 1.0}
    assert result.trade_ids[:3] == ("000", "001", "002")


def test_martingale_needs_three_episodes():
    trades = doubling(0, 0) + doubling(3, 300) + pad(6, 8, 1000)
    result = martingale(d(trades), S)
    assert result.episodes == 2 and result.flag is False


def test_martingale_needs_an_escalation_rate():
    # 3 episodes, but 10 more streaks of two losses at the usual size: rate 3 / 13 < 0.25
    plain = []
    for k in range(10):
        plain += [
            trade(9 + 3 * k, start=1000 + 300 * k, hold=10, net=-10),
            trade(10 + 3 * k, start=1020 + 300 * k, hold=10, net=-10),
            trade(11 + 3 * k, start=1040 + 300 * k, hold=10, net=10),
        ]
    trades = doubling(0, 0) + doubling(3, 300) + doubling(6, 600) + plain
    result = martingale(d(trades), S)
    assert result.episodes == 3 and result.details["losing_streaks_2_plus"] == 13
    assert result.flag is False


def test_martingale_steps_must_exceed_the_usual_size():
    # the trader's usual size is 1 lot; after small losses at 0.1 the 0.2 and 0.4 trades are
    # bigger than the last loss but below 1.5 x the median volume: no step, no episode
    trades = doubling(0, 0) + doubling(3, 300) + doubling(6, 600)
    trades += [trade(9 + k, start=1000 + 300 * k, hold=10, volume=1.0, net=10) for k in range(12)]
    result = martingale(d(trades), S)
    assert result.episodes == 0 and result.flag is False


def test_martingale_not_found_with_constant_size():
    trades = [trade(i, net=-10 if i % 3 else 10) for i in range(12)]
    result = martingale(d(trades), S)
    assert result.flag is False and result.episodes == 0


def adding(first: int, start: float, *, step: float = -5, volume: float = 0.1, sl=None):
    """Three buys open at once, each added ``step`` from the one before; ``sl``: the stop
    distance below each entry (None: no stop)."""
    return [
        trade(
            first + i,
            start=start + 10 * i,
            hold=100,
            volume=volume,
            entry=2000 + step * i,
            sl=None if sl is None else 2000 + step * i - sl,
            tp=None,
        )
        for i in range(3)
    ]


def test_grid_found():
    # v2 (C2): two groups of three buys without stops, each added 5 lower: flag at 2 groups
    trades = adding(0, 0) + adding(3, 500) + pad(6, 8, 1000)
    result = grid(d(trades), S)
    assert result.flag is True and result.episodes == 2
    assert result.trade_ids[:3] == ("000", "001", "002")


def test_one_grid_group_is_not_a_flag():
    result = grid(d(adding(0, 0) + pad(3, 8, 1000)), S)
    assert result.episodes == 1 and result.flag is False


def test_scaling_in_with_stops_inside_normal_risk_is_not_grid():
    # three buys added lower, each with a 10-point stop at 0.05 lot ($50): combined $150, below
    # 2 x the median per-trade risk ($100 for the usual 0.1 lot with a 10-point stop)
    trades = adding(0, 0, volume=0.05, sl=10) + adding(3, 500, volume=0.05, sl=10)
    trades += pad(6, 8, 1000)
    result = grid(d(trades), S)
    assert result.details["averaging_groups"] == 2
    assert result.episodes == 0 and result.flag is False


def test_averaging_down_with_full_stops_beyond_twice_the_usual_risk_is_grid():
    # the same groups at the full 0.1 lot: combined $300 > 2 x $100
    trades = adding(0, 0, sl=10) + adding(3, 500, sl=10) + pad(6, 8, 1000)
    result = grid(d(trades), S)
    assert result.episodes == 2 and result.flag is True


def test_grid_not_found_when_adding_in_profit():
    # three buys open at once at rising prices (pyramiding, not a grid)
    trades = adding(0, 0, step=5) + adding(3, 500, step=5) + pad(6, 8, 1000)
    assert grid(d(trades), S).flag is False


# --- overtrading and tilt --------------------------------------------------------------------


def daily(count: int):
    """One trade a day at 10:00 for ``count`` days."""
    return [trade(i, start=i * 1440, hold=10, net=10) for i in range(count)]


def test_burst_found():
    # usual: one entry per 2-hour block; day 11 has six entries within an hour (> 3 x 1)
    trades = daily(10) + [trade(10 + k, start=10 * 1440 + 10 * k, hold=5, net=1) for k in range(6)]
    result = overtrading(d(trades), S)
    assert result.flag is True and result.episodes == 1
    assert len(result.trade_ids) == 6


def test_no_burst_in_an_even_history():
    result = overtrading(d(daily(12)), S)
    assert result.flag is False and result.episodes == 0


def tilt_history(loss: float):
    # day 11: losses close at 09:10 and 09:40 (two of ``loss`` each on about 10,000), then six
    # entries from 10:00
    day = 10 * 1440 - 60
    trades = daily(10)
    trades += [
        trade(10, start=day, hold=10, net=loss),
        trade(11, start=day + 30, hold=10, net=loss),
    ]
    trades += [trade(12 + k, start=day + 60 + 8 * k, hold=5, net=1) for k in range(6)]
    return trades


def test_tilt_found():
    # -300 on the day is more than 2% of the balance; a burst starts 20 min later
    result = tilt(d(tilt_history(-150)), S)
    assert result.flag is True and result.episodes == 1
    assert result.details["daily_loss_days"] == 1


def test_no_tilt_after_a_small_loss():
    # -60 on the day is under 2%: the same burst is overtrading, not tilt
    result = tilt(d(tilt_history(-30)), S)
    assert result.flag is False and result.episodes == 0
    assert overtrading(d(tilt_history(-30)), S).flag is True


# --- stops -----------------------------------------------------------------------------------


def test_no_stop_after_losses_found():
    # every loss (with a stop) is followed by a trade without one: 4 of 12 lack a stop overall,
    # 4 of 4 after a loss -> strength clip((1 - 1/3) / 0.3) = 1
    trades = []
    for k in range(4):
        trades.append(trade(3 * k, net=-50))
        trades.append(trade(3 * k + 1, sl=None, tp=None, net=10))
        trades.append(trade(3 * k + 2, net=10))
    result = no_stop(d(trades), S)
    assert result.flag is True and result.strength == 1.0
    assert result.details["no_stop_rate_after_loss"] == 1.0
    assert result.trade_ids == ("001", "004", "007", "010")


def test_no_stop_not_found_with_stops_everywhere():
    result = no_stop(d([trade(i, net=-10 if i % 2 else 10) for i in range(12)]), S)
    assert result.flag is False and result.episodes == 0


def test_no_stop_on_the_first_trade_of_the_day():
    # on two days the first trade has no stop and the later ones do
    trades = []
    for day in range(2):
        base = day * 1440
        trades.append(trade(10 * day, start=base, sl=None, tp=None, net=10))
        trades += [trade(10 * day + k, start=base + 60 * k, net=10) for k in range(1, 6)]
    result = no_stop(d(trades), S)
    assert result.details["first_trade_days"] == 2 and result.flag is True


def test_stop_moved_away_found_from_order_history():
    # four stopped losers; two had the stop moved from 1990 to 1980 before closing
    trades = [trade(i, net=-100, sl_final=1980.0 if i < 2 else 1990.0) for i in range(4)]
    trades += pad(4, 8, 1000)
    result = stop_moved_away(d(trades), S)
    assert result.mode == "order_history"
    assert result.flag is True and result.episodes == 2 and result.trade_ids == ("000", "001")


def test_stop_moved_away_not_found():
    trades = [trade(i, net=-100) for i in range(4)] + pad(4, 8, 1000)
    result = stop_moved_away(d(trades), S)
    assert result.flag is False and result.episodes == 0


def test_stop_moved_away_proxy_without_the_opening_stop():
    # stop at entry unknown; the stop at closing is 10 away ($100): losses of -150 and -130 are
    # beyond -1.2 R, -100 is not -> proxy, 2 of 4
    nets = [-150, -130, -100, -100]
    trades = [trade(i, known=False, sl_final=1990.0, net=n) for i, n in enumerate(nets)]
    result = stop_moved_away(d(trades + pad(4, 8, 1000)), S)
    assert result.mode == "proxy" and result.episodes == 2 and result.flag is True


def test_detectors_need_ten_trades():
    result = run_detectors(d([trade(i) for i in range(9)]), CONFIG.detectors, CONFIG.features)
    assert all(r.flag is None and "fewer than 10" in r.reason for r in result.values())
    assert set(result) == {
        "revenge",
        "martingale",
        "grid",
        "overtrading",
        "tilt",
        "no_stop",
        "stop_moved_away",
    }
