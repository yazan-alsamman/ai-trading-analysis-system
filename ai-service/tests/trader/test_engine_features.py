"""Every feature on a small hand-made history whose answer is worked out by hand (decision 70).

Defaults of ``trade``: a 0.1-lot buy at 2000 with stop 1990 and target 2020, so its money at
risk is 10 x 100 oz x 0.1 = $100 (R = net / 100); the balance starts at $10,000."""

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

import pytest

from app.trader.engine import CashFlow
from app.trader.engine import features as f
from app.trader.engine.prices import PriceFacts
from tests.trader.engine_support import at, inputs, settings, trade

approx = pytest.approx


def value(feature: f.Feature):
    assert feature.reason is None, feature.reason
    return feature.value


def unavailable(feature: f.Feature) -> str:
    assert feature.value is None
    assert feature.reason
    return feature.reason


# --- risk ------------------------------------------------------------------------------------


def test_no_sl_rate_guide_example_and_unknown_stops():
    # guide: trades 3 and 5 of 5 without a stop -> 0.4; a sixth trade whose stop is unknown
    # (no opening order, no stop at closing) is left out, not counted as "no stop"
    trades = [trade(1), trade(2), trade(3, sl=None, tp=None), trade(4), trade(5, sl=None, tp=None)]
    trades.append(trade(6, known=False, sl_final=None))
    result = f.no_sl_rate(inputs(trades))
    assert value(result) == approx(0.4)
    assert result.n == 5
    # a stop at closing proves there was one, even with the opening order unknown
    assert trade(7, known=False, sl_final=1995.0).had_stop is True


def test_no_sl_rate_too_few_known():
    assert "too few" in unavailable(f.no_sl_rate(inputs([trade(i) for i in range(4)])))


def test_risk_share_median_and_p95():
    # stop distances 10, 20, 5, 10, 40 at 0.1 lot: risks 100, 200, 50, 100, 400; every result
    # is 0, so the balance stays 10,000: shares .01 .02 .005 .01 .04
    stops = [1990, 1980, 1995, 1990, 1960]
    x = inputs([trade(i, sl=s) for i, s in enumerate(stops)])
    assert value(f.risk_pct_median(x)) == approx(0.01)
    # sorted .005 .01 .01 .02 .04; position 4 x .95 = 3.8 -> .02 + .8 x (.04 - .02) = .036
    assert value(f.risk_pct_p95(x)) == approx(0.036)


def test_risk_share_unavailable_cases():
    trades = [trade(i) for i in range(5)]
    assert unavailable(f.risk_pct_median(inputs(trades, currency="EUR"))) == f.NO_MONEY
    assert unavailable(f.risk_pct_median(inputs(trades, contract=None))) == f.NO_MONEY
    assert unavailable(f.risk_pct_p95(inputs(trades, balance=None))) == f.NO_BALANCE


def test_max_loss_pct():
    # trade 1 wins 100 (balance 10,100 after it); trade 2 loses 200 on 10,100 -> 0.019802
    trades = [trade(1, net=100), trade(2, net=-200), trade(3), trade(4), trade(5)]
    assert value(f.max_loss_pct(inputs(trades))) == approx(200 / 10_100)


def test_planned_rr_median():
    # targets 20, 30, 10, 15, 40 above the entry, stop 10 below: 2, 3, 1, 1.5, 4 -> median 2;
    # a trade whose opening order is unknown is left out
    tps = [2020, 2030, 2010, 2015, 2040]
    trades = [trade(i, tp=tp) for i, tp in enumerate(tps)] + [trade(9, known=False)]
    result = f.planned_rr_median(inputs(trades))
    assert value(result) == approx(2.0)
    assert result.n == 5


def test_realised_payoff():
    # wins 100, 300 (mean 200); losses -100, -100 (mean -100); a zero result is neither
    nets = [100, 300, -100, -100, 0]
    assert value(f.realised_payoff(inputs([trade(i, net=n) for i, n in enumerate(nets)]))) == 2.0


