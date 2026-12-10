"""chart-reader: support and resistance prices from a chart screenshot, without an LLM.

The CV-5 reader (chart-vision/PREREG_CV5.md, H-CV5 supported 2026-12-10): the v4 detector's plot
area (``detector.py``, onnxruntime), then the frozen ``cv5_read.read`` (tesseract OCR of the
price axis, candles by colour, ``compute_levels``). ``chartvision/`` and ``cv5_read.py`` are byte
copies of the frozen files (tests/test_frozen.py checks their hashes).

Only the backend calls it (no published port), and only when the platform has no candles for
the chart (the levels engine was skipped). Without the model the service still starts, so a
deploy never fails on it, and /read answers 503; /health says whether the model is loaded.

The model (v4 ``best.onnx``) is never in the image or the repository: it is mounted read-only
at ``MODEL_DIR`` and refused unless its sha256 is the frozen one.
"""

from __future__ import annotations

import io
import logging
import math
import os
import shutil
import subprocess
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from PIL import Image

import detector
from cv5_read import read

log = logging.getLogger("chart-reader")

MAX_BYTES = 6_000_000
MAX_PIXELS = 40_000_000
MAX_PER_SIDE = 3  # cv1.extract.MAX_PER_SIDE
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
VERSION = "cv5-reader/1"


def sides(prices: list[float], ref: float) -> tuple[list[float], list[float]]:
    """Prices split around ``ref``, nearest first, at most 3 each (as cv1.extract.sides)."""
    clean = [p for p in prices if p is not None and math.isfinite(p) and p > 0]
    below = sorted((p for p in clean if p < ref), key=lambda p: ref - p)
    above = sorted((p for p in clean if p > ref), key=lambda p: p - ref)
    return below[:MAX_PER_SIDE], above[:MAX_PER_SIDE]


class State:
    detector: detector.Detector | None = None
    error: str | None = None
    tesseract: str | None = None


state = State()


def load(folder: Path) -> None:
    try:
        state.detector = detector.Detector(
            folder / "best.onnx", int(os.environ.get("READER_THREADS", "1"))
        )
        state.error = None
        log.warning("loaded the v4 detector from %s", folder)
    except Exception as exc:  # noqa: BLE001 - missing or wrong model: keep serving /health
        state.detector = None
        state.error = f"{type(exc).__name__}: {exc}"
        log.warning("no model loaded from %s (%s)", folder, state.error)
    if shutil.which("tesseract"):
        out = subprocess.run(
            ["tesseract", "--version"], check=False, capture_output=True, text=True
        )
        state.tesseract = ((out.stdout or out.stderr).splitlines() or [""])[0]


@asynccontextmanager
async def lifespan(_: FastAPI):
    load(Path(os.environ.get("MODEL_DIR", "/models")))
    yield


app = FastAPI(title="chart-reader", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "model_loaded": state.detector is not None,
        "version": VERSION,
        "tesseract": state.tesseract,
        "error": state.error,
    }


@app.post("/read")
async def read_chart(request: Request) -> dict:
    """The raw image bytes in the body (PNG, JPEG or WebP)."""
    d = state.detector
    if d is None:
        raise HTTPException(503, "model not loaded")
    data = await request.body()
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(413, f"the image must have 1 to {MAX_BYTES} bytes")
    # sync work in the threadpool; one worker and one thread, as measured (cv5/bench_serving.py)
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(_read, d, data)


def _read(d: detector.Detector, data: bytes) -> dict:
    started = time.perf_counter()
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PIXELS:
            raise HTTPException(422, "the image has too many pixels")
        image.load()
        bgr = detector.decode(data)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(422, f"the image cannot be read: {exc}"[:200]) from None
    box = d.plot_area_box(bgr)
    reading = read(image, [box.as_dict()] if box else [])
    support, resistance = (
        sides(reading.prices, reading.last_close) if reading.last_close else ([], [])
    )
    return {
        "version": VERSION,
        "plot_area": box.as_dict() if box else None,
        "axis": reading.axis,
        "candles": reading.candles,
        "last_close": reading.last_close,
        "atr": reading.atr,
        "prices": reading.prices,
        "support": support,
        "resistance": resistance,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
    }
