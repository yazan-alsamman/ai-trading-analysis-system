"""Context rules C01-C05 and hindsight notes A01-A02 on made-up bars (server clock = UTC + 2)."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import cache

import pytest

from app.trader.context import evaluate_context
from app.trader.context.at_entry import against_trend, display_timeframe
from app.trader.context.frames import Frames
from app.trader.context.indicators import Trend, atr
from app.trader.ledger import Level, build_ledger
from app.trader.market import Bar, MemorySource, OffsetPeriod
from tests.trader.synthetic import CONFIG, T, report

CONTEXT = replace(CONFIG, context={**CONFIG.context, "warmup_bars": 70})
MIN = timedelta(minutes=1)
FIRST = datetime(2026, 2, 1, 22, 0)  # a Sunday, before gold reopens
LAST = datetime(2026, 3, 4)
ENTRY_UTC = datetime(2026, 3, 2, 7, 0)  # the synthetic START, 09:00 on a clock two hours ahead
WINTER = OffsetPeriod(
    "w", date(2026, 1, 1), date(2026, 3, 29), "resolved", 2, 20, 20, 1.0, 3, 0, "high", "B"
)


def trading(t: datetime) -> bool:
    """Gold's week: Sunday 23:00 UTC to Friday 22:00 UTC, with a break 22:00-23:00 UTC."""
    if t.hour == 22:
        return False
    day = t.weekday()
    return day < 4 or (day == 4 and t.hour < 22) or (day == 6 and t.hour >= 23)


def rel(t: datetime) -> float:
    """Minutes from the entry."""
    return (t - ENTRY_UTC) / MIN


def flat(_: datetime) -> float:
    return 3000.0


def up(t: datetime) -> float:
    return 3000.0 + 0.05 * ((t - FIRST) / MIN)


def down(t: datetime) -> float:
    return 4500.0 - 0.05 * ((t - FIRST) / MIN)


def make_bars(path, spread=0.2, first=FIRST, edit=None, last=LAST) -> list[Bar]:
    bars, t = [], first
    while t < last:
        if trading(t):
            close, before = path(t + MIN), path(t)
            high, low = max(before, close) + 0.1, min(before, close) - 0.1
            bar = Bar(t, before, high, low, close, 50, 5000, spread)
            bars.append(edit(bar) if edit else bar)
        t += MIN
    return bars


@cache
def shared(path) -> MemorySource:
    return MemorySource(make_bars(path), CONTEXT.market)


def custom(path, **kwargs) -> MemorySource:
    return MemorySource(make_bars(path, **kwargs), CONTEXT.market)


def price(path=flat) -> float:
    return round(path(ENTRY_UTC), 2)


def trade(path=flat, **kwargs) -> T:
    """A 60-minute trade (display timeframe M15) entered at the path's price, stop 1 below."""
    values = {"open": 0, "close": 60, "entry": price(path), "sl": price(path) - 1.0,
              "tp": None, "pnl": -0.5}  # fmt: skip
    return T(**(values | kwargs))


def evaluate(trades, source, offsets=(WINTER,), config=CONTEXT, edit=None):
    parsed = report(trades)
    if edit:
        edit(parsed)
    ledger = build_ledger(parsed, config)
    ledger.time_offsets = list(offsets)
    return evaluate_context(parsed, ledger, source, config)


def rules_of(result, ticket=1):
    return sorted(r.rule for r in result.results if r.ticket == ticket)


def statuses_of(result, ticket=1):
    return {(s.rule, s.status) for s in result.statuses if s.ticket == ticket}


def notes_of(result, rule, ticket=1):
    return [n for n in result.notes if n.rule == rule and n.ticket == ticket]


# --- timeframes and bars ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "minutes, expected",
    [(1, "M1"), (4.9, "M1"), (5, "M5"), (29, "M5"), (30, "M15"), (119, "M15"), (120, "H1"),
     (24 * 60, "H1"), (24 * 60 + 1, "H4")],
)  # fmt: skip
def test_display_timeframe_is_inferred_from_the_holding_time(minutes, expected):
    assert display_timeframe(timedelta(minutes=minutes), CONFIG.context) == expected


