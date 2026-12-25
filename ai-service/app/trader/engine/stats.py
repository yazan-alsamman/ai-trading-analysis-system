"""Small statistics the engine needs, written here (decision 68: no other ai-service module)."""

from math import log
from statistics import fmean, median, pstdev, stdev


def quantile(values: list[float], q: float) -> float:
    """Linear interpolation between order statistics (numpy's default method)."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def ranks(values: list[float]) -> list[float]:
    """1-based ranks, ties given their average rank."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            result[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return result


def pearson(x: list[float], y: list[float]) -> float | None:
    mx, my = fmean(x), fmean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return None
    return sxy / (sxx * syy) ** 0.5


def spearman(x: list[float], y: list[float]) -> float | None:
    return pearson(ranks(x), ranks(y))


def cv(values: list[float]) -> float | None:
    """Population standard deviation over the mean."""
    mean = fmean(values)
    return pstdev(values) / mean if mean else None


def entropy01(counts: list[int]) -> float:
    """Shannon entropy of a distribution over ``len(counts)`` bins, divided by its maximum."""
    total = sum(counts)
    h = -sum(c / total * log(c / total) for c in counts if c)
    return h / log(len(counts))


__all__ = ["cv", "entropy01", "fmean", "median", "pearson", "quantile", "spearman", "stdev"]
