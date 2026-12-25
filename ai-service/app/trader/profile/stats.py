"""Intervals. Seeded, so the same data always gives the same answer."""

from math import sqrt
from random import Random
from statistics import NormalDist, fmean, median, stdev

from app.trader.blocks import Blocks


def wilson(hits: int, n: int, confidence: float) -> tuple[float, float]:
    z = NormalDist().inv_cdf(0.5 + confidence / 2)
    share, z2 = hits / n, z * z
    centre = (share + z2 / (2 * n)) / (1 + z2 / n)
    half = z / (1 + z2 / n) * sqrt(share * (1 - share) / n + z2 / (4 * n * n))
    return max(centre - half, 0.0), min(centre + half, 1.0)


def _percentiles(samples: list[float], confidence: float) -> tuple[float, float]:
    samples.sort()
    tail = int((1 - confidence) / 2 * len(samples))
    return samples[tail], samples[-1 - tail]


def median_interval(values: list[float], settings: dict, days=None) -> tuple[float, float]:
    """Bootstrap interval of the median, resampling whole days (``days``: each value's day)."""
    random, blocks = Random(settings["bootstrap_seed"]), Blocks(values, days)
    samples = [median(blocks.sample(random)) for _ in range(settings["bootstrap_iterations"])]
    return _percentiles(samples, settings["confidence"])


def difference_interval(
    first: list[float], second: list[float], settings: dict, days_first=None, days_second=None
) -> tuple:
    """Of median(first) - median(second), each side resampled by whole days."""
    random = Random(settings["bootstrap_seed"])
    one, two = Blocks(first, days_first), Blocks(second, days_second)
    samples = [
        median(one.sample(random)) - median(two.sample(random))
        for _ in range(settings["bootstrap_iterations"])
    ]
    return _percentiles(samples, settings["confidence"])


def share_interval(
    flags: list[bool], days: list, settings: dict
) -> tuple[tuple[float, float], bool]:
    """(interval, day_clustered) of a share over trades. Whole days are resampled and each draw's
    share is its hits over its trades, so trades clustered in days do not get the narrow Wilson
    interval. With fewer than two days nothing can be resampled by day: the interval is then over
    single trades and the second value is False ("not day-clustered")."""
    blocks = Blocks([1.0 if f else 0.0 for f in flags], days)
    random = Random(settings["bootstrap_seed"])
    samples = []
    for _ in range(settings["bootstrap_iterations"]):
        draw = blocks.sample(random)
        samples.append(sum(draw) / len(draw))
    return _percentiles(samples, settings["confidence"]), blocks.by_day


def variation(values: list[float]) -> float | None:
    """The coefficient of variation; None below two values or around zero."""
    if len(values) < 2 or not fmean(values):
        return None
    return stdev(values) / abs(fmean(values))