def test_bars_follow_the_server_clock_and_the_forming_bar_is_never_read():
    frames = Frames(shared(up), "Europe/Athens", CONTEXT.context)
    noon = datetime(2026, 3, 2, 10, 0)  # 12:00 on the server clock
    h4 = frames.closed_bars("H4", noon, 3)
    assert [b.start.hour for b in h4] == [0, 4, 8] and h4[-1].start.day == 2
    # an hour into the next H4 bar: still the same last closed bar
    assert frames.closed_bars("H4", noon + timedelta(hours=1), 1)[0].start == h4[-1].start
    # 30 seconds into the 12:00 minute: the 12:00 bar is forming, 11:59 is the last closed
    last = frames.closed_bars("M1", noon + timedelta(seconds=30), 1)[0]
    assert last.start == datetime(2026, 3, 2, 11, 59)
    assert frames.closed_bars("M1", noon, 1)[0].start == datetime(2026, 3, 2, 11, 59)


def test_daily_bars_are_server_days_and_weekly_bars_are_built_from_them():
    frames = Frames(shared(up), "Europe/Athens", CONTEXT.context)
    when = datetime(2026, 3, 3, 9, 0)
    days = frames.closed_bars("D1", when, 3)
    assert [d.start.date() for d in days][-1] == date(2026, 3, 2) and days[-2].start.day == 27
    weeks = frames.closed_bars("W1", when, 2)
    assert [w.start.date() for w in weeks] == [date(2026, 2, 16), date(2026, 2, 23)]
    friday = frames.bar("D1", datetime(2026, 2, 27))
    assert weeks[-1].close == friday.close and weeks[-1].high >= friday.high


def test_summer_server_time_is_three_hours_ahead():
    frames = Frames(MemorySource([], CONTEXT.market), "Europe/Athens", CONTEXT.context)
    assert frames.to_local(datetime(2026, 7, 1, 12, 0)) == datetime(2026, 7, 1, 15, 0)
    assert frames.to_utc(datetime(2026, 7, 1, 0, 0)) == datetime(2026, 6, 30, 21, 0)


# --- C01 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path, side, hit",
    [(down, "buy", True), (up, "sell", True), (up, "buy", False), (down, "sell", False),
     (flat, "buy", False), (flat, "sell", False)],
)  # fmt: skip
def test_c01_against_the_trend_on_both_higher_timeframes(path, side, hit):
    sl = price(path) - 1 if side == "buy" else price(path) + 1
    result = evaluate([trade(path, side=side, sl=sl)], shared(path))
    assert ("C01" in rules_of(result)) == hit
    context = result.trades[0]
    assert (context.grade, context.display_timeframe, context.timeframe_basis) == (
        "B",
        "M15",
        "inferred",
    )
    assert context.higher_timeframes == ("H1", "H4")
    if hit:
        (found,) = [r for r in result.results if r.rule == "C01"]
        assert (found.kind, found.severity.name, found.estimated) == (
            "context_warning",
            "LOW",
            False,
        )


def test_c01_needs_both_timeframes_against_and_neutral_means_no_finding():
    class Setup:
        ticket, side, level = 1, "buy", Level.P

    class Config:
        severity = {"C01": "Low"}
        messages = {"C01": "{direction} {tf1} {tf2} {display}"}

    class Context:
        config = Config

    def trends(first, second):
        return {"H1": Trend(first, -1, -1, 1), "H4": Trend(second, -1, -1, 1)}

    for states, hit in [(("down", "down"), True), (("down", "neutral"), False),
                        (("neutral", "down"), False), (("down", "up"), False)]:  # fmt: skip
        found = against_trend(Setup, Context, trends(*states), "M15", ("H1", "H4"), "ok")
        assert bool(found) == hit


# --- C02, C03 -----------------------------------------------------------------------------------


def m15_atr(path=flat):
    frames = Frames(shared(path), "Europe/Athens", CONTEXT.context)
    return atr(frames.closed_bars("M15", ENTRY_UTC, 70), 14)[-1]


@pytest.mark.parametrize(
    "factor, expected",
    [(0.49, ["C02"]), (0.51, []), (2.9, []), (3.1, ["C03"])],
)
def test_c02_c03_stop_distance_in_atrs_of_the_display_timeframe(factor, expected):
    result = evaluate([trade(sl=price() - factor * m15_atr())], shared(flat))
    assert [r for r in rules_of(result) if r in ("C02", "C03")] == expected


