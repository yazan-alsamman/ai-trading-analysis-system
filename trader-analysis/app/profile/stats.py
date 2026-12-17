"""Intervals. Seeded, so the same data always gives the same answer."""

from math import sqrt
from random import Random
from statistics import NormalDist, fmean, median, stdev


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


def median_interval(values: list[float], settings: dict) -> tuple[float, float]:
    random = Random(settings["bootstrap_seed"])
    samples = [
        median(random.choices(values, k=len(values)))
        for _ in range(settings["bootstrap_iterations"])
    ]
    return _percentiles(samples, settings["confidence"])


def difference_interval(first: list[float], second: list[float], settings: dict) -> tuple:
    """Of median(first) - median(second)."""
    random = Random(settings["bootstrap_seed"])
    samples = [
        median(random.choices(first, k=len(first))) - median(random.choices(second, k=len(second)))
        for _ in range(settings["bootstrap_iterations"])
    ]
    return _percentiles(samples, settings["confidence"])


def variation(values: list[float]) -> float | None:
    """The coefficient of variation; None below two values or around zero."""
    if len(values) < 2 or not fmean(values):
        return None
    return stdev(values) / abs(fmean(values))
