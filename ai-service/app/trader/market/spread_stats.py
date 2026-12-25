"""Aggregates of the per-bar spread of an M1 source (step E2c, decision 83): median and 90th
percentile by year and by month, a one-break change point on the monthly medians, and the
reference spread the engine uses instead of the per-bar spread.

Only aggregates leave this module: no bar, time or price is returned.

    quantile   linear interpolation between order statistics at position q x (n - 1), the same
               rule as the engine's ``stats.quantile``, computed from value counts
    break      the month that splits the monthly medians into two runs with the smallest total
               squared deviation from each run's mean (one change point, least squares)
    reference  the median per-bar spread over a stated period (UTC dates, both ends included),
               rounded to $0.01
"""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

EPOCH = datetime(1970, 1, 1)


@dataclass(frozen=True)
class SpreadRow:
    period: str  # "2018" or "2018-03"
    bars: int
    median: float  # price units ($ on gold)
    p90: float


def quantile_from_counts(counts: Counter, q: float) -> float:
    """The q-quantile of the values a Counter holds, linear between order statistics."""
    n = sum(counts.values())
    if n == 0:
        raise ValueError("no values")
    position = q * (n - 1)
    low, high = int(position), min(int(position) + 1, n - 1)
    weight = position - low
    seen, found = 0, {}
    for value in sorted(counts):
        upto = seen + counts[value]
        for wanted in (low, high):
            if wanted not in found and seen <= wanted < upto:
                found[wanted] = value
        seen = upto
        if len(found) == 2:
            break
    return found[low] + weight * (found[high] - found[low])


def _day(minutes: float) -> date:
    return (EPOCH + timedelta(minutes=minutes)).date()


def counts_by(times: Iterable[float], spreads: Iterable[float], point: float) -> dict[str, Counter]:
    """Spread counts (in points, exact integers) per year and per month, keyed "YYYY" and
    "YYYY-MM"; ``times`` are minutes since 1970-01-01 UTC."""
    found: dict[str, Counter] = defaultdict(Counter)
    for minutes, spread in zip(times, spreads, strict=True):
        day = _day(minutes)
        points = round(spread / point)
        found[f"{day.year}"][points] += 1
        found[f"{day.year}-{day.month:02d}"][points] += 1
    return dict(found)


def rows(counts: dict[str, Counter], point: float) -> list[SpreadRow]:
    return [
        SpreadRow(
            key,
            sum(c.values()),
            round(quantile_from_counts(c, 0.5) * point, 6),
            round(quantile_from_counts(c, 0.9) * point, 6),
        )
        for key, c in sorted(counts.items())
    ]


def change_point(values: list[float]) -> int:
    """Index of the first value of the second run (1 to len - 1): the split with the smallest
    total squared deviation of each run from its own mean."""
    if len(values) < 2:
        raise ValueError("needs at least two values")

    def sse(run: list[float]) -> float:
        mean = sum(run) / len(run)
        return sum((v - mean) ** 2 for v in run)

    return min(range(1, len(values)), key=lambda k: (sse(values[:k]) + sse(values[k:]), k))


def reference_spread(
    times: Iterable[float], spreads: Iterable[float], point: float, start: date, end: date
) -> tuple[float, int]:
    """The median per-bar spread of the bars dated ``start`` to ``end`` (UTC, both included),
    rounded to $0.01, and the number of bars it came from."""
    counts: Counter = Counter()
    for minutes, spread in zip(times, spreads, strict=True):
        if start <= _day(minutes) <= end:
            counts[round(spread / point)] += 1
    return round(quantile_from_counts(counts, 0.5) * point, 2), sum(counts.values())