def test_a_stop_known_only_at_close_is_estimated():
    def unknown_at_entry(parsed):
        for p in parsed.positions:
            p.sl_status, p.initial_sl, p.initial_tp = "initial_unknown", None, None

    result = evaluate([trade(sl=price() - 0.01)], shared(flat), edit=unknown_at_entry)
    (found,) = [r for r in result.results if r.rule == "C02"]
    assert found.levels["stop"] == Level.I and found.estimated and found.severity.name == "LOW"


def test_no_stop_means_not_assessable_for_c02_c03_and_the_hindsight_notes():
    result = evaluate([trade(sl=None)], shared(flat))
    assert {(r, s) for r, s in statuses_of(result) if s == "not_assessable_no_stop"} == {
        (r, "not_assessable_no_stop") for r in ("C02", "C03", "A01", "A02")
    }


# --- C04 ----------------------------------------------------------------------------------------


def ramp(candles: int):
    """Flat, then rising 0.003 a minute for the last ``candles`` closed M15 candles."""
    start = ENTRY_UTC - candles * 15 * MIN

    def path(t):
        return 3000.0 + 0.003 * max(0.0, (t - start) / MIN)

    return path


@pytest.mark.parametrize("candles, side, hit", [(4, "buy", False), (5, "buy", True),
                                                (5, "sell", False), (6, "buy", True)])  # fmt: skip
def test_c04_a_run_of_five_candles_in_the_trades_direction(candles, side, hit):
    path = ramp(candles)
    sl = price(path) - 1 if side == "buy" else price(path) + 1
    result = evaluate([trade(path, side=side, sl=sl)], shared(path))
    assert ("C04" in rules_of(result)) == hit
    if hit:
        (found,) = [r for r in result.results if r.rule == "C04"]
        assert found.details["run"] >= 5 and "candles in a row" in found.details["reason"]


def test_c04_a_stretched_move_without_a_long_run():
    def path(t):  # two big candles
        return 3000.0 + 0.05 * max(0.0, (t - (ENTRY_UTC - 30 * MIN)) / MIN)

    result = evaluate([trade(path, sl=price(path) - 1)], shared(path))
    (found,) = [r for r in result.results if r.rule == "C04"]
    assert found.details["run"] < 5 and found.measured > 2


# --- C05 ----------------------------------------------------------------------------------------


def with_entry_spread(value):
    def edit(bar):
        return replace(bar, spread=value) if bar.time == ENTRY_UTC else bar

    return edit


@pytest.mark.parametrize("spread, hit", [(0.9, True), (0.2001, True), (0.2, False), (0.1, False)])
def test_c05_spread_above_its_95th_percentile_for_the_hour(spread, hit):
    result = evaluate([trade()], custom(flat, edit=with_entry_spread(spread)))
    assert ("C05" in rules_of(result)) == hit
    if hit:
        (found,) = [r for r in result.results if r.rule == "C05"]
        assert found.levels["spread"] == Level.R and found.details["days"] >= 20
        assert found.measured == spread and found.threshold == pytest.approx(0.2)
        assert "lower bound" in found.details["note"]


def test_c05_without_a_spread_or_enough_history():
    result = evaluate([trade()], custom(flat, edit=with_entry_spread(0.0)))
    assert ("C05", "not_assessable_no_spread") in statuses_of(result)
    short = custom(flat, first=datetime(2026, 2, 25, 22, 0))
    assert ("C05", "insufficient_evidence") in statuses_of(evaluate([trade()], short))


# --- grade, point in time, price badge ----------------------------------------------------------


def test_too_little_history_is_grade_c_and_the_rules_need_grade_b():
    result = evaluate([trade()], custom(flat, first=datetime(2026, 2, 27, 22, 0)))
    context = result.trades[0]
    assert context.grade == "C" and context.grade_notes
    assert {(r, s) for r, s in statuses_of(result) if r in ("C01", "C02", "C03", "C04")} == {
        (r, "insufficient_context_grade") for r in ("C01", "C02", "C03", "C04")
    }


def test_an_unresolved_offset_gives_every_rule_the_status_and_no_result():
    result = evaluate([trade()], shared(flat), offsets=())
    assert result.results == [] and result.notes == []
    assert statuses_of(result) == {
        (r, "unavailable_offset_unresolved")
        for r in ("C01", "C02", "C03", "C04", "C05", "A01", "A02")
    }
    assert result.trades[0].grade == "C"


