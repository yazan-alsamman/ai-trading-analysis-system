"""Point-in-time features on synthetic bars with known answers (no private data)."""

from datetime import datetime, timedelta

import numpy as np
import pytest

from app.context.frames import Frames
from app.context.indicators import trend
from app.market.candles import Bar, MemorySource
from ml.features import compute
from ml.features.spec import DIRECTION, HORIZON, feature_defs, levels, lookback_minutes
from tests.ml_support import (
    CONFIG,
    EPOCH,
    calendar_index,
    feature_context,
    flat_table,
    minutes,
    open_minutes,
    walk_edits,
    walk_table,
)

# Sun 2023-01-15 18:00 NY to Fri 2023-03-31: ten weeks, with the Athens (server clock) change
# on 2023-03-26 and the New York one on 2023-03-12 inside it
TIMES = open_minutes(datetime(2023, 1, 15, 23), datetime(2023, 3, 31, 21))
EDITS = walk_edits(TIMES)
TABLE = walk_table(TIMES, EDITS)
CONTEXT = feature_context(TABLE)
LATE = minutes(datetime(2023, 3, 30, 13, 5))  # Thursday: 200 closed bars of every timeframe exist


def frames():
    bars = [
        Bar(EPOCH + timedelta(minutes=int(m)), e["o"], e["h"], e["l"], e["c"], 10, 2500, 0.1)
        for m, e in EDITS.items()
    ]
    return Frames(MemorySource(bars, CONFIG.market), "Europe/Athens", CONFIG.context)


# --- rule C01 exactly -------------------------------------------------------------------------
@pytest.mark.parametrize("horizon", ["H-short", "H-intraday"])
def test_trend_features_equal_the_production_trend_of_rule_c01(horizon):
    fr = frames()
    rng = np.random.default_rng(1)
    t = LATE + 5 * rng.integers(0, 600, 14)  # several entries over two days, incl. DST-free ones
    base = compute.base_features(CONTEXT, t, horizon)
    for k, tf in enumerate(levels(CONFIG, horizon)):
        for i, moment in enumerate(t):
            when = EPOCH + timedelta(minutes=int(moment))
            expected = trend(
                fr.closed_bars(tf, when, CONFIG.context["warmup_bars"]), CONFIG.context
            )
            state = {"up": 1.0, "down": -1.0, "neutral": 0.0}[expected.state]
            got = (
                base[f"tf{k}_ema_dist"][i],
                base[f"tf{k}_ema_slope"][i],
                base[f"tf{k}_trend_state"][i],
            )
            assert got[0] == pytest.approx(expected.distance, rel=1e-12, abs=1e-12), (tf, when)
            assert got[1] == pytest.approx(expected.slope, rel=1e-12, abs=1e-12), (tf, when)
            assert got[2] == state, (tf, when)
            close = fr.closed_bars(tf, when, 1)[0].close
            closed = CONTEXT.pair(tf)[0].closed_count(np.array([moment]))
            raw = compute.level_features(CONTEXT, tf, k, closed)["_atr_pct"]
            assert raw[0] == pytest.approx(expected.atr / close * 100, rel=1e-12)


def test_bars_of_every_timeframe_equal_the_production_bars_across_the_server_clock_change():
    fr = frames()
    for tf in ("M5", "M15", "H1", "H4"):
        full, ok = CONTEXT.pair(tf)
        inside = (full.start >= TIMES[0]) & (full.end <= TIMES[-1] + 1)  # the grid has padding
        assert not full.defect[inside].any()
        for moment in (
            minutes(datetime(2023, 3, 24, 20, 0)),  # before the Athens change
            minutes(datetime(2023, 3, 27, 9, 0)),  # after it
            minutes(datetime(2023, 3, 30, 13, 5)),
        ):
            when = EPOCH + timedelta(minutes=moment)
            closed = fr.closed_bars(tf, when, 6)
            n = ok.closed_count(np.array([moment]))[0]
            for j, bar in enumerate(closed):
                i = n - len(closed) + j
                assert (ok.open[i], ok.high[i], ok.low[i], ok.close[i]) == pytest.approx(
                    (bar.open, bar.high, bar.low, bar.close)
                ), (tf, when, j)
                assert ok.end[i] <= moment