def test_loss_beyond_sl_rate():
    # losers with $100 at risk: R -1, -1.5, -0.5, -1.3, -1.2; below -1.2: two of five
    nets = [-100, -150, -50, -130, -120]
    x = inputs([trade(i, net=n) for i, n in enumerate(nets)])
    assert value(f.loss_beyond_sl_rate(x)) == approx(0.4)


def test_max_drawdown_on_the_trading_index():
    # index: +1000 on 10,000 -> 1.1; -2200 on 11,000 -> 0.88; +880 on 8,800 -> 0.968;
    # -1936 on 9,680 -> 0.7744; peak 1.1 -> drawdown 1 - 0.7744 / 1.1 = 0.296
    nets = [1000, -2200, 880, -1936, 0]
    assert value(f.max_drawdown(inputs([trade(i, net=n) for i, n in enumerate(nets)]))) == approx(
        0.296
    )


def test_max_drawdown_ignores_withdrawals():
    # -1000 on 10,000 is a 10% fall; a 5,000 withdrawal afterwards is not a drawdown
    trades = [trade(1, net=-1000), trade(2), trade(3), trade(4), trade(5)]
    flows = [CashFlow(at(100), -5000.0, "withdrawal")]
    assert value(f.max_drawdown(inputs(trades, flows=flows))) == approx(0.1)


def overlapping():
    # trades 1 and 2 overlap trade 3's entry at minute 120; 4 and 5 are alone
    return [
        trade(1, start=0, hold=300),
        trade(2, start=60, hold=300),
        trade(3, start=120, hold=30),
        trade(4, start=400),
        trade(5, start=500),
    ]


def test_exposure_peak():
    # at minute 120 three trades of $100 risk are open on 10,000: 0.03
    assert value(f.exposure_peak(inputs(overlapping()))) == approx(0.03)


def test_exposure_peak_uses_the_proxy_for_a_trade_without_stop():
    # trade 2 has no stop: its risk is the median stop risk of the others, $100 -> still 0.03
    trades = overlapping()
    trades[1] = trade(2, start=60, hold=300, sl=None, tp=None)
    assert value(f.exposure_peak(inputs(trades))) == approx(0.03)


def test_leverage_used_p95():
    # notional per trade 0.1 x 100 x 2000 = 20,000 = 2 x the balance; at the entries:
    # 2, 4, 6, 2, 2 -> sorted 2 2 2 4 6, position 3.8 -> 4 + .8 x 2 = 5.6
    assert value(f.leverage_used_p95(inputs(overlapping()))) == approx(5.6)


# --- discipline ------------------------------------------------------------------------------


def test_risk_cv_on_the_risk_share():
    # shares .01 .01 .02 .02 .01: mean .014, population sd sqrt(24e-6) -> cv 0.349927
    stops = [1990, 1990, 1980, 1980, 1990]
    result = f.risk_cv(inputs([trade(i, sl=s) for i, s in enumerate(stops)]))
    assert value(result) == approx(0.0048989795 / 0.014)
    # v2 (B3): no fallback to the volume; without stops it is unavailable
    vols = [0.1, 0.1, 0.2, 0.2, 0.1]
    no_stops = inputs([trade(i, volume=v, sl=None, tp=None) for i, v in enumerate(vols)])
    assert "too few" in unavailable(f.risk_cv(no_stops))


def test_trades_per_day():
    # 3, 1, 2, 1, 3 trades on five days: mean 2, max 3, cv sqrt(0.8) / 2 = 0.447214
    counts, trades, i = [3, 1, 2, 1, 3], [], 0
    for day, count in enumerate(counts):
        for k in range(count):
            trades.append(trade(i, start=day * 1440 + k * 60))
            i += 1
    x = inputs(trades)
    assert value(f.trades_per_day_mean(x)) == 2.0
    assert value(f.trades_per_day_max(x)) == 3.0
    assert value(f.trades_per_day_cv(x)) == approx(0.8**0.5 / 2)


def test_disposition_ratio():
    # winners held 10-50 min (median 30), losers 30-90 min (median 60) -> 2.0
    wins = [trade(i, hold=h, net=10) for i, h in enumerate([10, 20, 30, 40, 50])]
    losses = [trade(10 + i, hold=h, net=-10) for i, h in enumerate([60, 90, 30, 45, 75])]
    assert value(f.disposition_ratio(inputs(wins + losses))) == 2.0


