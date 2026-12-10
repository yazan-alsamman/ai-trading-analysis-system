"""Draws a window of candles the way charting apps show them, and labels what is drawn.

Every image gets a random look (light or dark theme, candle colours, hollow candles, grid, size,
fonts, title, price tag, moving averages and volume as distractors, empty bars on the right,
JPEG compression and downscaling), so the model learns the chart and not one app's style.

``app=True`` also draws what a screenshot of a charting app has around and over the chart: volume
bars over the bottom of the candle pane, buy/sell price boxes and a watermark in the pane, and a
toolbar on the top and left, a range bar at the bottom and often a watchlist panel on the right.
None of it is labelled, so the model learns to look past it. With ``app=False`` (the default) the
images are exactly those of v0-v3, so their val set stays the same. The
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


def render(c: Candles, rng: np.random.Generator, precision: int = 2, app: bool = False) -> Rendered:
    n = len(c)
    bars = Bars(list(c.high), list(c.low), list(c.close))
    lv = compute_levels(bars, precision=precision + 3)
    hi_idx, lo_idx = pivot_indices(bars)

    W, H = SIZES[rng.integers(len(SIZES))]
    frame = None
    if app:  # the chart gets what is left inside the app's bars and panels
        frame = _app_frame(rng, W, H)
        W, H = frame["inner"]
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
    overlay = app and rng.random() < 0.6  # volume drawn over the candle pane, as TradingView does
    volume = volume or overlay
    vol_h = int((pane_bottom - top) * rng.uniform(0.12, 0.2)) if volume else 0
    if overlay:
        vol_h = int(vol_h * rng.uniform(1.2, 1.8))
    plot_bottom = pane_bottom if overlay else pane_bottom - vol_h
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
                fill=_mix(_jitter(rng, col, 40), bg, 0.5) if overlay else _jitter(rng, col, 40),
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
    if app:
        _app_overlays(d, rng, c, precision, fs, left, top, right, pane_bottom, (bg, text, up, down))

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

    plot = {"left": left, "top": top, "right": right, "bottom": plot_bottom}
    if frame is not None:
        img = _app_compose(img, rng, frame, fs, (bg, grid, text, up, down))
        ox, oy = frame["offset"]
        boxes = [Box(b.cls, b.x0 + ox, b.y0 + oy, b.x1 + ox, b.y1 + oy) for b in boxes]
        plot = {"left": left + ox, "top": top + oy, "right": right + ox, "bottom": plot_bottom + oy}
        W, H = img.size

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
        "plot": plot,
        "app": app,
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


def _mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(x * (1 - t) + y * t) for x, y in zip(a, b, strict=True))


def _app_frame(rng: np.random.Generator, W: int, H: int) -> dict:
    """Where the app's bars and panels go, and the size left for the chart."""
    scale = max(W, H) / 1400
    top = int(rng.integers(30, 52) * scale)
    bottom = int(rng.integers(24, 40) * scale)
    left = int(rng.integers(34, 54) * scale) if rng.random() < 0.85 else 0
    icons = int(rng.integers(30, 46) * scale) if rng.random() < 0.6 else 0
    panel = int(W * rng.uniform(0.16, 0.3)) if W > H and rng.random() < 0.7 else 0
    inner = (W - left - icons - panel, H - top - bottom)
    return {"size": (W, H), "inner": inner, "offset": (left, top), "panel": panel, "icons": icons}


WORDS = ("Indicators", "Alert", "Replay", "Save", "Trade", "Publish", "Compare", "Templates")
WATCH = ("SPX", "NDQ", "DJI", "VIX", "DXY", "AAPL", "TSLA", "BTCUSD", "EURUSD", "USOIL", "XAGUSD")
RANGES = ("1D", "5D", "1M", "3M", "6M", "YTD", "1Y", "5Y", "All")


def _icon(d: ImageDraw.ImageDraw, rng: np.random.Generator, cx: float, cy: float, r: float, col):
    kind = int(rng.integers(5))
    if kind == 0:
        d.line([(cx - r, cy + r), (cx + r, cy - r)], fill=col, width=2)
    elif kind == 1:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=2)
    elif kind == 2:
        d.line([(cx - r, cy), (cx + r, cy)], fill=col, width=2)
        d.line([(cx, cy - r), (cx, cy + r)], fill=col, width=2)
    elif kind == 3:
        for k in (-1, 0, 1):
            d.line([(cx - r, cy + k * r * 0.6), (cx + r, cy + k * r * 0.6)], fill=col, width=1)
    else:
        d.rectangle([cx - r, cy - r * 0.7, cx + r, cy + r * 0.7], outline=col, width=2)


