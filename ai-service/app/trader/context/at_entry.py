"""C01-C05: what the chart showed AT entry. Only bars closed at or before the entry are read
(``Frames.closed_bars``); the one exception is C05's spread, which by its design is the entry
minute's own lowest spread."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import quantiles
from zoneinfo import ZoneInfo

from app.trader.context.frames import MINUTES, SESSION_MINUTES, FrameBar, Frames
from app.trader.context.indicators import atr
from app.trader.context.models import ContextResult
from app.trader.ledger import Level
from app.trader.rules.context import Trade
from app.trader.rules.models import Severity
from app.trader.rules.severity import cap, is_estimated

ABOVE = {
    "M1": ("M5", "M15"),
    "M5": ("M15", "H1"),
    "M15": ("H1", "H4"),
    "H1": ("H4", "D1"),
    "H4": ("D1", "W1"),
}
MINUTE = timedelta(minutes=1)


def display_timeframe(hold: timedelta, s: dict) -> str:
    """Inferred from the holding time."""
    minutes = hold.total_seconds() / 60
    if minutes < s["display_m1_below"]:
        return "M1"
    if minutes < s["display_m5_below"]:
        return "M5"
    if minutes < s["display_m15_below"]:
        return "M15"
    return "H1" if hold <= timedelta(hours=s["display_h1_up_to_hours"]) else "H4"


def completeness(tf: str, bars: list[FrameBar], s: dict) -> list[str]:
    """Why these bars are not enough (empty: they are)."""
    needed, why = s["warmup_bars"], []
    if len(bars) < needed:
        return [f"{tf}: {len(bars)} of {needed} bars exist"]
    bars = bars[-needed:]
    expected = SESSION_MINUTES.get(tf, MINUTES[tf]) * (
        s["session_share"] if tf in SESSION_MINUTES else 1
    )
    thin = sum(b.count < s["min_bar_share"] * expected for b in bars)
    if thin > s["max_thin_share"] * needed:
        why.append(f"{tf}: {thin} of {needed} bars are built from too few minutes")
    if tf not in SESSION_MINUTES:
        step, missing = timedelta(minutes=MINUTES[tf]), 0
        for a, b in zip(bars, bars[1:], strict=False):
            gap = b.start - (a.start + step)
            if timedelta(0) < gap < timedelta(minutes=s["break_minutes"]):
                missing += gap // step
        if missing > s["max_missing_share"] * needed:
            why.append(f"{tf}: {missing} bars missing inside sessions")
    return why


def _result(
    rule: str, t: Trade, context, levels: dict[str, Level], badge, **fields
) -> ContextResult:
    """One finding: severity is the configured band under the evidence cap."""
    if badge == "fill_outside_fxpro_range":
        levels = {**levels, "price": Level.E}
    band = Severity[context.config.severity[rule].upper()]
    message = context.config.messages[rule].format(**fields)
    measured, threshold = fields.get("measured"), fields.get("threshold")
    return ContextResult(
        rule=rule,
        ticket=t.ticket,
        kind="context_warning",
        band=band,
        severity=Severity(min(band, cap(levels))),
        measured=measured,
        threshold=threshold,
        levels=levels,
        estimated=is_estimated(levels),
        message=message,
        details={k: v for k, v in fields.items() if k not in ("measured", "threshold")},
    )


def against_trend(t, context, trends: dict, display: str, higher, badge) -> ContextResult | None:
    """C01: opposite to the trend on BOTH timeframes above the display one."""
    against = "down" if t.side == "buy" else "up"
    first, second = (trends[tf] for tf in higher)
    if not (first.state == against and second.state == against):
        return None
    levels = {"entry": t.level, "bars": Level.R}
    return _result(
        "C01", t, context, levels, badge,
        measured=None, threshold=None, direction="against", display=display,
        tf1=higher[0], tf2=higher[1],
        trends={tf: (trends[tf].state, trends[tf].distance, trends[tf].slope) for tf in higher},
    )  # fmt: skip


def stop_distance(
    t, context, bars: list[FrameBar], display: str, badge
) -> tuple[ContextResult | None, str | None]:
    """C02 / C03 (one of them or neither) and a status code if the stop cannot be judged."""
    stop = t.risk.risk_stop
    if stop.value is None:
        return None, "not_assessable_no_stop"
    if t.entry_price is None:
        return None, "not_assessable_no_entry_price"
    s = context.config.context
    usual = atr(bars, s["atr_period"])[-1]
    if not usual:
        return None, "insufficient_context_grade"
    ratio = abs(t.entry_price - stop.value) / usual
    levels = {"entry": t.level, "stop": stop.level, "bars": Level.R}
    if ratio < s["c02_below_atr"]:
        rule, limit = "C02", s["c02_below_atr"]
    elif ratio > s["c03_above_atr"]:
        rule, limit = "C03", s["c03_above_atr"]
    else:
        return None, None
    return _result(
        rule, t, context, levels, badge, measured=ratio, threshold=limit, display=display
    ), None


def extended_move(t, context, bars: list[FrameBar], display: str, badge) -> ContextResult | None:
    """C04: entry in the direction of a stretched move or a run of same-direction candles."""
    s = context.config.context
    sign = 1 if t.side == "buy" else -1
    usual = atr(bars, s["atr_period"])[-1]
    window = bars[-s["c04_sma_bars"] :]
    mean = sum(b.close for b in window) / len(window)
    stretch = sign * (bars[-1].close - mean) / usual if usual else 0.0
    run = 0
    for b in reversed(bars):
        if sign * (b.close - b.open) > 0:
            run += 1
        else:
            break
    reasons = []
    if stretch > s["c04_distance_atr"]:
        reasons.append(f"{stretch:.1f} times the usual range from its {s['c04_sma_bars']}-bar mean")
    if run >= s["c04_run_candles"]:
        reasons.append(f"{run} candles in a row")
    if not reasons:
        return None
    return _result(
        "C04", t, context, {"entry": t.level, "bars": Level.R}, badge,
        measured=stretch, threshold=s["c04_distance_atr"], direction="in the direction of",
        reason=" and ".join(reasons), display=display, run=run, stretch=stretch,
    )  # fmt: skip


NEW_YORK = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
SPREAD_NOTE = (
    "from the MT5 export's spread column: the lowest spread in the entry minute, a lower bound "
    "of the spread at the entry moment, so it can only understate a spike"
)


@dataclass
class SpreadHistory:
    """The 95th percentile of the lowest spread per M1 bar for an hour of the day.

    The hour is the America/New_York hour: spread spikes follow the 17:00 New York daily break,
    which moves with US daylight saving, so the same New York hour is compared on every day.

    NOTE (C05 only): the rule itself reads the entry minute's own bar, the one place where a bar
    that is still forming at entry is used. The bar's LOWEST spread is a lower bound of the
    spread at the entry moment, so this can understate a spike but never create a finding that
    the entry moment did not have. The model's features (milestone 2) stay on closed bars.
    """

    frames: Frames
    s: dict
    cache: dict | None = None

    def top(self, when: datetime) -> tuple[float | None, int]:
        """(percentile, days used) over the previous trading days at the same New York hour."""
        if self.cache is None:
            self.cache = {}
        local = when.replace(tzinfo=UTC).astimezone(NEW_YORK)
        key = (local.date(), local.hour)
        if key not in self.cache:
            values: list[float] = []
            days = 0
            for back in range(1, self.s["history_lookback_days"] + 1):
                day = local.date() - timedelta(days=back)
                start = datetime(day.year, day.month, day.day, local.hour, tzinfo=NEW_YORK)
                start = start.astimezone(UTC).replace(tzinfo=None)
                found = [
                    b.spread
                    for b in self.frames.m1(start, start + timedelta(hours=1))
                    if b.spread > 0
                ]
                if found:
                    values += found
                    days += 1
                if days >= self.s["c05_trading_days"]:
                    break
            level = None
            if values and days >= self.s["c05_min_days"]:
                level = quantiles(values, n=100, method="inclusive")[self.s["c05_percentile"] - 1]
            self.cache[key] = (level, days)
        return self.cache[key]