def test_hour_entropy():
    # all at one hour: 0; three at 10:00 and three at 11:00: ln 2 / ln 24; every hour once: 1
    assert value(f.hour_entropy(inputs([trade(i, start=1440 * i) for i in range(5)]))) == 0
    two = [trade(i, start=1440 * i + 60 * (i % 2)) for i in range(6)]
    assert value(f.hour_entropy(inputs(two))) == approx(0.693147 / 3.178054, rel=1e-5)
    every = [trade(i, start=60 * i) for i in range(24)]
    assert value(f.hour_entropy(inputs(every))) == approx(1.0)


def test_symbol_features_are_unavailable_for_gold_only():
    x = inputs([trade(i) for i in range(5)])
    assert unavailable(f.symbol_count(x)) == f.GOLD_ONLY
    assert unavailable(f.symbol_hhi(x)) == f.GOLD_ONLY


def test_tp_hit_rate():
    # target 2020, stop distance 10: tolerance 1.0; exits 2020 and 2019.5 hit, others do not
    exits = [2020, 2019.5, 2018.9, 2005, 1990]
    assert value(f.tp_hit_rate(inputs([trade(i, exit=e) for i, e in enumerate(exits)]))) == 0.4


def test_early_close_rate():
    # planned move 20, half 10: winners closed at +5 and +9.99 are early, +10 is not
    exits = [2005, 2009.99, 2010, 2015, 2020]
    assert value(f.early_close_rate(inputs([trade(i, exit=e) for i, e in enumerate(exits)]))) == 0.4


def test_weekend_hold_rate():
    # one of five is opened on Friday 22:00 and closed on Monday: held over Saturday 12:00
    friday_late = 4 * 1440 + 12 * 60
    trades = [trade(1, start=friday_late, hold=3 * 1440)] + [trade(i) for i in range(2, 6)]
    assert value(f.weekend_hold_rate(inputs(trades))) == approx(0.2)


# --- psychology ------------------------------------------------------------------------------


def test_size_after_loss():
    # volume / previous volume after a loss: 2, 1.5, 2, 1.5, 2 (median 2); after a win: 1 x 5
    plan = [(0.1, -10), (0.2, 10), (0.2, -10), (0.3, 10), (0.3, -10), (0.6, 10), (0.6, -10)]
    plan += [(0.9, 10), (0.9, -10), (1.8, 10), (1.8, 0)]
    trades = [trade(i, volume=v, net=n) for i, (v, n) in enumerate(plan)]
    assert value(f.size_after_loss(inputs(trades))) == 2.0


def test_reentry_gap_after_loss():
    # each trade lasts 10 min; the next opens 5 min after a loss and 20 min after a win -> 0.25
    trades, start = [], 0
    for i in range(11):
        net = -10 if i % 2 == 0 else 10
        trades.append(trade(i, start=start, hold=10, net=net))
        start += 10 + (5 if net < 0 else 20)
    assert value(f.reentry_gap_after_loss(inputs(trades))) == 0.25


def test_martingale_index():
    # losing streak at each entry 0 1 2 0 1 0 and volumes .1 .2 .4 .1 .2 .1 rank identically
    plan = [(0.1, -10), (0.2, -10), (0.4, 10), (0.1, -10), (0.2, 10), (0.1, 0)]
    trades = [trade(i, volume=v, net=n) for i, (v, n) in enumerate(plan)]
    assert value(f.martingale_index(inputs(trades))) == approx(1.0)


def test_martingale_index_constant_volume_and_no_losses():
    flat = [trade(i, net=-10 if i % 2 else 10) for i in range(6)]
    result = f.martingale_index(inputs(flat))
    assert value(result) == 0.0 and "same volume" in result.note
    assert "no losing" in unavailable(
        f.martingale_index(inputs([trade(i, net=5) for i in range(6)]))
    )


def streaky():
    # three losses closing at 10, 30, 50; four 0.2-lot wins opened at 60-90; one far trade
    trades = [trade(i, start=s, hold=10, net=-10) for i, s in enumerate([0, 20, 40])]
    trades += [
        trade(3 + i, start=s, hold=10, volume=0.2, net=1) for i, s in enumerate([60, 70, 80, 90])
    ]
    trades.append(trade(7, start=1000, hold=10, net=1))
    return trades


