"""CV1 level extraction (PREREG_CV1 section 5): detector boxes and LLM answers to level prices.

Frozen with the plan. Its sha256 is recorded in PREREG_CV1.md section 3; any change after
approval is a new trial (section 7).

The detector outputs pixels. Prices come from the ``price_axis`` the LLM read in the *same*
call that is scored as the LLM arm (fix 5), so both arms depend on the same axis reading:

1. Axis: the production rule first (``backend/app/vision/schemas.py`` ``_axis``: at least two
   ticks, 0 <= y <= 1, distinct prices, a higher price higher in the image, spread >= 10% of the
   height). Of the kept ticks, the two farthest apart in y define a linear scale.
2. Band to price: the centre of the box (``(y1 + y2) / 2``), mapped through that scale.
3. Bands kept: classes ``support`` and ``resistance`` with confidence >= ``CONF``. The class name
   is not used for the side.
4. Side, for both arms: above or below the reference close (the last bar's close from the Binance
   archive, which equals the legend close after the hand check of fix 7). A price equal to it is
   dropped.
5. At most ``MAX_PER_SIDE`` per side, nearest to the reference close first.

The LLM arm goes through steps 4 and 5 too, from its ``support_levels`` + ``resistance_levels``
pooled, so neither arm is scored on side labels.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise

CONF = 0.25
MAX_PER_SIDE = 3
MIN_AXIS_SPREAD = 0.10  # the backend's schemas.MIN_AXIS_SPREAD
BAND_CLASSES = ("support", "resistance")


@dataclass(frozen=True)
class Box:
    cls: str
    conf: float
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass(frozen=True)
class Sides:
    support: list[float]
    resistance: list[float]


def usable_axis(ticks: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    """(price, y) sorted by price, or [] (the backend's ``_axis`` rule)."""
    kept: dict[float, float] = {}
    for price, y in ticks:
        if math.isfinite(price) and price > 0 and math.isfinite(y) and 0 <= y <= 1:
            kept.setdefault(float(price), float(y))
    ordered = sorted(kept.items())
    if len(ordered) < 2:
        return []
    ys = [y for _, y in ordered]
    if any(b >= a for a, b in pairwise(ys)) or ys[0] - ys[-1] < MIN_AXIS_SPREAD:
        return []
    return ordered


def scale(ticks: Sequence[tuple[float, float]]):
    """Price as a function of y (fraction of the image height), from the two ticks farthest
    apart in y; None when the axis is unusable."""
    axis = usable_axis(ticks)
    if not axis:
        return None
    (p_lo, y_lo), (p_hi, y_hi) = axis[0], axis[-1]  # monotonic: extremes in price = in y
    slope = (p_hi - p_lo) / (y_hi - y_lo)
    return lambda y: p_lo + (y - y_lo) * slope


def sides(prices: Iterable[float], ref: float) -> Sides:
    """Prices split around ``ref``, nearest first, at most MAX_PER_SIDE each."""
    clean = [p for p in prices if p is not None and math.isfinite(p) and p > 0]
    below = sorted((p for p in clean if p < ref), key=lambda p: ref - p)
    above = sorted((p for p in clean if p > ref), key=lambda p: p - ref)
    return Sides(below[:MAX_PER_SIDE], above[:MAX_PER_SIDE])


def detector_levels(
    boxes: Iterable[Box], height: float, ticks: Sequence[tuple[float, float]], ref: float
) -> Sides:
    """The detector arm: band boxes (pixels, image height ``height``) to prices."""
    to_price = scale(ticks)
    if to_price is None:
        return Sides([], [])
    prices = [
        to_price((b.y1 + b.y2) / 2 / height)
        for b in boxes
        if b.cls in BAND_CLASSES and b.conf >= CONF
    ]
    return sides(prices, ref)


def llm_levels(support: Iterable[float], resistance: Iterable[float], ref: float) -> Sides:
    """The LLM arm: its own levels, pooled and re-split around ``ref``."""
    return sides([*support, *resistance], ref)