def test_the_bar_of_the_entry_minute_never_changes_an_at_entry_result():
    def spike(bar):
        if bar.time == ENTRY_UTC:
            return replace(bar, high=bar.close + 500, low=bar.close - 500, close=bar.close - 300)
        return bar

    trades = [trade(up, side="sell", sl=price(up) + 1), trade(up, sl=price(up) - 1)]
    plain = evaluate(trades, shared(up))
    spiked = evaluate(trades, custom(up, edit=spike))
    assert len(plain.results) >= 2 and {"C01", "C04"} <= {r.rule for r in plain.results}
    assert plain.trades == spiked.trades


def test_a_fill_outside_the_fxpro_bar_caps_every_result_at_estimated():
    far = price() + 5.0
    result = evaluate([trade(entry=far, sl=far - 50.0)], shared(flat))
    assert result.trades[0].price_badge == "fill_outside_fxpro_range"
    (found,) = [r for r in result.results if r.rule == "C03"]
    assert found.levels["price"] == Level.E and found.estimated
    inside = evaluate([trade(sl=price() - 50.0)], shared(flat))
    assert inside.trades[0].price_badge == "ok"
    assert "price" not in [r for r in inside.results if r.rule == "C03"][0].levels


# --- A01, A02 -----------------------------------------------------------------------------------


def rise_then(after):
    """3000 up to 3001 in the 30 minutes to the exit, then ``after(minutes since exit)``."""

    def path(t):
        m = rel(t)
        return 3000.0 + m / 30 if m <= 30 else after(m - 30)

    return path


def a01(path, **kwargs):
    values = {"entry": 3000.0, "sl": 2999.0, "tp": 3003.0, "pnl": 1.0, "close": 30}
    return evaluate(
        [T(open=0, **(values | kwargs))], shared(path) if path in (flat,) else custom(path)
    )


def test_a01_price_reaches_the_target_after_a_manual_profitable_close():
    path = rise_then(lambda m: 3001.0 + 0.1 * m)
    (note,) = notes_of(a01(path), "A01")
    assert note.outcome == "found" and note.levels["stop"] != Level.I and not note.estimated
    assert 17 <= note.details["reached_after"] <= 22 and note.details["minutes"] == 60


@pytest.mark.parametrize("target, found", [(3007.05, True), (3007.15, False)])
def test_a01_window_is_twice_the_holding_time(target, found):
    path = rise_then(lambda m: 3001.0 + 0.1 * m)  # bar 59 minutes after the exit is the last read
    assert bool(notes_of(a01(path, tp=target), "A01")) == found


def test_a01_the_stop_first_means_no_note_and_so_do_other_closes():
    def after(m):
        return 3001.0 - 0.1 * m if m < 30 else 3004.0

    path = rise_then(after)
    assert notes_of(a01(path), "A01") == []
    rising = rise_then(lambda m: 3001.0 + 0.1 * m)
    assert notes_of(a01(rising, by="tp"), "A01") == []  # not a manual close
    assert notes_of(a01(rising, pnl=-0.5, close=30), "A01") == []  # not a profit


def test_a01_target_and_stop_in_one_bar_is_ambiguous():
    def edit(bar):
        return replace(bar, high=3010.0, low=2990.0) if bar.time == ENTRY_UTC + 40 * MIN else bar

    path = rise_then(lambda m: 3001.0)
    result = evaluate([T(open=0, close=30, entry=3000.0, sl=2999.0, tp=3003.0, pnl=1.0)],
                      custom(path, edit=edit))  # fmt: skip
    (note,) = notes_of(result, "A01")
    assert note.outcome == "ambiguous"


def test_a01_without_a_target_uses_one_r_beyond_the_exit():
    path = rise_then(lambda m: 3001.0 + 0.1 * m)
    (note,) = notes_of(a01(path, tp=None), "A01")
    assert note.details["target"] == pytest.approx(3002.0) and note.levels["target"] == Level.D


def a02_path(peak):
    def path(t):
        m = rel(t)
        return 3000.0 + peak * m / 10 if m <= 10 else 3000.0 + peak - (peak + 0.5) * (m - 10) / 20

    return path


@pytest.mark.parametrize("peak, found", [(1.5, True), (0.7, False)])
def test_a02_one_r_up_at_best_then_a_net_loss(peak, found):
    result = evaluate([T(open=0, close=30, entry=3000.0, sl=2999.0, tp=None, pnl=-0.5)],
                      custom(a02_path(peak)))  # fmt: skip
    notes = notes_of(result, "A02")
    assert bool(notes) == found
    if found:
        assert notes[0].details["measured"] == pytest.approx(1.6, abs=0.05)
        assert notes[0].outcome == "found" and notes[0].levels["path"] == Level.R