def test_tilt_score():
    # entries within 2 h after each close: 6 5 4 3 2 1 0 0 -> baseline 21 / 8 = 2.625;
    # after the third loss (close 50): 4 entries -> rate 4 / 2.625; their volume 0.2 against the
    # mean 1.2 / 8 = 0.15 -> size 4/3; tilt = 1.5238 x 1.3333 = 2.031746
    result = f.tilt_score(inputs(streaky()))
    assert value(result) == approx(4 / 2.625 * 0.2 / 0.15)
    assert result.n == 1


def test_overconfidence():
    # the third win closes at 90; one entry (0.2 lot) follows within 2 h: 1 / 2.625 x 4/3
    assert value(f.overconfidence(inputs(streaky()))) == approx(1 / 2.625 * 0.2 / 0.15)


def test_tilt_without_a_streak_is_unavailable():
    alternating = [trade(i, net=-10 if i % 2 else 10) for i in range(8)]
    assert "no run of 3+" in unavailable(f.tilt_score(inputs(alternating)))


def test_pnl_after_loss():
    # five pairs: a loss of R -1, then 5 min later a trade of R -1.5; the next pair starts 60
    # min later. After a loss: five trades of -1.5; the others: five of -1 -> -0.5
    trades, start = [], 0
    for k in range(5):
        trades.append(trade(2 * k, start=start, hold=10, net=-100))
        trades.append(trade(2 * k + 1, start=start + 15, hold=10, net=-150))
        start += 15 + 10 + 60
    assert value(f.pnl_after_loss(inputs(trades))) == approx(-0.5)


def test_same_side_reentry():
    # five losses, each followed 10 min later by a winner: four buys and one sell -> 0.8
    trades, start = [], 0
    for k in range(5):
        trades.append(trade(2 * k, start=start, hold=10, net=-10))
        side = "sell" if k == 2 else "buy"
        trades.append(trade(2 * k + 1, start=start + 20, hold=10, net=10, side=side))
        start += 120
    assert value(f.same_side_reentry(inputs(trades))) == approx(0.8)


# --- entry quality ---------------------------------------------------------------------------


def priced(trades, facts_list, **kw):
    facts = {t.trade_id: fx for t, fx in zip(trades, facts_list, strict=True)}
    return inputs(trades, facts=facts, **kw)


def test_mae_and_mfe_in_r():
    # stop distance 10: adverse 2-10 -> R .2-1 (median .6); favourable 5-25 -> .5-2.5 (median 1.5)
    trades = [trade(i) for i in range(5)]
    facts = [PriceFacts(True, adverse=2 * (i + 1), favourable=5 * (i + 1)) for i in range(5)]
    x = priced(trades, facts)
    assert value(f.mae_r(x)) == approx(0.6)
    assert value(f.mfe_r(x)) == approx(1.5)


def test_mae_uses_atr_without_a_stop():
    # no stop, ATR 5, adverse 5 -> 1.0 for each
    trades = [trade(i, sl=None, tp=None) for i in range(5)]
    x = priced(trades, [PriceFacts(True, atr=5.0, adverse=5.0, favourable=0.0)] * 5)
    assert value(f.mae_r(x)) == 1.0


def test_entry_efficiency():
    # (fav, adv): (3,1) .75 (1,1) .5 (1,3) .25 (2,0) 1 (0,2) 0 -> median .5; (0,0) left out
    pairs = [(3, 1), (1, 1), (1, 3), (2, 0), (0, 2), (0, 0)]
    trades = [trade(i) for i in range(6)]
    x = priced(trades, [PriceFacts(True, favourable=a, adverse=b) for a, b in pairs])
    result = f.entry_efficiency(x)
    assert value(result) == 0.5 and result.n == 5


def test_exit_efficiency():
    # winners captured 5, 10, 3, 8, 10 of a favourable move of 10 -> median .8
    exits = [2005, 2010, 2003, 2008, 2010]
    trades = [trade(i, exit=e) for i, e in enumerate(exits)]
    x = priced(trades, [PriceFacts(True, favourable=10.0, adverse=0.0)] * 5)
    assert value(f.exit_efficiency(x)) == approx(0.8)


