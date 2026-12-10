"""CV-5 reader (PREREG_CV5 section 5): a screenshot to support and resistance prices without an LLM.

1. Plot area: the v4 detector's ``plot_area`` box with the highest confidence (no box: no levels).
2. Axis: tesseract OCR (``chartvision.pixels.ocr_axis``) on the strip right of the plot area, up to
   ``AXIS_WIDTH`` px; a robust line through the evenly spaced grid labels (``fit_axis``: at least 3
   labels agree within 2.5 px). Fewer than 3: no levels.
3. Right edge: the leftmost grid label minus ``LABEL_GAP`` px, when that is right of the detector's
   box (the box can stop short of the last candle).
4. Candles: ``chartvision.pixels.read_candles`` (bodies and wicks by colour) inside that pane.
5. Levels: ``compute_levels`` on the read candles' high, low and close (prices through the axis),
   precision 8, support and resistance pooled. Scoring splits them around the archive close with
   ``cv1.extract.sides`` (at most 3 per side), exactly as CV1 did for both arms.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

from chartvision.levels import Bars, compute_levels
from chartvision.pixels import fit_axis, ocr_axis, read_candles

AXIS_WIDTH = 85
LABEL_GAP = 9
GRID_TOL = (
    0.01  # a label is a grid label when the fitted axis gives its price within 1% of the span
)


@dataclass(frozen=True)
class Reading:
    prices: list[float]
    axis: bool
    candles: int
    last_close: float | None
    atr: float | None


EMPTY = Reading([], False, 0, None, None)


def read(image: Image.Image, boxes: list[dict]) -> Reading:
    areas = [b for b in boxes if b["cls"] == "plot_area"]
    if not areas:
        return EMPTY
    x0, y0, x1, y1 = (round(v) for v in max(areas, key=lambda b: b["conf"])["xyxy"])
    rgb = image.convert("RGB")
    lefts: list[float] = []
    ticks = ocr_axis(
        rgb.convert("L"), (x1 + 1, y0, min(x1 + AXIS_WIDTH, rgb.width), y1), lefts=lefts
    )
    f = fit_axis(ticks)
    if f is None:
        return EMPTY
    span = abs(f(y0) - f(y1)) or 1.0
    grid = [lx for (p, y), lx in zip(ticks, lefts, strict=True) if abs(f(y) - p) < GRID_TOL * span]
    if grid:
        x1 = max(x1, int(min(grid)) - LABEL_GAP)
    candles = read_candles(np.asarray(rgb), (x0, y0, x1, y1))
    if not candles:
        return Reading([], True, 0, None, None)
    bars = Bars(
        [f(c.high) for c in candles], [f(c.low) for c in candles], [f(c.close) for c in candles]
    )
    lv = compute_levels(bars, 8)
    return Reading([*lv.support, *lv.resistance], True, len(candles), bars.close[-1], lv.atr)