def test_a02_a_winner_is_not_given_back():
    result = evaluate([T(open=0, close=30, entry=3000.0, sl=2999.0, tp=None, pnl=0.2)],
                      custom(a02_path(1.5)))  # fmt: skip
    assert notes_of(result, "A02") == []


@pytest.mark.parametrize("spread, found", [(0.2, True), (1.0, False)])
def test_sells_are_valued_on_the_ask(spread, found):
    def path(t):  # a sell: price falls 1.5 in ten minutes, then comes back above entry
        m = rel(t)
        return 3000.0 - 1.5 * m / 10 if m <= 10 else 2998.5 + 2.0 * (m - 10) / 20

    sell = T(open=0, close=30, entry=3000.0, side="sell", sl=3001.0, tp=None, pnl=-0.5)
    result = evaluate([sell], custom(path, spread=spread))
    assert bool(notes_of(result, "A02")) == found


def test_a_trade_shorter_than_one_full_bar_is_too_short():
    result = evaluate([trade(close=1.5)], shared(flat))
    assert {(r, s) for r, s in statuses_of(result) if r in ("A01", "A02")} == {
        ("A01", "not_assessable_too_short"), ("A02", "not_assessable_too_short")
    }  # fmt: skip
    assert result.trades[0].display_timeframe == "M1"
    longer = evaluate([trade(close=2.5)], shared(flat))
    assert not [s for _, s in statuses_of(longer) if s == "not_assessable_too_short"]


def test_a_39_minute_trade_has_a_path_and_is_not_too_short():
    result = evaluate([trade(close=39)], shared(flat))
    assert not [s for _, s in statuses_of(result) if s.startswith("not_assessable")]
    assert result.trades[0].outcome_path["status"] == "ok"
    assert 37 <= result.trades[0].outcome_path["bars"] <= 39


def test_missing_candles_are_reported_as_no_candles_never_as_too_short():
    """The same 39-minute trade over a source that has no bars for its minutes."""
    sparse = MemorySource(
        [b for b in make_bars(flat) if not ENTRY_UTC <= b.time < ENTRY_UTC + 45 * MIN],
        CONTEXT.market,
    )
    result = evaluate([trade(close=39)], sparse)
    assert {(r, s) for r, s in statuses_of(result) if r in ("A01", "A02")} == {
        ("A01", "not_assessable_no_candles"), ("A02", "not_assessable_no_candles")
    }  # fmt: skip
    assert result.trades[0].outcome_path == {"status": "not_assessable_no_candles"}
    # and a trade too short for any whole minute stays "too short" even without bars
    short = evaluate([trade(close=1.5)], sparse)
    assert {s for r, s in statuses_of(short) if r == "A01"} == {"not_assessable_too_short"}
    assert short.trades[0].outcome_path == {"status": "not_assessable_too_short"}


def test_a_candle_file_that_ends_before_the_trade_gives_grade_c_not_stale_context():
    early = MemorySource(
        [b for b in make_bars(flat) if b.time < ENTRY_UTC - timedelta(hours=5)], CONTEXT.market
    )
    result = evaluate([trade()], early)
    assert result.trades[0].grade == "C"
    assert "candles missing before entry" in result.trades[0].grade_notes
    assert rules_of(result) == []
    assert evaluate([trade()], shared(flat)).trades[0].grade == "B"