def test_h4_bars_start_on_the_server_clock_not_on_utc():
    _, ok = CONTEXT.pair("H4")
    for moment in (minutes(datetime(2023, 2, 7, 12)), minutes(datetime(2023, 3, 30, 12))):
        i = ok.closed_count(np.array([moment]))[0] - 1
        offset = 120 if moment < minutes(datetime(2023, 3, 26, 1)) else 180  # Athens +2 / +3
        assert (ok.end[i] + offset) % 240 == 0 and ok.end[i] <= moment


# --- direction signing -------------------------------------------------------------------------
def test_directional_features_of_long_and_short_are_exact_negatives_and_the_rest_equal():
    t = LATE + np.arange(0, 3000, 7)
    for horizon in CONFIG.horizons:
        base = compute.base_features(CONTEXT, t, horizon)
        long_, short = (compute.signed(base, d, horizon, CONFIG) for d in (1, -1))
        for d in feature_defs(CONFIG):
            if d.name == HORIZON:
                continue
            a, b = long_[d.name], short[d.name]
            assert np.array_equal(a, -b if d.directional else b, equal_nan=True), d.name
        assert (long_[DIRECTION] == 1).all() and (short[DIRECTION] == -1).all()
    assert sum(d.directional for d in feature_defs(CONFIG)) > 20


# --- gaps -------------------------------------------------------------------------------------
def gap_context(drop_from: int, drop_to: int):
    keep = TIMES[(TIMES < drop_from) | (TIMES >= drop_to)]
    return feature_context(walk_table(keep, EDITS))


def test_a_gap_beyond_the_last_bars_is_skipped_not_nan():
    t = np.array([LATE])
    drop = LATE - 60 * 30  # a 90 minute hole, 30 hours before the entry
    base = compute.base_features(gap_context(drop, drop + 90), t, "H-short")
    ok = compute.base_features(CONTEXT, t, "H-short")
    assert not np.isnan(ok["tf0_ema_dist"]).any()
    # tf0 = M5: the hole is 360 bars back: outside the look-back, so the value is the same
    assert base["tf0_ema_dist"][0] == pytest.approx(ok["tf0_ema_dist"][0], rel=0.01)
    # tf2 = H1: the hole is 30 bars back, 2 of the 150 expected bars (under 5 %): skipped, no NaN
    for name in ("tf2_ema_dist", "tf2_trend_state", "tf2_ret_1", "tf2_range_pos_60"):
        assert not np.isnan(base[name]).any(), name
    assert not np.isnan(base["session"]).any() and not np.isnan(base["dow_ny"]).any()


def test_more_than_five_percent_of_the_look_back_missing_makes_the_feature_nan():
    t = np.array([LATE])
    # a 90 minute hole ending 24 M5 bars back (outside the last 20): 18 of the 42 bars of the
    # ATR look-back and of the 150 of the EMA are absent: far over 5 %
    base = compute.base_features(gap_context(LATE - 210, LATE - 120), t, "H-short")
    for name in ("tf0_ema_dist", "tf0_atr_pctile", "tf0_ret_1", "tf0_ext_sma"):
        assert np.isnan(base[name]).all(), name
    # the 20-bar windows lie after the hole: not affected
    for name in ("tf0_range_pos_20", "tf0_consec_candles"):
        assert not np.isnan(base[name]).any(), name
    # a small hole (10 minutes = at most 3 bars of 150, 42) far back is skipped
    first = (LATE - 150) // 5 * 5
    base = compute.base_features(gap_context(first, first + 10), t, "H-short")
    assert not np.isnan(base["tf0_ema_dist"]).any() and not np.isnan(base["tf0_ret_1"]).any()


def test_a_hole_among_the_last_twenty_bars_makes_the_level_nan():
    t = np.array([LATE])
    # 6 to 18 M5 bars back: inside the last 20, so "now" is not known
    base = compute.base_features(gap_context(LATE - 90, LATE - 30), t, "H-short")
    for name in (
        "tf0_ema_dist", "tf0_ret_1", "tf0_range_pos_20", "tf0_range_pos_60", "tf0_ext_sma",
        "tf0_consec_candles", "tf0_atr_pctile", "tf0_atr_ratio",
    ):  # fmt: skip
        assert np.isnan(base[name]).all(), name
    # H1: the closed 11:00 bar is mostly missing (a defective bar among the last 20): NaN as well
    assert np.isnan(base["tf2_ema_dist"]).all()