def _app_overlays(d, rng, c: Candles, precision: int, fs, left, top, right, bottom, cols) -> None:
    """Unlabelled things an app draws inside the candle pane."""
    bg, text, up, down = cols
    font, small = _font(fs), _font(max(9, fs - 2))
    y0 = int(fs * 0.5) + fs + 6
    if rng.random() < 0.6:  # sell / buy boxes with prices
        last = float(c.close[-1])
        spread = last * float(rng.uniform(1e-5, 2e-4))
        x0 = left + 8
        for col, p in ((down, last - spread / 2), (up, last + spread / 2)):
            label = f"{p:,.{precision}f}"
            w = d.textlength(label, font=font) + 16
            d.rectangle([x0, y0, x0 + w, y0 + fs * 2.4], outline=col, width=1, fill=bg)
            d.text((x0 + 8, y0 + 3), label, fill=col, font=font)
            d.text((x0 + 8, y0 + fs + 6), rng.choice(["SELL", "BUY"]), fill=col, font=small)
            x0 += w + 20
        y0 += int(fs * 2.8)
    if rng.random() < 0.6:
        d.text((left + 8, y0), f"Vol {rng.uniform(1, 900):.2f}K", fill=text, font=small)
    if rng.random() < 0.5:  # watermark at the bottom left of the pane
        mark = str(rng.choice(["TradingView", "17 TV", "MetaTrader 5", "ChartPro", "cTrader"]))
        d.text((left + 12, bottom - fs * 2.6), mark, fill=text, font=_font(int(fs * 1.6)))


def _app_compose(img: Image.Image, rng, frame: dict, fs: int, cols) -> Image.Image:
    """Puts the chart into an app window: toolbars, range bar, icon strip and watchlist panel."""
    bg, grid, text, up, down = cols
    W, H = frame["size"]
    ox, oy = frame["offset"]
    iw, ih = img.size
    chrome = _jitter(rng, bg, 8)
    line = _jitter(rng, grid, 20)
    out = Image.new("RGB", (W, H), chrome)
    out.paste(img, (ox, oy))
    d = ImageDraw.Draw(out)
    font, small = _font(fs), _font(max(9, fs - 2))
    # top toolbar
    d.line([(0, oy - 1), (W, oy - 1)], fill=line)
    x = ox + 8
    for word in [str(rng.choice(WATCH)), str(rng.choice(["1h", "4h", "15m", "D"]))]:
        d.text((x, oy / 2 - fs / 2), word, fill=text, font=font)
        x += d.textlength(word, font=font) + fs * 2
    for word in rng.choice(WORDS, size=int(rng.integers(2, 6)), replace=False):
        if x > W * 0.8:
            break
        _icon(d, rng, x + fs * 0.5, oy / 2, fs * 0.4, text)
        d.text((x + fs * 1.3, oy / 2 - fs / 2), str(word), fill=text, font=font)
        x += d.textlength(str(word), font=font) + fs * 3
    # left toolbar
    if ox:
        d.line([(ox - 1, oy), (ox - 1, H)], fill=line)
        yy = oy + fs * 2
        while yy < H - fs * 2:
            _icon(d, rng, ox / 2, yy, ox * 0.22, text)
            yy += ox * rng.uniform(0.8, 1.1)
    # bottom range bar
    by = oy + ih
    d.line([(ox, by), (ox + iw, by)], fill=line)
    x = ox + 12
    for word in RANGES[: int(rng.integers(4, len(RANGES) + 1))]:
        d.text((x, by + (H - by) / 2 - fs / 2), word, fill=text, font=small)
        x += d.textlength(word, font=small) + fs
    d.text((ox + iw - fs * 8, by + (H - by) / 2 - fs / 2), "16:24:33 UTC", fill=text, font=small)
    # icon strip on the right edge
    if frame["icons"]:
        sx = W - frame["icons"]
        d.line([(sx, oy), (sx, H)], fill=line)
        yy = oy + fs * 2
        while yy < H - fs * 2:
            _icon(d, rng, sx + frame["icons"] / 2, yy, frame["icons"] * 0.25, text)
            yy += frame["icons"] * rng.uniform(1.1, 1.5)
    # watchlist panel
    if frame["panel"]:
        px = ox + iw
        pw = frame["panel"]
        d.line([(px, oy), (px, H)], fill=line)
        d.text((px + 12, oy + fs), "Watchlist", fill=text, font=font)
        yy = oy + fs * 3.5
        for sym in rng.choice(WATCH, size=int(rng.integers(4, 9)), replace=False):
            chg = float(rng.normal(0, 1.2))
            col = up if chg >= 0 else down
            last = float(rng.uniform(10, 60000))
            d.text((px + 12, yy), str(sym), fill=text, font=small)
            d.text((px + pw * 0.4, yy), f"{last:,.2f}", fill=col, font=small)
            d.text((px + pw * 0.75, yy), f"{chg:+.2f}%", fill=col, font=small)
            yy += fs * 1.8
        if yy < H - fs * 8:  # a quote box with a big price
            yy += fs
            d.line([(px, yy), (px + pw, yy)], fill=line)
            big = _font(int(fs * 2.2))
            col = up if rng.random() < 0.5 else down
            d.text((px + 12, yy + fs), str(rng.choice(WATCH)), fill=text, font=font)
            d.text((px + 12, yy + fs * 3), f"{rng.uniform(1, 5000):,.3f}", fill=col, font=big)
    return out
