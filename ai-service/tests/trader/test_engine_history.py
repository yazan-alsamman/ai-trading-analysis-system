"""The engine's input model, the clipped price source (design rule 2) and the price facts."""

from datetime import datetime, timedelta

import pytest

from app.trader.engine import FutureAccessError, evaluate
from app.trader.engine.derive import derive
from app.trader.engine.history import ClippedPrices, clip
from app.trader.engine.prices import ema_slope, price_facts
from app.trader.ledger import load_config
from app.trader.market import Bar, MemorySource
from tests.trader.engine_support import history, settings, trade

MARKET = load_config().market
MINUTE = timedelta(minutes=1)


def bar(when: datetime, o, h, low, c, spread=0.2) -> Bar:
    return Bar(when, o, h, low, c, 100, 10, spread)


# --- the input model -------------------------------------------------------------------------


def test_normalise_sorts_and_drops_a_stop_on_the_wrong_side():
    # a buy with its stop above the entry: the opening stop and target become unknown (guide 2.4)
    wrong = trade(2, sl=2005.0)
    h = history([trade(3), wrong, trade(1)])
    assert [t.trade_id for t in h.trades] == ["001", "002", "003"]
    fixed = h.trades[1]
    assert (fixed.initial_known, fixed.sl_initial, fixed.tp_initial) == (False, None, None)
    assert h.issues == ("stop_wrong_side:002",)


def test_a_trade_closing_before_it_opens_is_refused():
    with pytest.raises(ValueError):
        history([trade(1, hold=-5)])


def test_derive_balance_risk_and_r():
    # balance 10,000; trade 0 wins 100, then trade 1 (no stop) opens on 10,100 and uses the
    # median stop risk of the others ($100) as its proxy
    h = history([trade(0, net=100), trade(1, sl=None, tp=None, net=-50), trade(2, sl=1980)])
    d = derive(h)
    assert d.balance_before == (10_000, 10_100, 10_050)
    assert d.stop_risk == (100, None, 200)
    assert d.risk == (100, 150, 200)  # median of 100 and 200 is 150
    assert d.proxy_used == (False, True, False)
    assert d.r == (1.0, -50 / 150, 0.0)


def test_derive_atr_proxy_when_no_trade_has_a_stop():
    h = history([trade(0, sl=None, tp=None, net=40)])
    d = derive(h, {"000": 4.0}, settings())
    # 1 x ATR 4 x 100 oz x 0.1 lot = $40 -> R = 1
    assert d.risk == (40.0,) and d.r == (1.0,) and d.proxy_basis == "atr"


# --- the price clip (design rule 2) ---------------------------------------------------------


def minute_bars(start: datetime, count: int, price: float = 2000.0) -> list[Bar]:
    return [bar(start + i * MINUTE, price, price + 1, price - 1, price) for i in range(count)]


def test_a_request_for_any_later_price_fails():
    source = MemorySource(minute_bars(datetime(2026, 3, 2, 8), 600), MARKET)
    prices = ClippedPrices(source, datetime(2026, 3, 2, 10, 30, 40))
    assert prices.limit == datetime(2026, 3, 2, 10, 30)
    bars = prices.m1(datetime(2026, 3, 2, 10), prices.limit)
    assert bars[-1].time + MINUTE <= datetime(2026, 3, 2, 10, 30, 40)  # closed by the last close
    for later in (prices.limit + timedelta(seconds=1), prices.limit + MINUTE, datetime(2027, 1, 1)):
        with pytest.raises(FutureAccessError):
            prices.m1(datetime(2026, 3, 2, 10), later)
    assert not prices.covers(datetime(2026, 3, 2, 10), prices.limit + MINUTE)


class Spy:
    """A candle source that records every request."""

    def __init__(self, source) -> None:
        self.source, self.max_window, self.requests = source, source.max_window, []

    def get_m1(self, start, end):
        self.requests.append((start, end))
        return self.source.get_m1(start, end)

    def covers(self, start, end):
        return self.source.covers(start, end)


def test_the_engine_never_reads_past_the_last_close():
    # the source holds a "future" week after the history; the engine must never ask for it
    bars = minute_bars(datetime(2026, 2, 20), 20 * 1440)
    spy = Spy(MemorySource(bars, MARKET))
    trades = [trade(i, start=60 * i, utc_offset_hours=2) for i in range(12)]
    last_close = max(t.close_utc for t in trades)
    result = evaluate(history(trades), candles=spy)
    assert spy.requests
    assert max(end for _, end in spy.requests) <= last_close
    assert result.features["mae_r"].value is not None


def test_clip_needs_real_times():
    source = MemorySource([], MARKET)
    assert clip(source, history([trade(1)])) is None  # the clock offset is unknown
    assert clip(None, history([trade(1, utc_offset_hours=2)])) is None


def test_evaluate_says_why_there_are_no_prices():
    trades = [trade(i) for i in range(10)]
    no_source = evaluate(history(trades)).features["mae_r"]
    assert no_source.value is None and "no candle source" in no_source.reason
    no_clock = evaluate(history(trades), candles=MemorySource([], MARKET)).features["mae_r"]
    assert no_clock.value is None and "clock offset" in no_clock.reason


# --- price facts -----------------------------------------------------------------------------


