"""Average uniqueness (overlap) weights on the M1 grid.

For one horizon, every sample (each direction counted separately) covers the minutes
[t, t_end). The concurrency c_m of a minute is the number of samples covering it, and a sample's
weight is the mean of 1 / c_m over its own minutes: 1 when nothing else overlaps it, about 1/k when
k samples share its window. Ambiguous samples are not used for training, so they do not count in
c_m and get weight 0.
"""

import numpy as np


def uniqueness(t: np.ndarray, t_end: np.ndarray, counted: np.ndarray) -> np.ndarray:
    """``t``, ``t_end``: minutes (t_end > t); ``counted``: which samples take part."""
    weight = np.zeros(len(t), dtype=np.float64)
    if not counted.any():
        return weight
    start, stop = t[counted], t_end[counted]
    base = int(start.min())
    size = int(stop.max()) - base + 1
    delta = np.bincount(start - base, minlength=size) - np.bincount(stop - base, minlength=size)
    concurrent = np.cumsum(delta[:size])
    inverse = np.zeros(size)
    np.divide(1.0, concurrent, out=inverse, where=concurrent > 0)
    cum = np.concatenate([[0.0], np.cumsum(inverse)])
    weight[counted] = (cum[stop - base] - cum[start - base]) / (stop - start)
    return weight