def test_trend_alignment():
    # buys with slope +1 (x3) aligned, a buy with slope -1 not, a sell with slope -1 aligned;
    # a zero slope and a missing slope are left out -> 4 / 5
    trades = [trade(i) for i in range(4)] + [trade(4, side="sell", sl=2010, tp=1980)]
    trades += [trade(5), trade(6)]
    slopes = [1, 1, 1, -1, -1, 0, None]
    x = priced(trades, [PriceFacts(True, slope=s) for s in slopes])
    assert value(f.trend_alignment(x)) == approx(0.8)


@dataclass(frozen=True)
class FakeEvent:
    time_utc: datetime
    code: str = "US_NFP"


@dataclass
class FakeCalendar:
    coverage_from: date
    coverage_to: date
    events: tuple  # datetimes (an NFP release) or FakeEvents

    def covers(self, when: datetime) -> bool:
        return self.coverage_from <= when.date() <= self.coverage_to

    def near(self, when: datetime, minutes: float, importance=None) -> list:
        span = timedelta(minutes=minutes)
        found = [e if isinstance(e, FakeEvent) else FakeEvent(e) for e in self.events]
        return [e for e in found if when - span <= e.time_utc <= when + span]


def test_news_entry_rate():
    # history clock = UTC + 2. Entries (UTC) at 08:00, 09:00, ... ; releases at 08:15 (within
    # 15 min of the 08:00 entry, ends included) and 10:20 (5 min before none, 20 after 10:00:
    # no) and 11:10 (10 min after the 11:00 entry: yes) -> 2 of 5
    trades = [trade(i, utc_offset_hours=2) for i in range(5)]
    base = trades[0].open_utc
    events = (base + timedelta(minutes=15), base + timedelta(hours=2, minutes=20))
    events += (base + timedelta(hours=3, minutes=10),)
    calendar = FakeCalendar(date(2021, 6, 1), date(2026, 12, 31), events)
    assert value(f.news_entry_rate(inputs(trades, calendar=calendar))) == approx(0.4)
    # v2 (A3): a press conference 5 min after the 09:00 entry does not count
    presser = FakeEvent(base + timedelta(hours=1, minutes=5), "US_FOMC_PRESSER")
    calendar = FakeCalendar(date(2021, 6, 1), date(2026, 12, 31), (*events, presser))
    assert value(f.news_entry_rate(inputs(trades, calendar=calendar))) == approx(0.4)
    statement = FakeEvent(base + timedelta(hours=1, minutes=5), "US_FOMC_STATEMENT")
    calendar = FakeCalendar(date(2021, 6, 1), date(2026, 12, 31), (*events, statement))
    assert value(f.news_entry_rate(inputs(trades, calendar=calendar))) == approx(0.6)


def test_news_entry_rate_unavailable_cases():
    calendar = FakeCalendar(date(2021, 6, 1), date(2026, 12, 31), ())
    assert unavailable(f.news_entry_rate(inputs([trade(i) for i in range(5)]))) == f.NO_CALENDAR
    no_clock = inputs([trade(i) for i in range(5)], calendar=calendar)
    assert unavailable(f.news_entry_rate(no_clock)) == f.NO_UTC
    # entries before the calendar starts are unavailable, never "no news" (design rule 3)
    late = FakeCalendar(date(2027, 1, 1), date(2027, 12, 31), ())
    early = inputs([trade(i, utc_offset_hours=2) for i in range(5)], calendar=late)
    assert "coverage" in unavailable(f.news_entry_rate(early))


def _moved(year):
    return [
        replace(
            t,
            open_time=t.open_time.replace(year=year),
            close_time=t.close_time.replace(year=year),
            open_utc=t.open_utc.replace(year=year),
            close_utc=t.close_utc.replace(year=year),
        )
        for t in (trade(i, utc_offset_hours=0) for i in range(5))
    ]