def test_warm_up_is_nan_not_filled():
    early = minutes(datetime(2023, 1, 18, 13, 0))
    base = compute.base_features(CONTEXT, np.array([early]), "H-intraday")
    assert np.isnan(base["tf2_ema_dist"]).all() and np.isnan(base["tf2_atr_pctile"]).all()
    assert not np.isnan(base["dow_ny"]).any()


# --- consecutive candles, sessions, week, calendar ------------------------------------------
def test_consecutive_candles_count_a_signed_run_capped():
    times = open_minutes(datetime(2023, 3, 6, 5), datetime(2023, 3, 8, 12))
    edits, price = {}, 1900.0
    for i, m in enumerate(times):  # up candles, with a down candle every 50 bars
        direction = -1 if i % 50 == 49 else 1
        close = price + direction * 0.3
        edits[int(m)] = {"o": price, "c": close, "h": max(price, close) + 0.1,
                         "l": min(price, close) - 0.1}  # fmt: skip
        price = close
    ctx = feature_context(flat_table(times, edits=edits))
    # the entry after bar j sees bar j as the last closed one: a down candle at j % 50 == 49,
    # otherwise j % 50 + 1 up candles since the last down candle, capped at 20
    js = [410, 430, 449, 450]
    t = np.array([int(times[j]) + 1 for j in js])
    got = compute.base_features(ctx, t, "H-scalp")["tf0_consec_candles"]
    assert got.tolist() == [11.0, 20.0, -1.0, 1.0]


def test_sessions_follow_their_own_zones_and_daylight_saving():
    ctx = CONTEXT
    names = {"off": 0, "asia": 1, "london": 2, "new_york": 3}

    def session(moment: datetime) -> tuple[float, float]:
        out = compute.base_features(ctx, np.array([minutes(moment)]), "H-scalp")
        return out["session"][0], out["min_since_session_open"][0]

    # winter: Tokyo 09:00 = 00:00 UTC, London 08:00 = 08:00 UTC, New York 08:00 = 13:00 UTC
    assert session(datetime(2023, 2, 7, 0, 30)) == (names["asia"], 30)
    assert session(datetime(2023, 2, 7, 8, 15)) == (names["london"], 15)
    assert session(datetime(2023, 2, 7, 13, 0)) == (names["new_york"], 0)
    # summer (after both changes): London 08:00 BST = 07:00 UTC, New York 08:00 EDT = 12:00 UTC
    assert session(datetime(2023, 3, 30, 7, 0)) == (names["london"], 0)
    assert session(datetime(2023, 3, 30, 12, 45)) == (names["new_york"], 45)
    # New York ends 17:00 NY = 22:00 UTC (winter): the break and the reopening hours are "off"
    off = compute.base_features(ctx, np.array([minutes(datetime(2023, 2, 7, 23, 30))]), "H-scalp")
    assert off["session"][0] == 0 and np.isnan(off["min_since_session_open"][0])


def test_session_range_is_over_bars_before_t_against_the_previous_days_median():
    t = minutes(datetime(2023, 3, 30, 12, 45))  # 45 minutes into New York
    ctx = CONTEXT
    sess_open = minutes(datetime(2023, 3, 30, 12, 0))
    i0 = sess_open - ctx.s.base
    ti = t - ctx.s.base
    so_far = ctx.s.hi[i0:ti].max() - ctx.s.lo[i0:ti].min()  # bars opening before t only
    daily = []
    day = datetime(2023, 3, 30)
    while len(daily) < 20:
        day -= timedelta(days=1)
        if day.weekday() >= 5:
            continue
        start = minutes(day.replace(hour=12 if day >= datetime(2023, 3, 13) else 13))
        a = start - ctx.s.base
        daily.append(ctx.s.hi[a : a + 540].max() - ctx.s.lo[a : a + 540].min())
    got = compute.base_features(ctx, np.array([t]), "H-scalp")["session_range_ratio"][0]
    assert got == pytest.approx(so_far / np.median(daily), rel=1e-12)
    # a bar that opens AT t is not part of it: changing it moves nothing
    edits = dict(EDITS)
    edits[int(t)] = {**edits[int(t)], "h": 2500.0, "l": 1000.0}
    other = feature_context(walk_table(TIMES, edits))
    assert compute.base_features(other, np.array([t]), "H-scalp")["session_range_ratio"][0] == got


