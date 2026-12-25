"""How many hours a report's clock is ahead of UTC, found from its own fills.

For each candidate offset, a gold fill is moved to UTC and looked for inside the candle of that
minute: a sell against the bid range, a buy against the bid range plus spread, both widened by a
tolerance for another broker's prices. Each candidate is scored on its own fills: a fill the data
does not cover at that offset is unknown for it (no vote), a fill that lands in closed-market
time is a mismatch (evidence against), and the score is matches over known fills. Summer and
winter (EU dates) are estimated apart. A change of offset inside a season is accepted only on a
US DST date; anywhere else the season is flagged for review.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal

from app.trader.market.candles import CandleSource
from app.trader.market.schedule import is_open
from app.trader.report.models import ParsedReport
from app.trader.report.symbols import is_gold_symbol

METHOD = "fills inside the M1 bar at that minute"


@dataclass(frozen=True)
class Fill:
    time: datetime  # as the report has it
    price: float
    side: str  # the deal's: "buy" or "sell"


@dataclass
class OffsetPeriod:
    name: str
    start: date  # report dates, start included, end not
    end: date
    status: Literal["resolved", "unresolved", "review"]
    offset: int | None  # hours: report time = UTC + offset
    fills: int
    matches: int  # of the best offset
    match_rate: float
    runner_up: int | None
    runner_up_matches: int
    confidence: Literal["high", "moderate", "none"]
    timestamp_grade: Literal["B", "C"]
    method: str = METHOD
    note: str = ""
    # per candidate offset: how many of the period's fills were known (covered by the data),
    # unknown (beyond it), in closed-market time, and how many matched
    candidates: list[dict] = field(default_factory=list)


@dataclass
class OffsetEstimate:
    periods: list[OffsetPeriod]

    def offset_at(self, report_time: datetime) -> int | None:
        day = report_time.date()
        return next((p.offset for p in self.periods if p.start <= day < p.end), None)


def sunday(year: int, month: int, nth: int) -> date:
    """The nth Sunday of a month; -1: the last one."""
    if nth < 0:
        last = date(year, month + 1, 1) - timedelta(days=1)
        return last - timedelta(days=(last.weekday() + 1) % 7)
    first = date(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))


def _season(day: date) -> tuple[str, date, date]:
    """The EU summer or winter time period around a day."""
    start, end = sunday(day.year, 3, -1), sunday(day.year, 10, -1)
    if start <= day < end:
        return f"summer {day.year}", start, end
    if day >= end:
        return f"winter {day.year}-{day.year + 1}", end, sunday(day.year + 1, 3, -1)
    return f"winter {day.year - 1}-{day.year}", sunday(day.year - 1, 10, -1), start


def _us_dates(start: date, end: date) -> list[date]:
    dates = [
        sunday(year, month, nth)
        for year in range(start.year, end.year + 1)
        for month, nth in ((3, 2), (11, 1))
    ]
    return [d for d in dates if start < d < end]


def gold_fills(report: ParsedReport) -> list[Fill]:
    return [
        Fill(d.time, d.price, d.type)
        for d in report.deals
        if d.type in ("buy", "sell")
        and d.time is not None
        and d.price is not None
        and is_gold_symbol(d.symbol)
    ]


def _judge(fill: Fill, offset: int, source: CandleSource, bounds, s: dict) -> str:
    """ "match", "mismatch", "closed" or "unknown" for one fill at one candidate offset.

    unknown: the converted minute is outside what the source covers (before its first bar, after
    its last): the data says nothing, so it counts for or against nobody.
    closed: the converted minute falls in the gold schedule's closed time (daily break, weekend):
    nobody can trade then, so it is evidence AGAINST this offset, a mismatch, never unknown.
    mismatch: covered and the market open, but the price is not in the bar (or the data has no
    bar, a gap it shows as closed)."""
    minute = (fill.time - timedelta(hours=offset)).replace(second=0, microsecond=0)
    if bounds is not None and not bounds[0] <= minute <= bounds[1]:
        return "unknown"
    bars = source.get_m1(minute, minute + timedelta(minutes=1))
    if not bars:
        return "mismatch" if is_open(minute, s) else "closed"
    bar = bars[0]
    spread = bar.spread if fill.side == "buy" else 0.0
    tolerance = s["offset_price_tolerance"]
    inside = bar.low + spread - tolerance <= fill.price <= bar.high + spread + tolerance
    return "match" if inside else "mismatch"


def _candidates(fills: list[Fill], source: CandleSource, s: dict) -> list[dict]:
    bounds = source.bounds()
    out = []
    for offset in range(s["offset_min"], s["offset_max"] + 1):
        count = Counter(_judge(f, offset, source, bounds, s) for f in fills)
        known = len(fills) - count["unknown"]
        out.append(
            {
                "offset": offset,
                "known": known,
                "unknown": count["unknown"],
                "closed_market": count["closed"],
                "matches": count["match"],
                "rate": round(count["match"] / known, 4) if known else 0.0,
                "competes": known >= s["offset_min_known_fills"],
            }
        )
    return out


def _estimate(
    name: str, start: date, end: date, fills: list[Fill], source: CandleSource, s: dict
) -> OffsetPeriod:
    candidates = _candidates(fills, source, s)
    competing = sorted(
        (c for c in candidates if c["competes"]),
        key=lambda c: (-c["rate"], -c["known"], abs(c["offset"])),
    )
    n = len(fills)
    note = ""
    if n < s["offset_min_fills"]:
        note = f"needs {s['offset_min_fills'] - n} more gold fills"
    elif not competing:
        note = f"no offset has {s['offset_min_known_fills']} fills the data covers"
    best = competing[0] if competing else {"offset": 0, "known": 0, "matches": 0, "rate": 0.0}
    second = competing[1] if len(competing) > 1 else None
    lead = best["rate"] - (second["rate"] if second else 0.0)
    if not note and best["rate"] < s["offset_min_match_rate"]:
        note = "too few fills match the candles at any offset"
    elif not note and lead < s["offset_margin"]:
        note = "no offset clearly beats the others"
    resolved = not note
    confidence = "none"
    if resolved:
        confidence = "high" if lead >= 2 * s["offset_margin"] else "moderate"
    return OffsetPeriod(
        name=name,
        start=start,
        end=end,
        status="resolved" if resolved else "unresolved",
        offset=best["offset"] if resolved else None,
        fills=n,
        matches=best["matches"],
        match_rate=best["rate"],
        runner_up=second["offset"] if second else None,
        runner_up_matches=second["matches"] if second else 0,
        confidence=confidence,
        timestamp_grade="B" if resolved else "C",
        note=note,
        candidates=candidates,
    )


def _season_periods(
    name: str, start: date, end: date, fills: list[Fill], source: CandleSource, s: dict
) -> list[OffsetPeriod]:
    """One period, or several if the offset changes on a US DST date inside the season."""
    us = _us_dates(start, end)

    # slices cut at month starts and US dates, to see whether the offset holds all season
    def cut(day: date) -> date:
        month = day.replace(day=1)
        return max([month, start, *(d for d in us if d <= day)])

    slices: dict[date, list[Fill]] = {}
    for f in fills:
        slices.setdefault(cut(f.time.date()), []).append(f)
    seen: list[tuple[date, int]] = []  # (slice start, its clear offset)
    for first, inside in sorted(slices.items()):
        found = _estimate(name, start, end, inside, source, s)
        if found.offset is not None:
            seen.append((first, found.offset))
    changes = [day for (_, a), (day, b) in zip(seen, seen[1:], strict=False) if a != b]

    if changes and all(day in us for day in changes):
        bounds = [start, *changes, end]
        return [
            _estimate(
                f"{name}, from {a}",
                a,
                b,
                [f for f in fills if a <= f.time.date() < b],
                source,
                s,
            )
            for a, b in zip(bounds, bounds[1:], strict=False)
        ]
    period = _estimate(name, start, end, fills, source, s)
    if changes:
        period.status, period.offset, period.confidence = "review", None, "none"
        period.timestamp_grade = "C"
        period.note = f"the offset changes on {changes[0]}, which is not a DST date"
    return [period]


def estimate_offsets(report: ParsedReport, source: CandleSource, settings: dict) -> OffsetEstimate:
    seasons: dict[tuple[str, date, date], list[Fill]] = {}
    for fill in gold_fills(report):
        seasons.setdefault(_season(fill.time.date()), []).append(fill)
    periods = [
        period
        for (name, start, end), fills in sorted(seasons.items(), key=lambda item: item[0][1])
        for period in _season_periods(name, start, end, fills, source, settings)
    ]
    return OffsetEstimate(periods)