def test_news_entry_rate_on_the_real_calendar_before_its_start():
    """Calendar v2026.12.22-1 starts on 2016-01-19: entries before it are unavailable, not 0;
    a 2020 history is now inside the coverage (it was not with v2026.12.18-2)."""
    from app.trader.news import load_calendar

    calendar = load_calendar()
    assert calendar.coverage_from == date(2016, 1, 19)
    assert "coverage" in unavailable(f.news_entry_rate(inputs(_moved(2015), calendar=calendar)))
    in_2020 = f.news_entry_rate(inputs(_moved(2020), calendar=calendar))
    assert in_2020.value is not None and in_2020.reason is None


def test_spread_cost_r_uses_the_reference_spread():
    # v2 (A2): reference spread 0.3 x 0.1 lot x 100 oz = 3, plus commissions 2 4 0 2 6, over
    # $100 at risk: .05 .07 .03 .05 .09 -> .05; the per-bar spread of the price facts is ignored
    commissions = [-2.0, -4.0, 0.0, -2.0, -6.0]
    trades = [trade(i, commission=c) for i, c in enumerate(commissions)]
    s = settings(reference_spread=0.3)
    x = priced(trades, [PriceFacts(True, spread=9.0) for _ in trades], s=s)
    assert value(f.spread_cost_r(x)) == approx(0.05)
    # and it needs no candles
    assert value(f.spread_cost_r(inputs(trades, s=s))) == approx(0.05)


def test_chase_rate():
    # ATR 4 -> a chase is a move of more than 6 in the trade's direction before the entry:
    # buys +7 (yes), +5, -8; sells -7 (yes), +7 -> 2 of 5
    trades = [trade(i) for i in range(3)] + [
        trade(3 + i, side="sell", sl=2010, tp=1980) for i in range(2)
    ]
    moves = [7, 5, -8, -7, 7]
    x = priced(trades, [PriceFacts(True, atr=4.0, chase_move=m) for m in moves])
    assert value(f.chase_rate(x)) == approx(0.4)


def test_entry_quality_without_prices_is_unavailable_not_zero():
    x = inputs([trade(i) for i in range(10)], price_reason="no prices for the period (test)")
    for name in ("mae_r", "mfe_r", "entry_efficiency", "exit_efficiency", "trend_alignment"):
        assert unavailable(getattr(f, name)(x)) == "no prices for the period (test)"
    assert unavailable(f.chase_rate(x)) == "no prices for the period (test)"
    assert f.spread_cost_r(x).value is not None  # v2: a constant spread, no candles needed


# --- performance -----------------------------------------------------------------------------

NETS = [100, 300, -100, -100, 0]


def performance():
    return inputs([trade(i, net=n) for i, n in enumerate(NETS)])


def test_win_rate_breakeven_and_profit_factor():
    x = performance()
    assert value(f.win_rate(x)) == approx(0.4)  # 2 wins of 5 (a zero is not a win)
    assert value(f.breakeven_wr(x)) == approx(100 / 300)  # |avg loss| / (avg win + |avg loss|)
    assert value(f.profit_factor(x)) == 2.0  # 400 / 200


def test_profit_factor_without_losses_is_unavailable():
    assert "no losing" in unavailable(f.profit_factor(inputs([trade(i, net=5) for i in range(5)])))


def test_expectancy_and_sharpe_in_r():
    # R 1 3 -1 -1 0: mean 0.4; sample sd sqrt(11.2 / 4) = 1.673320 -> 0.239046
    x = performance()
    assert value(f.expectancy_r(x)) == approx(0.4)
    assert value(f.sharpe_trade(x)) == approx(0.4 / (2.8**0.5))


def weekly(net: float, weeks: int = 5):
    return [trade(i, start=i * 7 * 1440, net=net) for i in range(weeks)]


def test_edge_pvalue_exact_cases():
    # identical positive R: every centred value is 0, every resampled mean 0 < observed, so
    # p = (0 + 1) / (2000 + 1); identical negative R: every resample reaches it -> p = 1
    assert value(f.edge_pvalue(inputs(weekly(50)))) == approx(1 / 2001)
    assert value(f.edge_pvalue(inputs(weekly(-50)))) == 1.0