def test_excursions_use_only_bars_wholly_inside_the_trade():
    # buy at 2000 at 10:00:30, out at 2003 at 10:05:30 (UTC). The 10:00 bar opened before the
    # entry and the 10:05 bar closes after the exit: their extremes (1990, 2010) are not seen.
    t = trade(1, start=0.5, hold=5, exit=2003.0, utc_offset_hours=0)
    bars = [bar(datetime(2026, 3, 2, 10, 0), 2000, 2001, 1990, 2000)]
    bars += [
        bar(datetime(2026, 3, 2, 10, m), 2000, high, low, 2000)
        for m, high, low in [(1, 2004, 1999), (2, 2006, 1998), (3, 2002, 1997), (4, 2001, 1999)]
    ]
    bars.append(bar(datetime(2026, 3, 2, 10, 5), 2003, 2010, 2002, 2003))
    prices = clip(MemorySource(bars, MARKET), history([t]))
    facts = price_facts(history([t]), prices, settings())["001"]
    assert facts.covered
    assert facts.adverse == 3.0 and facts.favourable == 6.0  # 2000 - 1997, 2006 - 2000


def test_a_sell_is_valued_at_the_bid_plus_the_reference_spread():
    # v2 (A2): the ask side is bid + the configuration's reference spread, not the bar's own
    t = trade(1, side="sell", sl=2010, tp=1980, start=0.5, hold=3, exit=1999.0, utc_offset_hours=0)
    bars = [bar(datetime(2026, 3, 2, 10, 0), 2000, 2050, 1950, 2000, spread=9.0)]  # before entry
    bars.append(bar(datetime(2026, 3, 2, 10, 1), 2000, 2002, 1995, 2000, spread=3.0))
    bars.append(bar(datetime(2026, 3, 2, 10, 2), 2000, 2000, 2000, 2000, spread=3.0))
    s = settings(reference_spread=0.5)
    facts = price_facts(history([t]), clip(MemorySource(bars, MARKET), history([t])), s)
    # ask high 2002.5 -> adverse 2.5; ask low 1995.5 -> favourable 4.5
    assert facts["001"].adverse == 2.5 and facts["001"].favourable == 4.5


def hourly_series(end: datetime, hours: int) -> list[Bar]:
    """One M1 bar at the top of each hour: close 2000 + k, high close + 1, low close - 1."""
    first = end - hours * timedelta(hours=1)
    return [
        bar(first + k * timedelta(hours=1), 2000 + k, 2001 + k, 1999 + k, 2000 + k)
        for k in range(hours)
    ]


def test_atr_and_trend_slope_from_closed_hours():
    # every H1 bar: high - low = 2, |high - previous close| = 2, |low - previous close| = 0
    # -> true range 2 -> ATR 2; rising closes -> positive EMA slope
    t = trade(1, start=0.5, hold=30, utc_offset_hours=0)  # entry 10:00:30 UTC
    bars = hourly_series(datetime(2026, 3, 2, 10), 100)
    bars += minute_bars(datetime(2026, 3, 2, 10), 40, 2100.0)  # the trade's own minutes
    facts = price_facts(history([t]), clip(MemorySource(bars, MARKET), history([t])), settings())
    f = facts["001"]
    assert f.atr == pytest.approx(2.0)
    assert f.slope > 0
    assert f.chase_move is None  # fewer than 30 M1 bars in the 75 minutes before the entry
    assert f.spread is None  # the last bar before the entry is older than 10 minutes


def test_too_few_hours_give_no_atr():
    t = trade(1, start=0.5, utc_offset_hours=0)
    bars = hourly_series(datetime(2026, 3, 2, 10), 30)
    f = price_facts(history([t]), clip(MemorySource(bars, MARKET), history([t])), settings())
    assert f["001"].atr is None and f["001"].slope is None


def test_chase_move_and_spread_before_the_entry():
    # 40 M1 bars 09:20-09:59: the first opens at 1990, the last closes at 1998 with spread 0.25
    t = trade(1, start=0.5, utc_offset_hours=0)
    bars = [
        bar(
            datetime(2026, 3, 2, 9, 20) + i * MINUTE,
            1990 + 0.2 * i,
            1991 + 0.2 * i,
            1989 + 0.2 * i,
            1990 + 0.2 * i,
        )
        for i in range(39)
    ]
    bars.append(bar(datetime(2026, 3, 2, 9, 59), 1997.8, 1998.5, 1997.5, 1998.0, spread=0.25))
    bars += minute_bars(datetime(2026, 3, 2, 10), 40, 1999.0)  # the trade's own minutes
    f = price_facts(history([t]), clip(MemorySource(bars, MARKET), history([t])), settings())
    assert f["001"].chase_move == pytest.approx(8.0)
    assert f["001"].spread == 0.25


def test_a_trade_outside_the_coverage_is_not_priced():
    t_old = trade(1, start=0.5, utc_offset_hours=0)
    t_new = trade(2, start=3 * 1440, utc_offset_hours=0)
    bars = minute_bars(datetime(2026, 3, 4, 0), 3 * 1440)  # starts after trade 1
    h = history([t_old, t_new])
    facts = price_facts(h, clip(MemorySource(bars, MARKET), h), settings())
    assert facts["001"].covered is False and facts["002"].covered is True


def test_ema_slope_of_a_flat_series_is_zero():
    assert ema_slope([5.0] * 80, 50) == 0
    assert ema_slope([5.0] * 40, 50) is None