def test_c05_compares_the_new_york_hour_across_the_us_clock_change():
    """The US changes its clocks on 8 March 2026. Spreads are high in the New York hour 10:00 on
    every day; on 10 March that hour is 14:00 UTC, before the change it was 15:00 UTC. A
    UTC-hour history would mix quiet days into the percentile and flag this entry."""
    from zoneinfo import ZoneInfo

    new_york, utc = ZoneInfo("America/New_York"), ZoneInfo("UTC")

    def high_in_new_york_ten(bar):
        local = bar.time.replace(tzinfo=utc).astimezone(new_york)
        return replace(bar, spread=0.9) if local.hour == 10 else bar

    entry = datetime(2026, 3, 10, 14, 0)  # 10:00 New York (summer time), 16:00 on the report clock
    minutes = (entry + timedelta(hours=2) - datetime(2026, 3, 2, 9, 0)) / MIN
    source = custom(flat, edit=high_in_new_york_ten, last=datetime(2026, 3, 11))
    result = evaluate([trade(open=minutes, close=minutes + 60)], source)
    assert "C05" not in rules_of(result) and ("C05", "insufficient_evidence") not in statuses_of(
        result
    )
    quiet = custom(flat, edit=lambda b: b, last=datetime(2026, 3, 11))
    spiked = custom(
        flat,
        edit=lambda b: replace(b, spread=0.9) if b.time == entry else b,
        last=datetime(2026, 3, 11),
    )
    assert "C05" not in rules_of(evaluate([trade(open=minutes, close=minutes + 60)], quiet))
    assert "C05" in rules_of(evaluate([trade(open=minutes, close=minutes + 60)], spiked))


# --- coverage and the schedule: closed market is normal, an ended source is missing data --------


def minutes_from_entry(when: datetime) -> float:
    return (when - ENTRY_UTC) / MIN


def grade_at(when: datetime, drop=None, last=LAST) -> str:
    """The context grade of a 60-minute trade entered at ``when`` (UTC). ``drop`` removes bars."""
    bars = [b for b in make_bars(flat, last=last) if not (drop and drop(b.time))]
    open_ = minutes_from_entry(when)
    result = evaluate([trade(open=open_, close=open_ + 60)], MemorySource(bars, CONTEXT.market))
    return result.trades[0].grade


def test_the_daily_reopen_is_a_closure_not_missing_data():
    assert grade_at(datetime(2026, 3, 2, 23, 0, 30)) == "B"  # last bar 61 minutes earlier


def test_the_first_entry_after_the_weekend_is_a_closure_not_missing_data():
    assert grade_at(datetime(2026, 3, 1, 23, 0, 30), last=datetime(2026, 3, 3)) == "B"


def test_a_holiday_gap_with_bars_back_by_the_entry_minute_is_a_closure():
    def holiday(t):
        return datetime(2026, 3, 2, 8, 0) <= t < datetime(2026, 3, 3, 3, 0)

    assert grade_at(datetime(2026, 3, 3, 3, 0, 30), drop=holiday) == "B"


def test_a_source_that_ends_before_the_entry_gives_grade_c():
    ends = ENTRY_UTC - timedelta(minutes=20)
    assert grade_at(ENTRY_UTC, last=ends) == "C"
    assert grade_at(ENTRY_UTC, last=ENTRY_UTC + timedelta(hours=1)) == "B"


def test_a_hole_in_open_hours_counts_only_when_it_is_right_before_the_entry():
    def hole(start, end):
        return lambda t: (
            ENTRY_UTC + timedelta(minutes=start) <= t < ENTRY_UTC + timedelta(minutes=end)
        )

    # 20 minutes missing, but bars are back well before the entry: fine
    assert grade_at(ENTRY_UTC, drop=hole(-40, -20)) == "B"
    # the last closed bar is 20 trading minutes old and the entry minute has no bar: missing
    assert grade_at(ENTRY_UTC, drop=hole(-20, 1)) == "C"
    # up to max_bar_age_minutes (5) is fine, one beyond is not
    assert CONTEXT.context["max_bar_age_minutes"] == 5
    assert grade_at(ENTRY_UTC, drop=hole(-5, 1)) == "B"
    assert grade_at(ENTRY_UTC, drop=hole(-7, 1)) == "C"


def test_the_trading_schedule_in_new_york_time():
    from app.trader.market.schedule import trading_minutes

    m = CONTEXT.market
    assert trading_minutes(datetime(2026, 3, 2, 21, 59), datetime(2026, 3, 2, 23, 1), m) == 2
    assert trading_minutes(datetime(2026, 2, 27, 21, 59), datetime(2026, 3, 1, 23, 1), m) == 2
    assert trading_minutes(datetime(2026, 3, 2, 0, 0), datetime(2026, 3, 3, 0, 0), m) == 23 * 60
    # in summer (US clocks changed on 8 March) the break is 21:00-22:00 UTC
    assert trading_minutes(datetime(2026, 7, 1, 20, 59), datetime(2026, 7, 1, 22, 1), m) == 2
    assert trading_minutes(datetime(2026, 7, 3, 20, 59), datetime(2026, 7, 5, 22, 1), m) == 2