def test_edge_pvalue_needs_weeks():
    four_days = [trade(i, start=i * 1440, net=50) for i in range(5)]
    assert "weeks" in unavailable(f.edge_pvalue(inputs(four_days)))


def test_skill_vs_random():
    # no price move: every random copy equals the trader -> all ties -> 0.5
    assert value(f.skill_vs_random(inputs([trade(i) for i in range(6)]))) == 0.5
    # 20 buys that all gained 10: a copy ties only if every side comes out "buy" (2^-20), so
    # nearly all 1,000 copies are below the trader
    right = [trade(i, exit=2010) for i in range(20)]
    assert value(f.skill_vs_random(inputs(right))) >= 0.999


def test_return_concentration_top_tenth_of_winners():
    # v2 (B7): wins 1..20 sum 210; the top 10% is 2 trades, 20 + 19 = 39 -> 39 / 210
    nets = [*range(1, 21), -5]
    x = inputs([trade(i, net=n) for i, n in enumerate(nets)])
    assert value(f.return_concentration(x)) == approx(39 / 210)
    # wins 1..21 sum 231: 10% of 21 rounds up to 3 trades, 21 + 20 + 19 = 60 -> 60 / 231
    x = inputs([trade(i, net=n) for i, n in enumerate([*range(1, 22), -5])])
    assert value(f.return_concentration(x)) == approx(60 / 231)
    # 19 winners: unavailable, whatever the minimum for other features
    x = inputs([trade(i, net=n) for i, n in enumerate([*range(1, 20), -5])])
    assert "too few winning trades (19 of at least 20)" in unavailable(f.return_concentration(x))


def test_performance_is_deterministic():
    x = inputs([trade(i, start=i * 2000, net=(-1) ** i * 37 + i) for i in range(30)])
    assert f.edge_pvalue(x) == f.edge_pvalue(x)
    assert f.skill_vs_random(x) == f.skill_vs_random(x)


# --- strategy profile ------------------------------------------------------------------------


def test_hold_and_style():
    x = inputs([trade(i, hold=h) for i, h in enumerate([10, 20, 30, 40, 50])])
    assert value(f.median_hold_minutes(x)) == 30
    assert value(f.style(x)) == "intraday"
    assert value(f.style(inputs([trade(i, hold=5) for i in range(5)]))) == "scalper"
    assert (
        value(f.style(inputs([trade(i, start=i * 3000, hold=2000) for i in range(5)]))) == "swing"
    )


def test_main_session():
    # history clock = UTC + 2: entries at 10:00 and 11:00 (UTC 8, 9: London), three at 15:00
    # (UTC 13: the London-New York overlap) -> overlap
    starts = [0, 60, 300, 300 + 1440, 300 + 2880]
    x = inputs([trade(i, start=s, utc_offset_hours=2) for i, s in enumerate(starts)])
    assert value(f.main_session(x)) == "london_new_york_overlap"
    assert unavailable(f.main_session(inputs([trade(i) for i in range(5)]))) == f.NO_UTC


def test_long_share_and_ea_share():
    sides = ["buy", "buy", "sell", "buy", "sell"]
    sources = ["ea", "manual", "ea", None, "manual"]
    x = inputs(
        [
            trade(i, side=s, sl=None, tp=None, source=src)
            for i, (s, src) in enumerate(zip(sides, sources, strict=True))
        ]
    )
    assert value(f.long_share(x)) == approx(0.6)
    assert value(f.ea_share(x)) == 0.5  # 2 of the 4 whose source is known
    assert "expert advisor" in unavailable(f.ea_share(inputs([trade(i) for i in range(5)])))


def test_every_feature_is_computed_with_value_or_reason():
    result = f.compute_features(inputs([trade(i, net=(-1) ** i * 10) for i in range(12)]))
    assert set(result) == {spec.name for spec in f.FEATURES}
    for name, feature in result.items():
        assert (feature.value is None) == (feature.reason is not None), name
    axes = {spec.axis for spec in f.FEATURES}
    assert axes == {*f.AXES, "profile"}


def test_settings_come_from_the_config():
    assert settings()["news_window_minutes"] == 15
    assert settings()["after_loss_minutes"] == 30
    assert settings()["ema_period"] == 50
