"""What the entry-quality features need from prices, per trade (guide 4.4). Read only through the
clipped source (design rule 2), and only bars that had closed by the moment they describe.

For a trade with real (UTC) times inside the source's coverage:

    atr        ATR(14) on H1 at entry: the simple mean of the true range of the last 14 H1 bars
               that had closed by the entry (H1 bars are built from M1 on whole UTC hours, the
               same hours as a broker's server clock with a whole-hour offset)
    slope      EMA(50) of those H1 closes (run over the last 150 bars, seeded by an SMA):
               last value minus the one before
    adverse,   the largest move against / for the trade between entry and exit, in price units:
    favourable from the entry price, the exit price and the M1 bars that lie wholly inside the
               trade (a bar that opens before the entry or closes after the exit is left out, so
               nothing outside the trade is seen). A buy is valued at the bid, a sell at the bid
               plus the reference spread of the score configuration (v2, A2): one constant, so a
               2018 trade and a 2023 trade are measured alike.
    chase_move close of the last M1 bar minus open of the first, over the M1 bars that closed in
               the 75 minutes before the entry (15 M5 bars), or None with fewer than 30 such bars
    spread     the spread of the last M1 bar that closed in the 10 minutes before the entry
               (reported only; since v2 no feature reads it)
"""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.trader.engine.history import ClippedPrices, History, Trade, floor_minute

MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)
SPREAD_MAX_AGE = timedelta(minutes=10)


@dataclass(frozen=True)
class PriceFacts:
    covered: bool  # the source covers the trade, entry to exit
    atr: float | None = None
    slope: float | None = None
    adverse: float | None = None
    favourable: float | None = None
    chase_move: float | None = None
    spread: float | None = None


@dataclass(frozen=True)
class Hour:
    start: datetime
    open: float
    high: float
    low: float
    close: float


def hourly(bars: list) -> list[Hour]:
    """H1 bars from M1 bars (sorted), one per UTC hour that has bars."""
    hours: list[Hour] = []
    for b in bars:
        start = b.time.replace(minute=0, second=0, microsecond=0)
        if hours and hours[-1].start == start:
            h = hours[-1]
            hours[-1] = Hour(start, h.open, max(h.high, b.high), min(h.low, b.low), b.close)
        else:
            hours.append(Hour(start, b.open, b.high, b.low, b.close))
    return hours


def atr(hours: list[Hour], period: int) -> float | None:
    if len(hours) < period + 1:
        return None
    recent = hours[-(period + 1) :]
    ranges = [
        max(h.high - h.low, abs(h.high - prev.close), abs(h.low - prev.close))
        for prev, h in zip(recent, recent[1:], strict=False)
    ]
    return sum(ranges) / period


def ema_slope(closes: list[float], period: int) -> float | None:
    if len(closes) < period + 2:
        return None
    alpha = 2 / (period + 1)
    value = sum(closes[:period]) / period
    previous = value
    for c in closes[period:]:
        previous, value = value, value + alpha * (c - value)
    return value - previous


def _merged_windows(trades: list[Trade], lookback: timedelta, limit: datetime) -> list:
    spans = sorted((t.open_utc - lookback, min(floor_minute(t.close_utc), limit)) for t in trades)
    merged: list[list[datetime]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def price_facts(
    history: History, prices: ClippedPrices | None, settings: dict
) -> dict[str, PriceFacts]:
    """Per trade id. A trade without real times, or outside the coverage, gets covered=False."""
    if prices is None:
        return {}
    timed = [t for t in history.trades if t.open_utc is not None and t.close_utc is not None]
    if not timed:
        return {}
    lookback = timedelta(days=settings["hourly_lookback_days"])
    chase_window = timedelta(minutes=settings["chase_window_minutes"])
    facts: dict[str, PriceFacts] = {}
    windows = _merged_windows(timed, lookback, prices.limit)
    loaded = []  # (start, end, bars, bar times, hours, hour ends)
    for start, end in windows:
        bars = sorted(prices.m1(start, end), key=lambda b: b.time)
        hours = hourly(bars)
        loaded.append(
            (start, end, bars, [b.time for b in bars], hours, [h.start + HOUR for h in hours])
        )
    for t in timed:
        end = floor_minute(t.close_utc)  # bars opening before it closed by the exit
        if not prices.covers(t.open_utc, end):  # the trade itself; the rest has bar minimums
            facts[t.trade_id] = PriceFacts(covered=False)
            continue
        _, _, bars, times, hours, hour_ends = next(
            w for w in loaded if w[0] <= t.open_utc - lookback and end <= w[1]
        )
        facts[t.trade_id] = _one(t, bars, times, hours, hour_ends, settings, chase_window)
    return facts


def _one(t: Trade, bars, times, hours, hour_ends, settings, chase_window) -> PriceFacts:
    closed_hours = hours[: bisect_right(hour_ends, t.open_utc)]
    enough = len(closed_hours) >= settings["min_hourly_bars"]
    period = settings["atr_period"]
    range_ = atr(closed_hours, period) if enough else None
    closes = [h.close for h in closed_hours[-settings["ema_history_bars"] :]]
    slope = ema_slope(closes, settings["ema_period"]) if enough else None

    # bars wholly inside the trade: open >= entry and open + 1 min <= exit
    inside = bars[bisect_left(times, t.open_utc) : bisect_right(times, t.close_utc - MINUTE)]
    if t.side == "buy":
        worst = min([t.exit_price, *(b.low for b in inside)])
        best = max([t.exit_price, *(b.high for b in inside)])
        adverse, favourable = t.entry_price - worst, best - t.entry_price
    else:
        ask = settings["reference_spread"]
        worst = max([t.exit_price, *(b.high + ask for b in inside)])
        best = min([t.exit_price, *(b.low + ask for b in inside)])
        adverse, favourable = worst - t.entry_price, t.entry_price - best

    # bars that closed before the entry
    before = bars[: bisect_right(times, t.open_utc - MINUTE)]
    recent = before[-settings["chase_window_minutes"] :]
    window = [b for b in recent if b.time >= t.open_utc - chase_window]
    chase = window[-1].close - window[0].open if len(window) >= settings["chase_min_bars"] else None
    last = before[-1] if before else None
    spread = last.spread if last and last.time + MINUTE >= t.open_utc - SPREAD_MAX_AGE else None
    return PriceFacts(
        covered=True,
        atr=range_,
        slope=slope,
        adverse=max(adverse, 0.0),
        favourable=max(favourable, 0.0),
        chase_move=chase,
        spread=spread,
    )