def test_minutes_since_the_weekly_open_count_trading_minutes():
    monday = minutes(datetime(2023, 3, 27, 0, 0))  # 6 h after Sunday 18:00 NY (22:00 UTC, EDT)
    out = compute.base_features(CONTEXT, np.array([monday]), "H-scalp")
    assert out["min_since_week_open"][0] == 120  # Sunday 22:00 UTC -> Monday 00:00 UTC
    tue = minutes(datetime(2023, 3, 28, 12, 0))  # 38 h later, with one daily break (1 h) between
    out = compute.base_features(CONTEXT, np.array([tue]), "H-scalp")
    assert out["min_since_week_open"][0] == 38 * 60 - 60


def test_day_of_week_is_new_york():
    sun = minutes(datetime(2023, 3, 26, 23, 0))  # Sunday 19:00 NY
    mon_utc_tue_ny = minutes(datetime(2023, 3, 28, 3, 0))  # Monday 23:00 NY (EDT)
    out = compute.base_features(CONTEXT, np.array([sun, mon_utc_tue_ny]), "H-scalp")
    assert out["dow_ny"].tolist() == [6.0, 0.0]


# --- the calendar: known_at(t), including the reschedules ----------------------------------------
def test_calendar_index_equals_known_at_around_every_change():
    index = calendar_index()
    cal = index.calendar
    changed = [e for e in cal.entries if e.status != "scheduled"]
    assert len(changed) > 10
    moments = []
    from app.news.calendar import _notice_instant

    for e in changed:
        points = list(e.originals) + ([e.event.time_utc] if e.event else [])
        notice = _notice_instant(e, 0)
        if notice:
            points.append(notice)
        for p in points:
            moments += [p - timedelta(minutes=1), p, p + timedelta(minutes=1)]
    for moment in moments:
        known = cal.known_at(moment)
        for importance in ("High", "Medium"):
            expected = sorted({int((e.time_utc - EPOCH).total_seconds() // 60)
                               for e in known if e.importance == importance})  # fmt: skip
            assert index.events_at(moment, importance).tolist() == expected, (moment, importance)


def test_features_follow_the_schedule_known_at_t_around_a_2025_reschedule():
    index = calendar_index()
    from app.news.calendar import _notice_instant

    rows = [
        e for e in index.calendar.entries
        if e.status == "rescheduled" and e.event is not None and e.event.time_utc.year == 2025
        and e.notice is not None and e.originals and e.importance in ("High", "Medium")
    ]  # fmt: skip
    assert rows, "the calendar has a rescheduled 2025 event with a notice date"
    differs = []
    for e in rows[:5]:
        notice = _notice_instant(e, 0)
        name = "high" if e.importance == "High" else "medium"
        before, after = notice - timedelta(hours=1), notice + timedelta(hours=1)
        for moment in (before, after):
            t = int((moment - EPOCH).total_seconds() // 60)
            got = index.query(np.array([t]))
            known = [x for x in index.calendar.known_at(moment) if x.importance == e.importance]
            times = sorted(int((x.time_utc - EPOCH).total_seconds() // 60) for x in known)
            nxt = [x - t for x in times if x >= t]
            prev = [t - x for x in times if x < t]
            cap = CONFIG.features["calendar_cap_minutes"]
            assert got[f"min_to_{name}_event"][0] == min(nxt[0] if nxt else cap, cap)
            assert got[f"min_since_{name}_event"][0] == min(prev[-1] if prev else cap, cap)
        differs.append(
            {x.time_utc for x in index.calendar.known_at(before)}
            != {x.time_utc for x in index.calendar.known_at(after)}
        )
    assert any(differs), "the schedule known at t changes at a notice date"


# --- look-backs and the embargo ------------------------------------------------------------------
def test_every_feature_has_a_look_back_and_the_embargo_does_not_depend_on_it():
    from ml.features import spec

    for h in CONFIG.horizons:
        for d in feature_defs(CONFIG):
            assert lookback_minutes(d, h, CONFIG) >= 0
    assert CONFIG.features["trading_hours_per_week"] == 115
    # the embargo is label window + a trading week, whatever the features read: splits are forward
    assert CONFIG.embargo == timedelta(hours=124)
    assert spec.longest_lookback_minutes(CONFIG) > 250 * 23 * 60  # the regime window
    pad = timedelta(days=CONFIG.features["lookback_pad_days"])
    need = spec.calendar_hours(spec.longest_lookback_minutes(CONFIG), CONFIG)
    assert pad >= timedelta(hours=need)  # bars are read far enough before a period
