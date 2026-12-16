"""Read a TradingView candle chart from its pixels: the price axis by OCR, the candles by colour.

Exploration code (after CV1). The idea: instead of asking a model where the levels are, read every
candle's high, low and close off the image and run the same ``compute_levels`` the truth uses.
The detector still finds the plot area.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image

NUM = re.compile(r"^-?[\d,]*\.?\d+$")


@dataclass(frozen=True)
class Candle:
    x: float  # centre column
    high: int  # pixel rows (smaller = higher price)
    low: int
    open_: int
    close: int
    up: bool


def ocr_axis(
    gray: Image.Image, box: tuple[int, int, int, int], zoom: int = 3, lefts: list | None = None
) -> list[tuple[float, float]]:
    """(price, y in pixels of the full image) for every number tesseract reads in ``box``."""
    if not shutil.which("tesseract"):
        raise RuntimeError("tesseract not installed")
    x0, y0, x1, y1 = box
    crop = gray.crop(box).resize(((x1 - x0) * zoom, (y1 - y0) * zoom), Image.LANCZOS)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.png"
        crop.save(p)
        tsv = subprocess.run(
            [
                "tesseract",
                str(p),
                "-",
                "--psm",
                "6",
                "-c",
                "tessedit_char_whitelist=0123456789.,-",
                "tsv",
            ],
            capture_output=True,
            text=True,
            check=False,
        ).stdout
    out = []
    for line in tsv.splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 12 or f[0] != "5" or not NUM.match(f[11].strip()):
            continue
        if float(f[10]) < 60:
            continue
        top, h = int(f[7]), int(f[9])
        out.append((float(f[11].replace(",", "")), y0 + (top + h / 2) / zoom))
        if lefts is not None:
            lefts.append(x0 + int(f[6]) / zoom)
    return out


def fit_axis(ticks: list[tuple[float, float]], tol_px: float = 2.5):
    """Robust linear price(y) from OCR ticks: the line through most ticks (grid labels are evenly
    spaced; the last-price and crosshair labels are outliers). None if fewer than 3 agree."""
    best = None
    n = len(ticks)
    for i in range(n):
        for j in range(i + 1, n):
            (p1, y1), (p2, y2) = ticks[i], ticks[j]
            if y1 == y2 or p1 == p2:
                continue
            b = (p2 - p1) / (y2 - y1)
            if b >= 0:  # higher price must be higher in the image
                continue
            inl = [(p, y) for p, y in ticks if abs(y - (y1 + (p - p1) / b)) <= tol_px]
            if best is None or len(inl) > len(best):
                best = inl
    if not best or len(best) < 3:
        return None
    ys = np.array([y for _, y in best])
    ps = np.array([p for p, _ in best])
    b, a = np.polyfit(ys, ps, 1)
    return lambda y: a + b * y


def _masks(rgb: np.ndarray):
    r, g, b = (rgb[..., i].astype(int) for i in range(3))
    mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    green = (g - r > 70) & (r < 110) & (g > 90)
    red = (r - g > 110) & (r > 150) & (g < 120)
    tint = (mx - mn > 25) & (mn < 235)  # any coloured pixel (wicks are blended in JPEG)
    return green, red, tint


LEGEND = (560, 105)  # TradingView's legend (title, OHLC, buy/sell, volume) from the pane's top left


def _runs(mask_cols: np.ndarray) -> list[tuple[int, int]]:
    out, x, w = [], 0, mask_cols.size
    while x < w:
        if not mask_cols[x]:
            x += 1
            continue
        s = x
        while x < w and mask_cols[x]:
            x += 1
        out.append((s, x))
    return out


def read_candles(rgb: np.ndarray, pane: tuple[int, int, int, int]) -> list[Candle]:
    """Candles inside ``pane`` (x0, y0, x1, y1), left to right."""
    x0, y0, x1, y1 = pane
    sub = rgb[y0:y1, x0:x1]
    green, red, tint = _masks(sub)
    for m in (green, red, tint):
        m[: LEGEND[1], : LEGEND[0]] = False
    body = green | red
    # Horizontal lines (last-price line, alerts) colour a whole row: drop such rows.
    rows = body.mean(axis=1) > 0.25
    for m in (green, red, tint, body):
        m[rows] = False
    runs = _runs(body.any(axis=0))
    if not runs:
        return []
    widths = sorted(e - s for s, e in runs)
    typical = widths[len(widths) // 2]
    centres = [(s + e - 1) / 2 for s, e in runs if e - s <= typical + 1]
    gaps = sorted(b - a for a, b in pairwise(centres) if b - a > 0)
    pitch = gaps[len(gaps) // 2] if gaps else typical + 2
    pieces: list[tuple[int, int]] = []
    for s, e in runs:  # neighbours touching in JPEG: cut a wide run into bars of one pitch
        n = max(1, round((e - s + (pitch - typical)) / pitch))
        if n == 1:
            pieces.append((s, e))
            continue
        step = (e - s) / n
        pieces += [(int(s + i * step), int(s + (i + 1) * step)) for i in range(n)]
    h, w = body.shape
    out: list[Candle] = []
    for s, e in pieces:
        ys = np.nonzero(body[:, s:e].any(axis=1))[0]
        if ys.size == 0:
            continue
        up = bool(green[:, s:e].sum() >= red[:, s:e].sum())
        top, bot = int(ys.min()), int(ys.max())
        c = (s + e - 1) // 2
        cc = slice(max(c - 1, 0), min(c + 2, w))
        near = slice(max(s - 1, 0), min(e + 1, w))
        lim = max(3, e - s)
        hi = top
        while hi > 0 and tint[hi - 1, cc].any() and tint[hi - 1, near].sum() <= lim:
            hi -= 1
        lo = bot
        while lo + 1 < h and tint[lo + 1, cc].any() and tint[lo + 1, near].sum() <= lim:
            lo += 1
        # wicks are as saturated as bodies: the body is the rows where the colour is wide
        cnt = body[:, s:e].sum(axis=1)
        wide = np.nonzero(cnt >= max(2, 0.6 * (e - s)))[0]
        btop, bbot = (int(wide.min()), int(wide.max())) if wide.size else (top, top)
        o, cl = (bbot, btop) if up else (btop, bbot)
        out.append(Candle(x0 + (s + e - 1) / 2, y0 + hi, y0 + lo, y0 + o, y0 + cl, up))
    return out
