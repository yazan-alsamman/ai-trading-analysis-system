"""CV-5 reader and truth (PREREG_CV5 sections 3-5). OCR itself is not run here (no tesseract)."""

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from chartvision.levels import Bars
from chartvision.pixels import fit_axis, read_candles
from cv5.score import decimals, median_ci, precision, supported

ROOT = Path(__file__).resolve().parent.parent
GREEN, RED = (8, 153, 129), (242, 54, 69)


def test_axis_drops_last_price_and_crosshair_labels():
    grid = [(3040.0, 74.2), (3020.0, 115.5), (2980.0, 198.2), (2960.0, 239.5), (2940.0, 281.2)]
    noise = [(920.0, 300.0), (2.0, 120.0)]  # OCR misreads (the last-price label lies on the line)
    f = fit_axis(grid + noise)
    assert f(74.2) == pytest.approx(3040, abs=0.5)
    assert f(281.2) == pytest.approx(2940, abs=0.5)
    assert fit_axis(grid[:2] + noise) is None  # fewer than 3 agreeing labels


def chart(candles, size=(400, 300)):  # pane at (0, 0)
    im = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(im)
    for x, hi, top, bot, lo, up in candles:
        c = GREEN if up else RED
        d.line([(x, hi), (x, lo)], fill=c)
        d.rectangle([x - 2, top, x + 2, bot], fill=c)
    d.line([(0, 150), (size[0], 150)], fill=RED)  # a last-price line across the pane
    return im


def test_candles_read_from_colour():
    rng = np.random.default_rng(1)
    truth = []
    for i in range(40):
        x = 20 + i * 8
        top = int(rng.integers(125, 240))  # below the masked legend corner
        bot = top + int(rng.integers(3, 30))
        truth.append(
            (
                x,
                top - int(rng.integers(1, 15)),
                top,
                bot,
                bot + int(rng.integers(1, 15)),
                i % 3 != 0,
            )
        )
    got = read_candles(np.asarray(chart(truth)), (0, 0, 400, 300))
    assert len(got) == 40
    for c, (x, hi, top, bot, lo, up) in zip(got, truth, strict=True):
        assert c.x == pytest.approx(x, abs=1)
        assert abs(c.high - hi) <= 1 and abs(c.low - lo) <= 1
        assert c.up == up
        assert abs(c.close - (top if up else bot)) <= 1


def test_precision_from_archive_values():
    assert decimals(0.5123) == 4
    assert decimals(102345.0) == 0
    assert precision(Bars([1.2345, 1.3], [1.1, 1.2], [1.15, 1.25])) == 4


def test_gate_needs_both_conditions():
    good = [0.2] * 50 + [0.4] * 40
    assert median_ci(good)[1] <= 0.5
    assert supported(0.01, good)
    assert not supported(0.2, good)
    assert not supported(0.01, [0.45] * 45 + [0.7] * 45)


def test_list_regenerates():
    sys.path.insert(0, str(ROOT / "cv5"))
    import make_list

    rows = make_list.rows()
    assert len(rows) == 96 and rows[0]["id"] == "T5-01"
    text = (ROOT / "cv5" / "t1_list.csv").read_bytes()
    assert hashlib.sha256(text).hexdigest() == (
        "c55aeb54b5e0993a09808f3fe4b9d096b08eb82d012c64b63a615162e2402554"
    )


def test_gold_list_regenerates_and_avoids_cv1_windows():
    sys.path.insert(0, str(ROOT / "cv5"))
    from datetime import timedelta

    import make_list

    rows = make_list.rows_gold()
    assert [r["id"] for r in rows] == [f"G5-{i:02d}" for i in range(1, 7)]
    cv1 = [u for s, f, u in make_list.cv1_shots() if s == "PAXGUSDT" and f == "4h"]
    for r in rows:
        t = make_list.when(r["last_bar_utc"])
        assert all(abs(t - u) >= timedelta(hours=4 * 150) for u in cv1)
    text = (ROOT / "cv5" / "gold_list.csv").read_bytes()
    assert hashlib.sha256(text).hexdigest() == (
        "b6e7895d3659dbc323a9c0799a1881d3be3bd895edcc21436c203363cae31dfe"
    )
