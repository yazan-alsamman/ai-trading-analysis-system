"""Draws a window of candles the way charting apps show them, and labels what is drawn.

Every image gets a random look (light or dark theme, candle colours, hollow candles, grid, size,
fonts, title, price tag, moving averages and volume as distractors, empty bars on the right,
JPEG compression and downscaling), so the model learns the chart and not one app's style. The
labels come from ``levels.py`` on exactly the bars drawn, mapped to pixels with the same scale
the drawing used, so they are exact by construction.

Classes (YOLO ids):
    0 swing_high   the tip of a confirmed swing high (PIVOT bars lower on each side)
    1 swing_low    the tip of a confirmed swing low
    2 support      a support level of compute_levels, as a band of ZONE_ATR x ATR around it
    3 resistance   a resistance level, the same way
    4 last_candle  the newest candle, wick to wick
    5 plot_area    the candle pane (no axes, no volume pane): with two read axis labels this maps
                   any pixel back to a price
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from chartvision.data import TF_LABEL, Candles
from chartvision.levels import ZONE_ATR, Bars, compute_levels, ema, pivot_indices

CLASSES = ("swing_high", "swing_low", "support", "resistance", "last_candle", "plot_area")
SIZES = (
    (1280, 720),
    (1366, 768),
    (1600, 900),
    (1920, 1080),
    (1440, 900),
    (1080, 1350),
    (900, 1600),
)
# (background, grid, text, up, down); colours are jittered per image
THEMES = (
    ((255, 255, 255), (240, 243, 250), (19, 23, 34), (38, 166, 154), (239, 83, 80)),
    ((19, 23, 34), (42, 46, 57), (178, 181, 190), (38, 166, 154), (239, 83, 80)),
    ((0, 0, 0), (40, 40, 40), (220, 220, 220), (0, 200, 0), (230, 230, 230)),
    ((255, 255, 255), (230, 230, 230), (0, 0, 0), (8, 153, 129), (242, 54, 69)),
    ((24, 26, 32), (43, 47, 54), (200, 200, 200), (14, 203, 129), (246, 70, 93)),
    ((250, 250, 245), (225, 225, 215), (40, 40, 40), (34, 139, 34), (200, 30, 30)),
    ((13, 17, 23), (33, 38, 45), (160, 170, 180), (60, 120, 216), (220, 80, 60)),
)
BROKERS = ("", "FXPRO", "OANDA", "ICMARKETS", "PEPPERSTONE", "FOREXCOM", "BINANCE", "MT5")


@dataclass
class Box:
    cls: int
    x0: float
    y0: float
    x1: float
    y1: float

    def yolo(self, w: int, h: int) -> str:
        x0, x1 = max(0.0, min(self.x0, self.x1)), min(float(w), max(self.x0, self.x1))
        y0, y1 = max(0.0, min(self.y0, self.y1)), min(float(h), max(self.y0, self.y1))
        cx, cy = (x0 + x1) / 2 / w, (y0 + y1) / 2 / h
        return f"{self.cls} {cx:.6f} {cy:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}"


@dataclass
class Rendered:
    image: Image.Image
    boxes: list[Box]
    meta: dict


def _jitter(rng: np.random.Generator, c: tuple[int, int, int], amount: int = 18) -> tuple:
    return tuple(int(np.clip(v + rng.integers(-amount, amount + 1), 0, 255)) for v in c)


def _font(size: int) -> ImageFont.ImageFont:
    return ImageFont.load_default(size=size)


def nice_step(span: float, ticks: int) -> float:
    raw = span / max(ticks, 1)
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def _decimals(step: float) -> int:
    return max(
        0,
        -math.floor(math.log10(step))
        + (1 if step / 10 ** math.floor(math.log10(step)) == 2.5 else 0),
    )


def _time_text(ts_ns: int, timeframe: str) -> str:
    t = datetime.fromtimestamp(ts_ns / 1e9, tz=UTC)
    return t.strftime("%d %b") if timeframe in ("4h", "D1") else t.strftime("%H:%M")


def render(c: Candles, rng: np.random.Generator, precision: int = 2) -> Rendered:
    n = len(c)
    bars = Bars(list(c.high), list(c.low), list(c.close))
    lv = compute_levels(bars, precision=precision + 3)
    hi_idx, lo_idx = pivot_indices(bars)

    W, H = SIZES[rng.integers(len(SIZES))]
    bg, grid, text, up, down = (_jitter(rng, x) for x in THEMES[rng.integers(len(THEMES))])
    hollow_up = rng.random() < 0.15
    fs = int(rng.integers(11, 17) * max(W, H) / 1400) + 2
    font, small = _font(fs), _font(max(9, fs - 2))

    lo_p, hi_p = float(c.low.min()), float(c.high.max())
    pad = (hi_p - lo_p) * rng.uniform(0.04, 0.15)
    lo_p, hi_p = lo_p - pad, hi_p + pad

    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    sample = f"{hi_p:,.{precision}f}"
    axis_w = int(d.textlength(sample, font=font)) + int(rng.integers(10, 24))
    left = int(rng.integers(0, 12))
    top = int(fs * rng.uniform(2.0, 4.0))
    bottom = fs + int(rng.integers(10, 20))
    right = W - axis_w
    pane_bottom = H - bottom
    volume = rng.random() < 0.3
    vol_h = int((pane_bottom - top) * rng.uniform(0.12, 0.2)) if volume else 0
    plot_bottom = pane_bottom - vol_h
    offset = int(rng.integers(0, max(1, int(n * 0.15))))
    step = (right - left) / (n + offset)
    body = max(1.0, step * rng.uniform(0.5, 0.8))

    def y(p: float) -> float:
        return top + (hi_p - p) / (hi_p - lo_p) * (plot_bottom - top)

    def x(i: int) -> float:
        return left + (i + 0.5) * step

    # grid and price axis
    tick = nice_step(hi_p - lo_p, int(rng.integers(5, 11)))
    dec = max(precision if tick < 1 else 0, _decimals(tick))
    p = math.ceil(lo_p / tick) * tick
    show_grid = rng.random() < 0.8
    while p < hi_p:
        yy = y(p)
        if show_grid:
            d.line([(left, yy), (right, yy)], fill=grid, width=1)
        d.text((right + 6, yy - fs / 2), f"{p:,.{dec}f}", fill=text, font=font)
        p += tick
    every = max(1, n // int(rng.integers(4, 9)))
    for i in range(0, n, every):
        if show_grid:
            d.line([(x(i), top), (x(i), pane_bottom)], fill=grid, width=1)
        d.text(
            (max(left + 2, x(i) - fs), pane_bottom + 4),
            _time_text(int(c.ts[i]), c.timeframe),
            fill=text,
            font=small,
        )
    d.line([(right, top), (right, H)], fill=_jitter(rng, grid, 30), width=1)

    # distractors under the candles
    if rng.random() < 0.4:
        for length in rng.choice(
            [9, 20, 50, 100, 200], size=int(rng.integers(1, 3)), replace=False
        ):
            e = ema(list(c.close), int(length))
            col = tuple(int(v) for v in rng.integers(40, 256, 3))
            d.line([(x(i), y(v)) for i, v in enumerate(e)], fill=col, width=int(rng.integers(1, 3)))
    if volume:
        r = c.high - c.low
        vmax = float(r.max()) or 1.0
        for i in range(n):
            col = up if c.close[i] >= c.open[i] else down
            hh = r[i] / vmax * vol_h * rng.uniform(0.6, 1.0)
            d.rectangle(
                [x(i) - body / 2, pane_bottom - hh, x(i) + body / 2, pane_bottom],
                fill=_jitter(rng, col, 40),
            )

    # candles
    wick = max(1, round(step * 0.12))
    for i in range(n):
        o, h, lo, cl = c.open[i], c.high[i], c.low[i], c.close[i]
        col = up if cl >= o else down
        d.line([(x(i), y(h)), (x(i), y(lo))], fill=col, width=wick)
        y0, y1 = sorted((y(o), y(cl)))
        y1 = max(y1, y0 + 1)
        if cl >= o and hollow_up:
            d.rectangle([x(i) - body / 2, y0, x(i) + body / 2, y1], fill=bg, outline=col)
        else:
            d.rectangle([x(i) - body / 2, y0, x(i) + body / 2, y1], fill=col)

    # last price line and tag
    last_col = up if c.close[-1] >= c.open[-1] else down
    if rng.random() < 0.8:
        yy = y(float(c.close[-1]))
        for xx in range(left, right, 8):
            d.line([(xx, yy), (min(xx + 4, right), yy)], fill=last_col, width=1)
        d.rectangle([right, yy - fs * 0.7, W, yy + fs * 0.7], fill=last_col)
        d.text((right + 6, yy - fs / 2), f"{c.close[-1]:,.{precision}f}", fill=bg, font=font)

    # title
    parts = [c.symbol.replace("XAUUSD", rng.choice(["XAUUSD", "GOLD", "XAU/USD"]))]
    parts.append(TF_LABEL.get(c.timeframe, c.timeframe))
    broker = BROKERS[rng.integers(len(BROKERS))]
    if broker:
        parts.append(broker)
    title = rng.choice([" · ", ", ", " "]).join(parts)
    if rng.random() < 0.5:
        title += (
            f"   O{c.open[-1]:.{precision}f} H{c.high[-1]:.{precision}f} "
            f"L{c.low[-1]:.{precision}f} C{c.close[-1]:.{precision}f}"
        )
    d.text((left + 8, int(fs * 0.5)), title, fill=text, font=font)

    # labels
    boxes: list[Box] = [Box(5, left, top, right, plot_bottom)]
    tip = max(8.0, body + 4)
    for i in hi_idx:
        boxes.append(Box(0, x(i) - tip / 2, y(c.high[i]) - 4, x(i) + tip / 2, y(c.high[i]) + tip))
    for i in lo_idx:
        boxes.append(Box(1, x(i) - tip / 2, y(c.low[i]) - tip, x(i) + tip / 2, y(c.low[i]) + 4))
    px_per_price = (plot_bottom - top) / (hi_p - lo_p)
    half = max(3.0, ZONE_ATR * lv.atr * px_per_price)
    for cls, prices in ((2, lv.support), (3, lv.resistance)):
        for level in prices:
            boxes.append(Box(cls, left, y(level) - half, right, y(level) + half))
    boxes.append(
        Box(
            4, x(n - 1) - body / 2 - 3, y(c.high[-1]) - 3, x(n - 1) + body / 2 + 3, y(c.low[-1]) + 3
        )
    )

    # degrade like a screenshot sent from a phone
    scale = rng.uniform(0.6, 1.0) if rng.random() < 0.5 else 1.0
    if scale < 1.0:
        img = img.resize((int(W * scale), int(H * scale)), Image.BILINEAR)
    if rng.random() < 0.7:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=int(rng.integers(40, 96)))
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")

    meta = {
        "symbol": c.symbol,
        "timeframe": c.timeframe,
        "bars": n,
        "first_utc": datetime.fromtimestamp(int(c.ts[0]) / 1e9, tz=UTC).isoformat(),
        "last_utc": c.end_time().isoformat(),
        "size": [W, H],
        "scale": scale,
        # pixel y (at the drawn size) = top + (price_top - price) * px_per_price
        "plot": {"left": left, "top": top, "right": right, "bottom": plot_bottom},
        "price_top": hi_p,
        "price_bottom": lo_p,
        "levels": {
            "atr": lv.atr,
            "support": lv.support,
            "resistance": lv.resistance,
            "last_close": lv.last_close,
        },
        "swing_high_idx": hi_idx,
        "swing_low_idx": lo_idx,
    }
    return Rendered(img, boxes, meta)