def covered(last: datetime) -> MemorySource:
    return MemorySource([b for b in make_bars(flat, last=last)], CONTEXT.market)


def test_the_source_exposes_where_its_data_ends():
    source = covered(datetime(2026, 3, 2, 12, 0))
    assert source.coverage_end == datetime(2026, 3, 2, 11, 59) + MIN
    assert source.coverage_start == min(
        b.time for b in make_bars(flat, last=datetime(2026, 3, 2, 12, 0))
    )
    assert source.covers(ENTRY_UTC, ENTRY_UTC + timedelta(hours=1))
    assert not source.covers(ENTRY_UTC, datetime(2026, 3, 2, 12, 1))
    assert MemorySource([], CONTEXT.market).coverage_end is None


def a01_over(source, **kwargs):
    values = {"entry": 3000.0, "sl": 2999.0, "tp": 3003.0, "pnl": 1.0, "close": 30}
    return evaluate([T(open=0, **(values | kwargs))], source)


def test_an_a01_window_cut_by_the_end_of_the_data_is_no_candles_not_not_reached():
    cut = a01_over(covered(ENTRY_UTC + timedelta(minutes=45)))  # window runs to +90
    assert ("A01", "not_assessable_no_candles") in statuses_of(cut)
    assert notes_of(cut, "A01") == []
    full = a01_over(shared(flat))
    assert not [s for _, s in statuses_of(full) if s == "not_assessable_no_candles"]


def test_an_a01_window_crossing_the_weekend_is_a_real_answer_when_monday_is_covered():
    friday = datetime(2026, 3, 6, 21, 10)  # exit 21:40, window to 22:40: the break and the weekend
    source = covered(datetime(2026, 3, 9))
    result = evaluate(
        [T(open=minutes_from_entry(friday), close=minutes_from_entry(friday) + 30, entry=3000.0,
           sl=2999.0, tp=3003.0, pnl=1.0)], source)  # fmt: skip
    assert notes_of(result, "A01") == []
    assert not [s for _, s in statuses_of(result) if s == "not_assessable_no_candles"]
    # the same trade over a source that ends at the exit is cut, not a "no"
    cut = evaluate(
        [T(open=minutes_from_entry(friday), close=minutes_from_entry(friday) + 30, entry=3000.0,
           sl=2999.0, tp=3003.0, pnl=1.0)], covered(datetime(2026, 3, 6, 21, 50)))  # fmt: skip
    assert ("A01", "not_assessable_no_candles") in statuses_of(cut)


def test_an_a02_path_cut_by_the_end_of_the_data_is_no_candles_unless_it_already_triggered():
    losing = {"close": 30, "pnl": -0.5, "entry": 3000.0, "sl": 2999.0, "tp": None}
    cut = evaluate([T(open=0, **losing)], covered(ENTRY_UTC + timedelta(minutes=20)))
    assert ("A02", "not_assessable_no_candles") in statuses_of(cut)
    assert cut.trades[0].outcome_path == {"status": "not_assessable_no_candles"}
    assert notes_of(cut, "A02") == []

    def peak(t):  # up 1.5 in the first 10 minutes, then back
        m = rel(t)
        return 3000.0 + 0.15 * m if m <= 10 else 3001.5 - 0.1 * (m - 10)

    up_first = evaluate([T(open=0, **losing)], custom(peak, last=ENTRY_UTC + timedelta(minutes=20)))
    assert notes_of(up_first, "A02") and ("A02", "not_assessable_no_candles") not in statuses_of(
        up_first
    )
    whole = evaluate([T(open=0, **losing)], shared(flat))
    assert not [s for _, s in statuses_of(whole) if s.endswith("no_candles")]
    assert whole.trades[0].outcome_path["status"] == "ok"


def test_the_price_badge_says_no_candles_past_the_end_and_no_bar_inside_the_data():
    beyond = evaluate([trade()], covered(ENTRY_UTC - timedelta(hours=2)))
    assert beyond.trades[0].price_badge == "no_candles"
    assert ("C05", "not_assessable_no_candles") in statuses_of(beyond)

    def gap(t):
        return ENTRY_UTC <= t < ENTRY_UTC + 10 * MIN

    bars = [b for b in make_bars(flat) if not gap(b.time)]
    inside = evaluate([trade()], MemorySource(bars, CONTEXT.market))
    assert inside.trades[0].price_badge == "no_bar"
