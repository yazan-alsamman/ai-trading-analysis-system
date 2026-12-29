"""Strictly-causal NY-clock incremental state & 22f/36f/44f feature engine for GOLD APEX v5.06.

100% self-contained inside ``ai-service`` (zero imports from research repos, zero lookahead).
Every clock transition (EU/US DST, 18:00->17:00 NY session day, US early-close holidays) and
every incremental indicator (M1 ATR14, M5 RSI14, M15 Squeeze/Box/MACD/RSI2/RSI14, H1 ATR24/
EMA20/EMA50/Squeeze/Box, H4 EMA20/EMA50/Donchian18, D1 ATR14/EMA20/5d/10d/20d, asymmetric
down/up vol, morning VWAP persistence & efficiency, 7-FX + Silver + 3 synthetic cross-assets)
mirrors ``GOLD_APEX_v5_06_LIVE_EA.mq5`` bar-for-bar.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np

DEFAULT_MT5_SERVER_TZ = "Europe/Athens"


def _eu_dst_offset_from_server(srv_s: int) -> int:
    """Pure-Python fallback for Europe/Athens (+2h EET winter, +3h EEST summer) matching MQL5."""
    dt = datetime.fromtimestamp(int(srv_s), tz=UTC)
    if dt.month < 3 or dt.month > 10:
        return 7200
    if 3 < dt.month < 10:
        return 10800
    w_end = datetime(dt.year, dt.month, 31, tzinfo=UTC).weekday()
    last_sun = 31 - ((w_end + 1) % 7)
    if dt.month == 3:
        return 10800 if (dt.day > last_sun or (dt.day == last_sun and dt.hour >= 3)) else 7200
    return 10800 if (dt.day < last_sun or (dt.day == last_sun and dt.hour < 4)) else 7200


def _eu_dst_offset_from_utc(utc_s: int) -> int:
    """Pure-Python Europe/Athens offset given true UTC seconds (switches 01:00 UTC last Sun)."""
    dt = datetime.fromtimestamp(int(utc_s), tz=UTC)
    if dt.month < 3 or dt.month > 10:
        return 7200
    if 3 < dt.month < 10:
        return 10800
    w_end = datetime(dt.year, dt.month, 31, tzinfo=UTC).weekday()
    last_sun = 31 - ((w_end + 1) % 7)
    if dt.month == 3:
        return 10800 if (dt.day > last_sun or (dt.day == last_sun and dt.hour >= 1)) else 7200
    return 10800 if (dt.day < last_sun or (dt.day == last_sun and dt.hour < 1)) else 7200


def mt5_server_to_utc(srv_s: int, tz_name: str = DEFAULT_MT5_SERVER_TZ) -> int:
    """Convert an MT5 broker server epoch timestamp (FxPro = Europe/Athens) into true Unix UTC.

    MT5 encodes broker wall-clock timestamps as UTC-epoch integers (e.g. ``10:00`` Athens winter
    is returned as ``10:00Z``). Calling this in one central place eliminates EET/EEST (+2/+3h)
    session drift, deal-lookup misses, and signal/trade correlation offsets.
    """
    ts = int(srv_s)
    if not tz_name or tz_name.upper() in ("UTC", "GMT", "ETC/UTC"):
        return ts
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ts - _eu_dst_offset_from_server(ts)
    naive = datetime.fromtimestamp(ts, tz=UTC).replace(tzinfo=None)
    return int(naive.replace(tzinfo=tz).timestamp())


def utc_to_mt5_server(utc_s: int, tz_name: str = DEFAULT_MT5_SERVER_TZ) -> int:
    """Convert true Unix UTC seconds into MT5 broker server epoch seconds (for history queries)."""
    ts = int(utc_s)
    if not tz_name or tz_name.upper() in ("UTC", "GMT", "ETC/UTC"):
        return ts
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ts + _eu_dst_offset_from_utc(ts)
    local = datetime.fromtimestamp(ts, tz=UTC).astimezone(tz)
    return int(local.replace(tzinfo=UTC).timestamp())


@dataclass(frozen=True)
class M1Bar:
    utc_s: int
    open: float
    high: float
    low: float
    close: float
    tick_volume: float = 1.0
    spread_pts: float = 20.0


@dataclass(frozen=True)
class NyClock:
    utc_s: int
    ny_day_key: int
    ny_mod: int
    ny_mins: int
    utc_hr: int
    py_dow: int
    ny_year: int
    ny_mon: int
    ny_day: int
    is_early_close_holiday: bool


def _nth_sunday_day(year: int, month: int, nth: int) -> int:
    # Python weekday(): Mon=0..Sun=6 -> Sunday=6
    w = datetime(year, month, 1, tzinfo=UTC).weekday()
    first_sun = 1 + ((6 - w) % 7)
    return first_sun + 7 * (nth - 1)


def is_us_dst(utc_s: int) -> bool:
    dt = datetime.fromtimestamp(int(utc_s), tz=UTC)
    if dt.month < 3 or dt.month > 11:
        return False
    if 3 < dt.month < 11:
        return True
    if dt.month == 3:
        s2 = _nth_sunday_day(dt.year, 3, 2)
        return dt.day > s2 or (dt.day == s2 and dt.hour >= 7)
    s1 = _nth_sunday_day(dt.year, 11, 1)
    return dt.day < s1 or (dt.day == s1 and dt.hour < 6)


def _is_good_friday_or_day_before(year: int, mon: int, day: int) -> bool:
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    e_mon = (h + el - 7 * m + 114) // 31
    e_day = ((h + el - 7 * m + 114) % 31) + 1
    easter_ord = datetime(year, e_mon, e_day, tzinfo=UTC).toordinal()
    cur_ord = datetime(year, mon, day, tzinfo=UTC).toordinal()
    diff_d = easter_ord - cur_ord
    return diff_d in (2, 3)


def is_us_early_close_holiday(year: int, mon: int, day: int, py_dow: int) -> bool:
    if (
        (mon == 12 and day in (24, 25, 31))
        or (mon == 7 and day in (3, 4))
        or (mon == 6 and day == 19)
    ):
        return True
    if py_dow == 0:
        if mon == 1 and 15 <= day <= 21:
            return True
        if mon == 2 and 15 <= day <= 21:
            return True
        if mon == 5 and day >= 25:
            return True
        if mon == 9 and day <= 7:
            return True
    if mon == 11 and 22 <= day <= 29 and py_dow in (3, 4):
        return True
    return _is_good_friday_or_day_before(year, mon, day)


def utc_to_ny_clock(utc_s: int) -> NyClock:
    """Convert Unix UTC seconds into exact NY trading-day clock (18:00->17:00 NY)."""
    ts = int(utc_s)
    du = datetime.fromtimestamp(ts, tz=UTC)
    ny_off = -14400 if is_us_dst(ts) else -18000
    dny = datetime.fromtimestamp(ts + ny_off, tz=UTC)
    ny_mod = dny.hour * 60 + dny.minute
    ny_mins = (ny_mod - 18 * 60 + 1440) % 1440
    dsh = datetime.fromtimestamp(ts + ny_off + 21600, tz=UTC)
    ny_day_key = dsh.year * 10000 + dsh.month * 100 + dsh.day
    py_dow = dsh.weekday()  # Mon=0..Sun=6
    hol = is_us_early_close_holiday(dsh.year, dsh.month, dsh.day, py_dow)
    return NyClock(
        utc_s=ts,
        ny_day_key=ny_day_key,
        ny_mod=ny_mod,
        ny_mins=ny_mins,
        utc_hr=du.hour,
        py_dow=py_dow,
        ny_year=dsh.year,
        ny_mon=dsh.month,
        ny_day=dsh.day,
        is_early_close_holiday=hol,
    )


@dataclass
class CrossAssetSnapshot:
    ok_core: bool = False
    gold_int_r1d: float = float("nan")
    gold_int_r5d: float = float("nan")
    iscore: float = float("nan")
    gsr_r1d: float = float("nan")
    xag15: float = float("nan")
    xag60: float = float("nan")
    usd60: float = float("nan")
    usd6_15: float = float("nan")
    aud60: float = float("nan")
    gbp60: float = float("nan")
    ejpy60: float = float("nan")
    gjpy60: float = float("nan")
    gsr60: float = float("nan")
    rates60: float = float("nan")
    rates_br60: float = float("nan")
    safehaven60: float = float("nan")


@dataclass
class CrossDailyStats:
    dvol: float
    r1d: float
    r5d: float
    last_close: float = float("nan")
    prev_close: float = float("nan")


def compute_asset_daily_stats(d1_bars: list[tuple[float, float, float]]) -> CrossDailyStats | None:
    """Compute causal 14-day range/close vol EMA and 1d/5d vol-normalized returns from D1 bars.

    Each element in ``d1_bars`` is ``(high, low, close)`` strictly prior to current day.
    """
    if len(d1_bars) < 25:
        return None
    vol_ema = 0.0
    has_vol = False
    for h, low, c in d1_bars:
        if c <= 0.0:
            continue
        dr = (h - low) / c
        if dr > 1e-6:
            vol_ema = (vol_ema + (dr - vol_ema) / 14.0) if has_vol else dr
            has_vol = True
    if not has_vol or vol_ema <= 1e-6:
        return None
    c1, c2, c6 = d1_bars[-1][2], d1_bars[-2][2], d1_bars[-6][2]
    if c1 <= 0.0 or c2 <= 0.0 or c6 <= 0.0:
        return None
    return CrossDailyStats(
        dvol=vol_ema,
        r1d=((c1 / c2) - 1.0) / vol_ema,
        r5d=((c1 / c6) - 1.0) / vol_ema,
        last_close=c1,
        prev_close=c2,
    )


def build_cross_snapshot_from_prices(
    *,
    gold_px: tuple[float, float, float],  # (c0, c15, c60)
    daily_stats: dict[str, CrossDailyStats],
    m1_prices: dict[str, tuple[float, float, float]],  # sym -> (p0, p15, p60)
    synth_dvols: dict[str, float] | None = None,
    gsr_r1d: float = float("nan"),
) -> CrossAssetSnapshot:
    """Build exact ``LiveCrossSnap`` equivalent from strictly backward cross-asset closes."""
    sn = CrossAssetSnapshot()
    req_core = ("XAUUSD", "XAGUSD", "EURUSD", "USDJPY", "USDCAD", "USDCHF")
    if not all(k in daily_stats for k in req_core):
        return sn

    g_st = daily_stats["XAUUSD"]
    e_st = daily_stats["EURUSD"]
    j_st = daily_stats["USDJPY"]
    c_st = daily_stats["USDCAD"]
    f_st = daily_stats["USDCHF"]

    usd1 = -0.68 * e_st.r1d + 0.16 * j_st.r1d + 0.11 * c_st.r1d + 0.05 * f_st.r1d
    usd5 = -0.68 * e_st.r5d + 0.16 * j_st.r5d + 0.11 * c_st.r5d + 0.05 * f_st.r5d
    sn.gold_int_r1d = g_st.r1d + usd1
    sn.gold_int_r5d = g_st.r5d + usd5
    sn.iscore = 0.5 * sn.gold_int_r1d + 0.25 * sn.gold_int_r5d
    if math.isfinite(gsr_r1d):
        sn.gsr_r1d = gsr_r1d
    else:
        xag_st = daily_stats["XAGUSD"]
        if (
            math.isfinite(g_st.last_close)
            and math.isfinite(g_st.prev_close)
            and math.isfinite(xag_st.last_close)
            and math.isfinite(xag_st.prev_close)
            and xag_st.last_close > 0.0
            and xag_st.prev_close > 0.0
            and g_st.prev_close > 0.0
        ):
            gsr_dv = (synth_dvols or {}).get("GSR", math.hypot(g_st.dvol, xag_st.dvol))
            if gsr_dv > 1e-6:
                r1 = (g_st.last_close / xag_st.last_close) / (g_st.prev_close / xag_st.prev_close)
                sn.gsr_r1d = (r1 - 1.0) / gsr_dv

    def _ret(sym: str, lag_idx: int) -> float:
        st = daily_stats.get(sym)
        px = m1_prices.get(sym)
        if st is None or px is None or st.dvol <= 1e-6:
            return float("nan")
        p0, p_lag = px[0], px[lag_idx]
        if p0 <= 0.0 or p_lag <= 0.0:
            return float("nan")
        return ((p0 / p_lag) - 1.0) / st.dvol

    rx60 = _ret("XAGUSD", 2)
    re60 = _ret("EURUSD", 2)
    rj60 = _ret("USDJPY", 2)
    rc60 = _ret("USDCAD", 2)
    rf60 = _ret("USDCHF", 2)

    if all(math.isfinite(v) for v in (rx60, re60, rj60, rc60, rf60)):
        sn.xag60 = rx60
        sn.usd60 = -0.68 * re60 + 0.16 * rj60 + 0.11 * rc60 + 0.05 * rf60
        sn.ok_core = True

        sdv = synth_dvols or {}
        e0, _, e60 = m1_prices["EURUSD"]
        j0, _, j60 = m1_prices["USDJPY"]
        x0, _, x60 = m1_prices["XAGUSD"]
        ej_dv = sdv.get("EURJPY", math.hypot(e_st.dvol, j_st.dvol))
        if ej_dv > 1e-6 and e60 * j60 > 0.0:
            sn.ejpy60 = (((e0 * j0) / (e60 * j60)) - 1.0) / ej_dv
        gsr_dv = sdv.get("GSR", math.hypot(g_st.dvol, daily_stats["XAGUSD"].dvol))
        if gsr_dv > 1e-6 and x0 > 0.0 and x60 > 0.0 and gold_px[2] > 0.0:
            sn.gsr60 = (((gold_px[0] / x0) / (gold_px[2] / x60)) - 1.0) / gsr_dv

    sn.aud60 = _ret("AUDUSD", 2)
    sn.gbp60 = _ret("GBPUSD", 2)
    if math.isfinite(sn.gbp60) and "USDJPY" in m1_prices and "GBPUSD" in m1_prices:
        g0, _, g60 = m1_prices["GBPUSD"]
        j0, _, j60 = m1_prices["USDJPY"]
        gj_dv = (synth_dvols or {}).get("GBPJPY", math.hypot(daily_stats["GBPUSD"].dvol, j_st.dvol))
        if gj_dv > 1e-6 and g60 * j60 > 0.0:
            sn.gjpy60 = (((g0 * j0) / (g60 * j60)) - 1.0) / gj_dv

    if sn.ok_core:
        fxv = [-re60, rj60, rc60, rf60]
        if math.isfinite(sn.gbp60):
            fxv.append(-sn.gbp60)
        if math.isfinite(sn.aud60):
            fxv.append(-sn.aud60)
        n_fx = len(fxv)
        if n_fx >= 4:
            sn.rates60 = sum(fxv) / float(n_fx)
            n_pos = sum(1.0 for v in fxv if v > 0.03)
            n_neg = sum(1.0 for v in fxv if v < -0.03)
            sn.rates_br60 = (n_pos - n_neg) / float(n_fx)

        car60 = float("nan")
        if math.isfinite(sn.ejpy60) and math.isfinite(sn.gjpy60):
            car60 = 0.5 * (sn.ejpy60 + sn.gjpy60)
        elif math.isfinite(sn.ejpy60):
            car60 = sn.ejpy60
        elif math.isfinite(sn.gjpy60):
            car60 = sn.gjpy60

        snum = -0.35 * rj60 - 0.20 * rf60
        sden = 0.55
        if math.isfinite(sn.aud60):
            snum += -0.20 * sn.aud60
            sden += 0.20
        if math.isfinite(car60):
            snum += -0.25 * car60
            sden += 0.25
        if sden >= 0.55:
            sn.safehaven60 = snum / sden

    sn.xag15 = _ret("XAGUSD", 1)
    weights_15 = (
        ("EURUSD", -0.52),
        ("USDJPY", 0.14),
        ("GBPUSD", -0.12),
        ("USDCAD", 0.09),
        ("AUDUSD", -0.08),
        ("USDCHF", 0.05),
    )
    num15, den15 = 0.0, 0.0
    for sym, wt in weights_15:
        r15 = _ret(sym, 1)
        if math.isfinite(r15):
            num15 += wt * r15
            den15 += abs(wt)
    if den15 >= 0.50:
        sn.usd6_15 = num15 / den15

    return sn


@dataclass
class IncrementalAssetState:
    """Strictly causal O(1)-per-M1-bar state matching ``GOLD_APEX_v5_06_LIVE_EA.mq5``."""

    symbol: str = "XAUUSD"
    m1_hist: deque[M1Bar] = field(default_factory=lambda: deque(maxlen=260))

    # M1 ATR14 & Down/Up Vol
    m1_atr14: float = 0.0
    m1_prev_c: float = 0.0
    m1_atr_cnt: int = 0
    prev_m1_utc: int = 0
    down_var: float = 0.0
    up_var: float = 0.0
    down_up_vol: float = 1.0
    var_init: bool = False

    # Spread baseline
    sp_day_sum: float = 0.0
    sp_day_cnt: int = 0
    sp_20d_ring: deque[float] = field(default_factory=lambda: deque(maxlen=20))
    sp_20d_mean: float = 20.0
    exec_sp_day_sum: float = 0.0
    exec_sp_day_cnt: int = 0
    exec_sp_ring: deque[float] = field(default_factory=lambda: deque(maxlen=20))
    exec_sp_20d_mean: float = 20.0

    # Completed D1 indicators (cached from D1 feed and refreshed on every NY day roll)
    daily_valid: bool = False
    datr: float = 0.0
    d_ema20: float = 0.0
    ret_5d: float = 0.0
    d_close_ring: deque[float] = field(default_factory=lambda: deque(maxlen=10))

    # NY Session Day, Week, Asia, SGE, H4-block, 5d/10d/20d rings
    ny_day_key: int = -1
    ny_d_o: float = 0.0
    ny_d_h: float = -1e18
    ny_d_l: float = 1e18
    ny_d_c: float = 0.0
    pdh: float = 0.0
    pdl: float = 0.0
    pdc: float = 0.0
    has_pd: bool = False
    ny_d1_atr: float = 0.0
    ny_d_cnt: int = 0
    ny_vw_pv: float = 0.0
    ny_vw_v: float = 0.0

    wk_h: float = -1e18
    wk_l: float = 1e18
    wk_has: bool = False
    pwh: float = 0.0
    pwl: float = 0.0
    has_pw: bool = False
    last_ny_dow: int = -1
    last_ny_utc: int = -1

    ash: float = -1e18
    asl: float = 1e18
    as_has: bool = False
    asia_close: float = 0.0
    asia_has_c: bool = False
    asia_ret: float = 0.0
    sge_hi: float = -1e18
    sge_lo: float = 1e18
    sge_has: bool = False

    b4_key: int = -1
    b4_h: float = -1e18
    b4_l: float = 1e18
    b4_has: bool = False
    prev_b4_h: float = 0.0
    prev_b4_l: float = 0.0
    has_prev_b4: bool = False

    ny_rng_ring: deque[float] = field(default_factory=lambda: deque(maxlen=20))
    d_hi_ring: deque[float] = field(default_factory=lambda: deque(maxlen=20))
    d_lo_ring: deque[float] = field(default_factory=lambda: deque(maxlen=20))
    ny_med20_rng: float = 0.0
    atr_expand: float = 1.0
    d5_h: float = 0.0
    d5_l: float = 0.0
    has_d5: bool = False
    d10_h: float = 0.0
    d10_l: float = 0.0
    has_d10: bool = False
    d20_h: float = 0.0
    d20_l: float = 0.0
    has_d20: bool = False

    # Morning VWAP persistence & efficiency
    morn_bars: int = 0
    morn_above: int = 0
    morn_start_c: float = 0.0
    morn_has_start: bool = False
    morn_vwap_frac: float = float("nan")
    morn_eff: float = float("nan")

    # M5 incremental
    m5_bucket: int = -1
    m5_o: float = 0.0
    m5_h: float = -1e18
    m5_l: float = 1e18
    m5_c: float = 0.0
    m5_has: bool = False
    m5_co: float = 0.0
    m5_ch: float = 0.0
    m5_cl: float = 0.0
    m5_cc: float = 0.0
    m5_lc: float = 0.0
    m5_rg: float = 0.0
    m5_rl: float = 0.0
    m5_rsi14: float = 50.0
    m5_rc: int = 0
    m5_init: bool = False

    # M15 incremental
    m15_bucket: int = -1
    m15_o: float = 0.0
    m15_h: float = -1e18
    m15_l: float = 1e18
    m15_c: float = 0.0
    m15_has: bool = False
    m15_co: float = 0.0
    m15_ch: float = 0.0
    m15_cl: float = 0.0
    m15_cc: float = 0.0
    m15_e20: float = 0.0
    m15_e50: float = 0.0
    m15_e12: float = 0.0
    m15_e26: float = 0.0
    m15_sig9: float = 0.0
    m15_mh: float = 0.0
    m15_mhp: float = 0.0
    m15_rg: float = 0.0
    m15_rl: float = 0.0
    m15_lc: float = 0.0
    m15_rsi: float = 50.0
    m15_r2g: float = 0.0
    m15_r2l: float = 0.0
    m15_rsi2: float = 50.0
    m15_r2_init: bool = False
    m15_rc: int = 0
    m15_init: bool = False
    m15_c_ring: deque[float] = field(default_factory=lambda: deque(maxlen=20))
    m15_h_ring: deque[float] = field(default_factory=lambda: deque(maxlen=21))
    m15_l_ring: deque[float] = field(default_factory=lambda: deque(maxlen=21))
    m15_cnt: int = 0
    m15_atr20: float = 0.0
    m15_atr14: float = 0.0
    m15_sqz_run: int = 0
    m15_prev_sqz: int = 0
    m15_box_hi: float = 0.0
    m15_box_lo: float = 0.0
    m15_prev_box_hi: float = 0.0
    m15_prev_box_lo: float = 0.0
    m15_don20_hi: float = float("nan")
    m15_don20_lo: float = float("nan")

    # H1 incremental
    h1_bucket: int = -1
    h1_o: float = 0.0
    h1_h: float = -1e18
    h1_l: float = 1e18
    h1_c: float = 0.0
    h1_has: bool = False
    h1_co: float = 0.0
    h1_ch: float = 0.0
    h1_cl: float = 0.0
    h1_cc: float = 0.0
    h1_last_c: float = 0.0
    h1_atr24: float = 0.0
    h1_atr20: float = 0.0
    h1_ema20: float = 0.0
    h1_ema50: float = 0.0
    h1_abase: float = 0.0
    h1_abase_init: bool = False
    h1_c_ring: deque[float] = field(default_factory=lambda: deque(maxlen=20))
    h1_h_ring: deque[float] = field(default_factory=lambda: deque(maxlen=12))
    h1_l_ring: deque[float] = field(default_factory=lambda: deque(maxlen=12))
    h1_cnt: int = 0
    h1_sqz_run: int = 0
    h1_prev_sqz: int = 0
    h1_box_hi: float = 0.0
    h1_box_lo: float = 0.0
    h1_prev_box_hi: float = 0.0
    h1_prev_box_lo: float = 0.0

    # H4 incremental
    h4_bucket: int = -1
    h4_h: float = -1e18
    h4_l: float = 1e18
    h4_c: float = 0.0
    h4_has: bool = False
    h4_ema20: float = 0.0
    h4_ema50: float = 0.0
    h4_ring: deque[float] = field(default_factory=lambda: deque(maxlen=4))
    h4_50ring: deque[float] = field(default_factory=lambda: deque(maxlen=4))
    h4_cnt: int = 0

    def bootstrap_d1(self, d1_bars: list[tuple[float, float, float, float]]) -> None:
        """Bootstrap D1 ATR14, EMA20, ret_5d, PDH/PDL, and 5d/10d/20d channels from closed D1 bars.

        Each tuple is ``(open, high, low, close)``.
        """
        if len(d1_bars) < 25:
            return
        datr = d1_bars[0][1] - d1_bars[0][2]
        ema20 = d1_bars[0][3]
        for k in range(1, len(d1_bars)):
            _, h, low, c = d1_bars[k]
            pc = d1_bars[k - 1][3]
            tr = max(h - low, abs(h - pc), abs(low - pc))
            datr = datr + (tr - datr) / 14.0
            ema20 = (2.0 / 21.0) * c + (19.0 / 21.0) * ema20
        if datr <= 1e-9:
            return
        self.datr = datr
        self.d_ema20 = ema20
        self.ret_5d = (d1_bars[-1][3] - d1_bars[-6][3]) / datr
        self.d_close_ring.clear()
        for _, _, _, c_val in d1_bars[-10:]:
            self.d_close_ring.append(float(c_val))
        self.daily_valid = True

        if self.ny_d_cnt < 20:
            self.ny_d1_atr = datr
            self.pdh = d1_bars[-1][1]
            self.pdl = d1_bars[-1][2]
            self.pdc = d1_bars[-1][3]
            self.has_pd = True
            self.ny_d_cnt = 20

            tail = d1_bars[-20:]
            self.ny_rng_ring.clear()
            self.d_hi_ring.clear()
            self.d_lo_ring.clear()
            for _, h, low, _ in tail:
                self.ny_rng_ring.append(h - low)
                self.d_hi_ring.append(h)
                self.d_lo_ring.append(low)
            self._recompute_day_rings()
            if not self.has_pw and len(d1_bars) >= 6:
                self.pwh = max(x[1] for x in d1_bars[-5:])
                self.pwl = min(x[2] for x in d1_bars[-5:])
                self.has_pw = True

    def bootstrap_h1(self, h1_bars: list[tuple[int, float, float, float]]) -> None:
        """Warm up H1 ATR24, EMA20, EMA50, vol baseline, and Squeeze/Box from closed H1 bars.

        Each tuple is ``(utc_s, high, low, close)`` strictly prior to the M1 replay window.
        """
        for ts, h, low, c in h1_bars:
            self.h1_bucket = int(ts) // 3600
            self.h1_h = float(h)
            self.h1_l = float(low)
            self.h1_c = float(c)
            self._finalize_h1()
        self.h1_has = False

    def bootstrap_h4(self, h4_bars: list[tuple[int, float, float, float]]) -> None:
        """Warm up H4 EMA20/EMA50 over ~60 trading days so restarts never flip H4 trend.

        Each tuple is ``(utc_s, high, low, close)`` strictly prior to the M1 replay window.
        """
        for ts, h, low, c in h4_bars:
            self.h4_bucket = int(ts) // 14400
            self.h4_h = float(h)
            self.h4_l = float(low)
            self.h4_c = float(c)
            self._finalize_h4()
        self.h4_has = False

    def _recompute_day_rings(self) -> None:
        kr = len(self.ny_rng_ring)
        if kr >= 5:
            self.d5_h = max(list(self.d_hi_ring)[-5:])
            self.d5_l = min(list(self.d_lo_ring)[-5:])
            self.has_d5 = True
        if kr >= 10:
            tmp = sorted(self.ny_rng_ring)
            mid = kr // 2
            self.ny_med20_rng = 0.5 * (tmp[mid - 1] + tmp[mid]) if kr % 2 == 0 else tmp[mid]
            self.d10_h = max(list(self.d_hi_ring)[-10:])
            self.d10_l = min(list(self.d_lo_ring)[-10:])
            self.has_d10 = True
        if kr >= 20:
            s20 = sum(self.ny_rng_ring)
            s5 = sum(list(self.ny_rng_ring)[-5:])
            if s20 > 1e-9:
                self.atr_expand = (s5 / 5.0) / (s20 / 20.0)
            self.d20_h = max(self.d_hi_ring)
            self.d20_l = min(self.d_lo_ring)
            self.has_d20 = True

    def _finalize_m5(self) -> None:
        mc = self.m5_c
        if not self.m5_init:
            self.m5_lc = mc
            self.m5_init = True
        else:
            dc = mc - self.m5_lc
            gv = dc if dc > 0.0 else 0.0
            lv = -dc if dc < 0.0 else 0.0
            if self.m5_rc < 14:
                self.m5_rg += gv
                self.m5_rl += lv
                self.m5_rc += 1
                if self.m5_rc == 14:
                    self.m5_rg /= 14.0
                    self.m5_rl /= 14.0
            else:
                self.m5_rg = (self.m5_rg * 13.0 + gv) / 14.0
                self.m5_rl = (self.m5_rl * 13.0 + lv) / 14.0
            if self.m5_rc >= 14:
                self.m5_rsi14 = (
                    100.0
                    if self.m5_rl <= 1e-12
                    else (100.0 - 100.0 / (1.0 + self.m5_rg / self.m5_rl))
                )
            self.m5_lc = mc

    def _finalize_m15(self) -> None:
        mc, mh, ml = self.m15_c, self.m15_h, self.m15_l
        tr15 = mh - ml
        if self.m15_cnt > 0:
            tr15 = max(tr15, abs(mh - self.m15_lc), abs(ml - self.m15_lc))
            self.m15_atr20 = self.m15_atr20 + (tr15 - self.m15_atr20) / 20.0
            self.m15_atr14 = self.m15_atr14 + (tr15 - self.m15_atr14) / 14.0
        else:
            self.m15_atr20 = tr15
            self.m15_atr14 = tr15

        # Capture prior 20-bar Donchian strictly BEFORE current bar if >= 20 bars already stored
        if len(self.m15_h_ring) >= 20:
            self.m15_don20_hi = max(list(self.m15_h_ring)[-20:])
            self.m15_don20_lo = min(list(self.m15_l_ring)[-20:])

        self.m15_c_ring.append(mc)
        self.m15_h_ring.append(mh)
        self.m15_l_ring.append(ml)
        self.m15_cnt += 1
        if len(self.m15_c_ring) == 20:
            mu = sum(self.m15_c_ring) / 20.0
            vc = sum((x - mu) ** 2 for x in self.m15_c_ring)
            sd = math.sqrt(vc / 20.0)
            self.m15_sqz_run = (self.m15_sqz_run + 1) if (2.0 * sd < 1.5 * self.m15_atr20) else 0
            last16_h = list(self.m15_h_ring)[-16:]
            last16_l = list(self.m15_l_ring)[-16:]
            self.m15_box_hi = max(last16_h)
            self.m15_box_lo = min(last16_l)

        if not self.m15_init:
            self.m15_e20 = mc
            self.m15_e50 = mc
            self.m15_e12 = mc
            self.m15_e26 = mc
            self.m15_sig9 = 0.0
            self.m15_mh = 0.0
            self.m15_mhp = 0.0
            self.m15_lc = mc
            self.m15_init = True
        else:
            self.m15_e20 = (2.0 / 21.0) * mc + (19.0 / 21.0) * self.m15_e20
            self.m15_e50 = (2.0 / 51.0) * mc + (49.0 / 51.0) * self.m15_e50
            self.m15_e12 = (2.0 / 13.0) * mc + (11.0 / 13.0) * self.m15_e12
            self.m15_e26 = (2.0 / 27.0) * mc + (25.0 / 27.0) * self.m15_e26
            macd = self.m15_e12 - self.m15_e26
            self.m15_sig9 = (2.0 / 10.0) * macd + (8.0 / 10.0) * self.m15_sig9
            self.m15_mhp = self.m15_mh
            self.m15_mh = macd - self.m15_sig9
            dc = mc - self.m15_lc
            gv = dc if dc > 0.0 else 0.0
            lv = -dc if dc < 0.0 else 0.0
            if self.m15_rc < 14:
                self.m15_rg += gv
                self.m15_rl += lv
                self.m15_rc += 1
                if self.m15_rc == 14:
                    self.m15_rg /= 14.0
                    self.m15_rl /= 14.0
            else:
                self.m15_rg = (self.m15_rg * 13.0 + gv) / 14.0
                self.m15_rl = (self.m15_rl * 13.0 + lv) / 14.0
            if self.m15_rc >= 14:
                self.m15_rsi = (
                    100.0
                    if self.m15_rl <= 1e-12
                    else (100.0 - 100.0 / (1.0 + self.m15_rg / self.m15_rl))
                )
            if not self.m15_r2_init:
                self.m15_r2g = gv
                self.m15_r2l = lv
                self.m15_r2_init = True
            else:
                self.m15_r2g = 0.5 * self.m15_r2g + 0.5 * gv
                self.m15_r2l = 0.5 * self.m15_r2l + 0.5 * lv
            self.m15_rsi2 = (
                100.0
                if self.m15_r2l <= 1e-12
                else (100.0 - 100.0 / (1.0 + self.m15_r2g / self.m15_r2l))
            )
            self.m15_lc = mc

    def _finalize_h1(self) -> None:
        tr1 = self.h1_h - self.h1_l
        if self.h1_cnt > 0:
            tr1 = max(tr1, abs(self.h1_h - self.h1_last_c), abs(self.h1_l - self.h1_last_c))
            self.h1_atr24 = self.h1_atr24 + (tr1 - self.h1_atr24) / 24.0
            self.h1_atr20 = self.h1_atr20 + (tr1 - self.h1_atr20) / 20.0
            self.h1_ema20 = (2.0 / 21.0) * self.h1_c + (19.0 / 21.0) * self.h1_ema20
            self.h1_ema50 = (2.0 / 51.0) * self.h1_c + (49.0 / 51.0) * self.h1_ema50
        else:
            self.h1_atr24 = tr1
            self.h1_atr20 = tr1
            self.h1_ema20 = self.h1_c
            self.h1_ema50 = self.h1_c

        if self.h1_cnt >= 24:
            self.h1_abase = (
                (self.h1_abase + (self.h1_atr24 - self.h1_abase) / 240.0)
                if self.h1_abase_init
                else self.h1_atr24
            )
            self.h1_abase_init = True

        self.h1_c_ring.append(self.h1_c)
        self.h1_h_ring.append(self.h1_h)
        self.h1_l_ring.append(self.h1_l)
        self.h1_last_c = self.h1_c
        self.h1_cnt += 1
        if len(self.h1_c_ring) == 20:
            mu = sum(self.h1_c_ring) / 20.0
            vc = sum((x - mu) ** 2 for x in self.h1_c_ring)
            sd = math.sqrt(vc / 20.0)
            self.h1_sqz_run = (self.h1_sqz_run + 1) if (2.0 * sd < 1.5 * self.h1_atr20) else 0
            self.h1_box_hi = max(self.h1_h_ring)
            self.h1_box_lo = min(self.h1_l_ring)

    def _finalize_h4(self) -> None:
        if self.h4_cnt == 0:
            self.h4_ema20 = self.h4_c
            self.h4_ema50 = self.h4_c
        else:
            self.h4_ema20 = (2.0 / 21.0) * self.h4_c + (19.0 / 21.0) * self.h4_ema20
            self.h4_ema50 = (2.0 / 51.0) * self.h4_c + (49.0 / 51.0) * self.h4_ema50
        self.h4_ring.append(self.h4_ema20)
        self.h4_50ring.append(self.h4_ema50)
        self.h4_cnt += 1

    def update(self, bar: M1Bar) -> tuple[NyClock, bool, bool, bool, bool]:
        """Advance state by ONE strictly-closed M1 bar.

        Returns ``(clock, ny_day_rolled, m5_ended, m15_ended, h1_ended)``.
        """
        clk = utc_to_ny_clock(bar.utc_s)
        o, h, low, c = bar.open, bar.high, bar.low, bar.close
        ny_day_rolled = False
        m5_ended = False
        m15_ended = False
        h1_ended = False

        # Asymmetric Downside vs Upside Realized Vol (EMA 60)
        if (
            self.m1_atr_cnt > 0
            and self.m1_prev_c > 0.0
            and self.prev_m1_utc > 0
            and (bar.utc_s - self.prev_m1_utc) <= 600
        ):
            r1 = (c - self.m1_prev_c) / self.m1_prev_c
            r2 = r1 * r1
            av = 2.0 / 61.0
            if not self.var_init:
                self.down_var = r2 if r1 < 0.0 else 1e-10
                self.up_var = r2 if r1 > 0.0 else 1e-10
                self.var_init = True
            else:
                if r1 < 0.0:
                    self.down_var = av * r2 + (1.0 - av) * self.down_var
                    self.up_var = (1.0 - av) * self.up_var
                elif r1 > 0.0:
                    self.up_var = av * r2 + (1.0 - av) * self.up_var
                    self.down_var = (1.0 - av) * self.down_var
            rat = math.sqrt((self.down_var + 1e-12) / (self.up_var + 1e-12))
            self.down_up_vol = max(0.25, min(4.0, rat))
        self.prev_m1_utc = bar.utc_s

        # M1 ATR14
        tr_m1 = h - low
        if self.m1_atr_cnt > 0:
            tr_m1 = max(tr_m1, abs(h - self.m1_prev_c), abs(low - self.m1_prev_c))
            self.m1_atr14 = self.m1_atr14 + (tr_m1 - self.m1_atr14) / 14.0
        else:
            self.m1_atr14 = tr_m1
        self.m1_prev_c = c
        self.m1_atr_cnt += 1

        self.sp_day_sum += max(float(bar.spread_pts), 10.0)
        self.sp_day_cnt += 1
        if 30 <= clk.ny_mins < 1320 and 5.0 <= bar.spread_pts <= 150.0:
            self.exec_sp_day_sum += float(bar.spread_pts)
            self.exec_sp_day_cnt += 1

        # 1. NY Day Roll
        if clk.ny_day_key != self.ny_day_key:
            if self.ny_day_key > 0 and self.ny_d_h > self.ny_d_l:
                ny_day_rolled = True
                dtr = self.ny_d_h - self.ny_d_l
                if self.has_pd:
                    dtr = max(dtr, abs(self.ny_d_h - self.pdc), abs(self.ny_d_l - self.pdc))
                self.ny_d1_atr = (
                    (self.ny_d1_atr + (dtr - self.ny_d1_atr) / 14.0) if self.ny_d_cnt > 0 else dtr
                )
                # Always keep DATR, D1 EMA20, and 5-day return fresh across multi-month uptime!
                self.datr = self.ny_d1_atr
                self.d_ema20 = (
                    self.ny_d_c
                    if (self.ny_d_cnt == 0 or self.d_ema20 <= 0.0)
                    else ((2.0 / 21.0) * self.ny_d_c + (19.0 / 21.0) * self.d_ema20)
                )
                self.d_close_ring.append(self.ny_d_c)
                if len(self.d_close_ring) >= 6 and self.datr > 1e-9:
                    self.ret_5d = (self.d_close_ring[-1] - self.d_close_ring[-6]) / self.datr
                if self.ny_d_cnt >= 14:
                    self.daily_valid = True

                self.pdh = self.ny_d_h
                self.pdl = self.ny_d_l
                self.pdc = self.ny_d_c
                self.has_pd = True
                self.ny_d_cnt += 1

                self.ny_rng_ring.append(self.ny_d_h - self.ny_d_l)
                self.d_hi_ring.append(self.ny_d_h)
                self.d_lo_ring.append(self.ny_d_l)
                self._recompute_day_rings()

                if self.sp_day_cnt > 0:
                    self.sp_20d_ring.append(self.sp_day_sum / float(self.sp_day_cnt))
                    self.sp_20d_mean = max(sum(self.sp_20d_ring) / len(self.sp_20d_ring), 10.0)
                self.sp_day_sum = 0.0
                self.sp_day_cnt = 0

                if self.exec_sp_day_cnt >= 30:
                    self.exec_sp_ring.append(self.exec_sp_day_sum / float(self.exec_sp_day_cnt))
                    self.exec_sp_20d_mean = max(
                        sum(self.exec_sp_ring) / len(self.exec_sp_ring), 5.0
                    )
                self.exec_sp_day_sum = 0.0
                self.exec_sp_day_cnt = 0

            if self.wk_has and (
                (self.last_ny_utc > 0 and (bar.utc_s - self.last_ny_utc) > 30 * 3600)
                or (clk.py_dow < self.last_ny_dow)
            ):
                self.pwh = self.wk_h
                self.pwl = self.wk_l
                self.has_pw = True
                self.wk_h = -1e18
                self.wk_l = 1e18
                self.wk_has = False

            self.ny_day_key = clk.ny_day_key
            self.ny_d_o = o
            self.ny_d_h = h
            self.ny_d_l = low
            self.ny_d_c = c
            self.ny_vw_pv = 0.0
            self.ny_vw_v = 0.0
            self.ash = -1e18
            self.asl = 1e18
            self.as_has = False
            self.asia_has_c = False
            self.asia_ret = 0.0
            self.sge_hi = -1e18
            self.sge_lo = 1e18
            self.sge_has = False
            self.morn_bars = 0
            self.morn_above = 0
            self.morn_has_start = False
            self.morn_vwap_frac = float("nan")
            self.morn_eff = float("nan")
        else:
            if h > self.ny_d_h:
                self.ny_d_h = h
            if low < self.ny_d_l:
                self.ny_d_l = low
            self.ny_d_c = c

        if not self.wk_has:
            self.wk_h = h
            self.wk_l = low
            self.wk_has = True
        else:
            if h > self.wk_h:
                self.wk_h = h
            if low < self.wk_l:
                self.wk_l = low
        self.last_ny_dow = clk.py_dow
        self.last_ny_utc = bar.utc_s

        # NY H4 Block
        b4 = clk.ny_day_key * 6 + (clk.ny_mins // 240)
        if self.b4_has and b4 != self.b4_key:
            self.prev_b4_h = self.b4_h
            self.prev_b4_l = self.b4_l
            self.has_prev_b4 = True
            self.b4_h = h
            self.b4_l = low
            self.b4_key = b4
        elif not self.b4_has:
            self.b4_key = b4
            self.b4_h = h
            self.b4_l = low
            self.b4_has = True
        else:
            if h > self.b4_h:
                self.b4_h = h
            if low < self.b4_l:
                self.b4_l = low

        # Asia & SGE
        if clk.ny_mins < 480:
            if not self.as_has:
                self.ash = h
                self.asl = low
                self.as_has = True
            else:
                if h > self.ash:
                    self.ash = h
                if low < self.asl:
                    self.asl = low
            self.asia_close = c
            self.asia_has_c = True
            self.asia_ret = c - self.ny_d_o
        elif self.asia_has_c:
            self.asia_ret = self.asia_close - self.ny_d_o

        if 120 <= clk.ny_mins <= 180:
            if not self.sge_has:
                self.sge_hi = h
                self.sge_lo = low
                self.sge_has = True
            else:
                if h > self.sge_hi:
                    self.sge_hi = h
                if low < self.sge_lo:
                    self.sge_lo = low

        # VWAP
        tp = (h + low + c) / 3.0
        tv = bar.tick_volume if bar.tick_volume > 0.0 else 1.0
        self.ny_vw_pv += tp * tv
        self.ny_vw_v += tv

        # Morning VWAP Persistence & Efficiency
        if clk.ny_mins >= 480:
            if not self.morn_has_start:
                self.morn_start_c = c
                self.morn_has_start = True
            self.morn_bars += 1
            vw_cur = self.vwap
            if c > vw_cur:
                self.morn_above += 1
            if self.morn_bars >= 30:
                self.morn_vwap_frac = float(self.morn_above) / float(self.morn_bars)
                if self.ny_d_h > self.ny_d_l + 1e-9:
                    self.morn_eff = abs(c - self.morn_start_c) / (self.ny_d_h - self.ny_d_l)

        # M5
        bm5 = bar.utc_s // 300
        if self.m5_has and bm5 != self.m5_bucket:
            self._finalize_m5()
            self.m5_has = False
        if not self.m5_has:
            self.m5_bucket = bm5
            self.m5_o = o
            self.m5_h = h
            self.m5_l = low
            self.m5_c = c
            self.m5_has = True
        else:
            if h > self.m5_h:
                self.m5_h = h
            if low < self.m5_l:
                self.m5_l = low
            self.m5_c = c
        if ((bar.utc_s // 60) % 5) == 4:
            self.m5_co, self.m5_ch, self.m5_cl, self.m5_cc = (
                self.m5_o,
                self.m5_h,
                self.m5_l,
                self.m5_c,
            )
            self._finalize_m5()
            self.m5_has = False
            m5_ended = True

        # H1
        bh1 = bar.utc_s // 3600
        if self.h1_has and bh1 != self.h1_bucket:
            self._finalize_h1()
            self.h1_has = False
        if not self.h1_has:
            self.h1_bucket = bh1
            self.h1_o = o
            self.h1_h = h
            self.h1_l = low
            self.h1_c = c
            self.h1_has = True
        else:
            if h > self.h1_h:
                self.h1_h = h
            if low < self.h1_l:
                self.h1_l = low
            self.h1_c = c
        if ((bar.utc_s // 60) % 60) == 59:
            self.h1_co, self.h1_ch, self.h1_cl, self.h1_cc = (
                self.h1_o,
                self.h1_h,
                self.h1_l,
                self.h1_c,
            )
            if self.h1_cnt >= 20:
                self.h1_prev_sqz = self.h1_sqz_run
                self.h1_prev_box_hi = self.h1_box_hi
                self.h1_prev_box_lo = self.h1_box_lo
            self._finalize_h1()
            self.h1_has = False
            h1_ended = True

        # H4
        bh4 = bar.utc_s // 14400
        if self.h4_has and bh4 != self.h4_bucket:
            self._finalize_h4()
            self.h4_has = False
        if not self.h4_has:
            self.h4_bucket = bh4
            self.h4_h = h
            self.h4_l = low
            self.h4_c = c
            self.h4_has = True
        else:
            if h > self.h4_h:
                self.h4_h = h
            if low < self.h4_l:
                self.h4_l = low
            self.h4_c = c
        if ((bar.utc_s // 60) % 240) == 239:
            self._finalize_h4()
            self.h4_has = False

        # M15
        bm15 = bar.utc_s // 900
        if self.m15_has and bm15 != self.m15_bucket:
            self._finalize_m15()
            self.m15_has = False
        if not self.m15_has:
            self.m15_bucket = bm15
            self.m15_o = o
            self.m15_h = h
            self.m15_l = low
            self.m15_c = c
            self.m15_has = True
        else:
            if h > self.m15_h:
                self.m15_h = h
            if low < self.m15_l:
                self.m15_l = low
            self.m15_c = c
        if self.m15_cnt >= 20:
            self.m15_prev_sqz = self.m15_sqz_run
            self.m15_prev_box_hi = self.m15_box_hi
            self.m15_prev_box_lo = self.m15_box_lo
        if ((bar.utc_s // 60) % 15) == 14:
            self.m15_co, self.m15_ch, self.m15_cl, self.m15_cc = (
                self.m15_o,
                self.m15_h,
                self.m15_l,
                self.m15_c,
            )
            if self.m15_cnt >= 20:
                self.m15_prev_sqz = self.m15_sqz_run
                self.m15_prev_box_hi = self.m15_box_hi
                self.m15_prev_box_lo = self.m15_box_lo
            self._finalize_m15()
            self.m15_has = False
            m15_ended = True

        self.m1_hist.append(bar)
        return clk, ny_day_rolled, m5_ended, m15_ended, h1_ended

    @property
    def vwap(self) -> float:
        if self.ny_vw_v > 0.0:
            return self.ny_vw_pv / self.ny_vw_v
        return self.m1_hist[-1].close if self.m1_hist else 0.0

    def lag_close(self, steps_back: int) -> float:
        if len(self.m1_hist) <= steps_back:
            return self.m1_hist[0].close if self.m1_hist else 0.0
        return self.m1_hist[-1 - steps_back].close

    def tickvol_rel60(self) -> float:
        if not self.m1_hist:
            return 1.0
        tail = list(self.m1_hist)[-60:]
        mean_tv = sum(b.tick_volume for b in tail) / float(len(tail))
        return (self.m1_hist[-1].tick_volume / mean_tv) if mean_tv > 1e-9 else 1.0

    def spread_rel20(self) -> float:
        sp = max(self.m1_hist[-1].spread_pts, 10.0) if self.m1_hist else 20.0
        return sp / max(self.sp_20d_mean, 10.0)

    def pass_vg28(self, close_px: float, min_usd: float = 28.0, min_bps: float = 120.0) -> bool:
        if not self.daily_valid or self.datr <= 0.0 or close_px <= 0.0:
            return False
        bps = (self.datr / close_px) * 10000.0
        return self.datr >= min_usd and bps >= min_bps

    def pass_chop(self, ny_mins: int, min_eff: float = 0.25) -> bool:
        if ny_mins < 540 or not math.isfinite(self.morn_eff):
            return True
        return self.morn_eff >= min_eff

    def round50_tp1_dist(
        self, *, side: int, close: float, sl_dist: float, rem_room: float
    ) -> float:
        """``tp1_dist`` input of ``P03_Round50_AI``, as in ``EvaluatePillar5`` of the EA.

        Distance to the nearest level at least one stop away (day extreme, prior-day extreme,
        next two $50 levels, VWAP), capped by the day's remaining room, never below the stop.
        """
        c = close
        up = side > 0
        r50_u = math.ceil(c / 50.0) * 50.0
        r50_d = math.floor(c / 50.0) * 50.0
        vw = self.vwap if self.vwap > 0.0 else c
        cands = [
            (self.ny_d_h - c) if up else (c - self.ny_d_l),
            ((self.pdh - c) if up else (c - self.pdl)) if self.has_pd else -1.0,
            (r50_u - c) if up else (c - r50_d),
            (r50_u + 50.0 - c) if up else (c - (r50_d - 50.0)),
            (vw - c) if up else (c - vw),
        ]
        valid = [x for x in cands if x >= sl_dist]
        d_min = min(valid) if valid else sl_dist * 3.0
        return max(sl_dist, min(d_min, max(rem_room, sl_dist)))

    def build_22f_vector(
        self,
        *,
        side: int,
        clk: NyClock,
        sl_dist: float,
        rem_room: float,
        tp1_dist: float,
        cross: CrossAssetSnapshot,
        close_override: float | None = None,
    ) -> np.ndarray:
        """Exact 22-feature vector for ``P03_Round50_AI`` (head ``P5``)."""
        c = close_override if close_override is not None else self.m1_hist[-1].close
        sf = float(side)
        ah1 = max(self.h1_atr24, 1e-9)
        ad1 = max(self.ny_d1_atr if self.ny_d1_atr > 1e-9 else self.datr, 1e-9)
        vol_reg = (ah1 / self.h1_abase) if (self.h1_abase_init and self.h1_abase > 1e-9) else np.nan
        h4e = self.h4_ema20 if self.h4_cnt >= 1 else np.nan
        ep3 = self.h4_ring[0] if len(self.h4_ring) >= 4 else np.nan
        vec = np.array(
            [
                sf,
                float(clk.utc_hr),
                float(clk.py_dow),
                float(clk.ny_mins),
                vol_reg,
                self.m1_atr14 / ah1,
                ah1 / ad1,
                (self.ny_d_h - self.ny_d_l) / ad1,
                sf * (c - self.ny_d_o) / ad1,
                sf * (c - self.h1_ema50) / ah1,
                (sf * (c - h4e) / ad1) if math.isfinite(h4e) else np.nan,
                (sf * (h4e - ep3) / ah1) if (math.isfinite(h4e) and math.isfinite(ep3)) else np.nan,
                sf * (c - self.lag_close(15)) / ah1,
                sf * (c - self.lag_close(60)) / ah1,
                rem_room / max(sl_dist, 1e-9),
                tp1_dist / max(sl_dist, 1e-9),
                self.spread_rel20(),
                self.tickvol_rel60(),
                (sf * cross.gold_int_r1d) if math.isfinite(cross.gold_int_r1d) else np.nan,
                (sf * cross.gold_int_r5d) if math.isfinite(cross.gold_int_r5d) else np.nan,
                (sf * cross.xag60) if math.isfinite(cross.xag60) else np.nan,
                (-sf * cross.usd60) if math.isfinite(cross.usd60) else np.nan,
            ],
            dtype=np.float32,
        )
        return vec

    def build_36f_vector(
        self,
        *,
        fam_id: int,
        side: int,
        clk: NyClock,
        sl_dist: float,
        cross: CrossAssetSnapshot,
        close_override: float | None = None,
    ) -> np.ndarray:
        """Exact 36-feature AI Brain v2 vector matching ``BuildBrainV2Vector`` in v5.06 EA."""
        c = close_override if close_override is not None else self.m1_hist[-1].close
        sf = float(side)
        ah1 = max(self.h1_atr24, 1e-9)
        ad1 = max(self.ny_d1_atr if self.ny_d1_atr > 1e-9 else self.datr, 1e-9)
        datr = self.datr if self.datr > 1e-9 else ad1
        vw = self.vwap
        vol_reg = (ah1 / self.h1_abase) if (self.h1_abase_init and self.h1_abase > 1e-9) else np.nan
        h4e = self.h4_ema20 if self.h4_cnt >= 1 else np.nan
        ep3 = self.h4_ring[0] if len(self.h4_ring) >= 4 else np.nan

        return np.array(
            [
                sf,
                float(clk.utc_hr),
                float(clk.py_dow),
                float(clk.ny_mins),
                vol_reg,
                self.m1_atr14 / ah1,
                ah1 / ad1,
                (self.ny_d_h - self.ny_d_l) / ad1,
                sf * (c - self.ny_d_o) / ah1,
                sf * (c - self.h1_ema50) / ah1,
                (sf * (c - h4e) / ah1) if math.isfinite(h4e) else np.nan,
                (sf * (h4e - ep3) / ah1) if (math.isfinite(h4e) and math.isfinite(ep3)) else np.nan,
                sf * (c - self.lag_close(15)) / ah1,
                sf * (c - self.lag_close(60)) / ah1,
                sf * (c - vw) / ah1,
                self.spread_rel20(),
                self.tickvol_rel60(),
                (sf * cross.gold_int_r1d) if math.isfinite(cross.gold_int_r1d) else np.nan,
                (sf * cross.gold_int_r5d) if math.isfinite(cross.gold_int_r5d) else np.nan,
                (sf * cross.xag60) if math.isfinite(cross.xag60) else np.nan,
                (-sf * cross.usd60) if math.isfinite(cross.usd60) else np.nan,
                (sl_dist / datr) if datr > 1e-6 else np.nan,
                float(fam_id),
                ((datr / c) * 10000.0) if c > 1e-6 else np.nan,
                self.atr_expand,
                ((sl_dist / c) * 10000.0) if c > 1e-6 else np.nan,
                (sf * (c - self.d_ema20) / datr) if datr > 1e-6 else np.nan,
                (sf * self.asia_ret / datr) if datr > 1e-6 else np.nan,
                (sf * cross.aud60) if math.isfinite(cross.aud60) else np.nan,
                (sf * cross.gbp60) if math.isfinite(cross.gbp60) else np.nan,
                (sf * cross.ejpy60) if math.isfinite(cross.ejpy60) else np.nan,
                (sf * cross.gjpy60) if math.isfinite(cross.gjpy60) else np.nan,
                (sf * cross.gsr60) if math.isfinite(cross.gsr60) else np.nan,
                (sf * cross.gsr_r1d) if math.isfinite(cross.gsr_r1d) else np.nan,
                (-sf * cross.usd6_15) if math.isfinite(cross.usd6_15) else np.nan,
                (sf * cross.xag15) if math.isfinite(cross.xag15) else np.nan,
            ],
            dtype=np.float32,
        )

    def build_44f_vector(
        self,
        *,
        fam_id: int,
        side: int,
        clk: NyClock,
        sl_dist: float,
        cross: CrossAssetSnapshot,
        close_override: float | None = None,
    ) -> np.ndarray:
        """Exact 44-feature AI Brain v3 vector matching ``BuildBrainV3Vector`` in v5.06 EA."""
        v36 = self.build_36f_vector(
            fam_id=fam_id,
            side=side,
            clk=clk,
            sl_dist=sl_dist,
            cross=cross,
            close_override=close_override,
        )
        sf = float(side)
        ah1 = self.h1_atr24
        box_comp = (
            ((self.m15_prev_box_hi - self.m15_prev_box_lo) / ah1)
            if (self.m15_cnt >= 20 and ah1 > 1e-9)
            else np.nan
        )
        extra8 = np.array(
            [
                self.down_up_vol,
                float(self.m15_prev_sqz),
                box_comp,
                (-sf * cross.rates60) if math.isfinite(cross.rates60) else np.nan,
                (-sf * cross.rates_br60) if math.isfinite(cross.rates_br60) else np.nan,
                (sf * cross.safehaven60) if math.isfinite(cross.safehaven60) else np.nan,
                (sf * (self.morn_vwap_frac - 0.5))
                if math.isfinite(self.morn_vwap_frac)
                else np.nan,
                self.morn_eff if math.isfinite(self.morn_eff) else np.nan,
            ],
            dtype=np.float32,
        )
        return np.concatenate([v36, extra8])

    def context_summary(self, cross: CrossAssetSnapshot | None = None) -> dict[str, Any]:
        """Export lightweight human-readable market snapshot for Radar / Chat / UI."""
        c = self.m1_hist[-1].close if self.m1_hist else 0.0
        return {
            "close": round(c, 2),
            "datr": round(self.datr, 2),
            "datr_bps": round((self.datr / c) * 10000.0, 1) if c > 0 else 0.0,
            "h1_atr24": round(self.h1_atr24, 2),
            "vwap": round(self.vwap, 2),
            "pdh": round(self.pdh, 2) if self.has_pd else None,
            "pdl": round(self.pdl, 2) if self.has_pd else None,
            "asia_high": round(self.ash, 2) if self.as_has else None,
            "asia_low": round(self.asl, 2) if self.as_has else None,
            "d5_high": round(self.d5_h, 2) if self.has_d5 else None,
            "d5_low": round(self.d5_l, 2) if self.has_d5 else None,
            "d10_high": round(self.d10_h, 2) if self.has_d10 else None,
            "d10_low": round(self.d10_l, 2) if self.has_d10 else None,
            "d20_high": round(self.d20_h, 2) if self.has_d20 else None,
            "d20_low": round(self.d20_l, 2) if self.has_d20 else None,
            "morn_eff": round(self.morn_eff, 3) if math.isfinite(self.morn_eff) else None,
            "vg28_active": self.pass_vg28(c),
            "iscore": (
                round(cross.iscore, 3)
                if (cross is not None and math.isfinite(cross.iscore))
                else None
            ),
        }
