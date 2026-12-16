"""CV1 runners: the two arms on one screenshot (PREREG_CV1 sections 3 and 5). Run after approval
only, once per screenshot, in list order.

LLM arm (fix 5), from ``backend/`` with the production settings and keys:

    cd backend && python ../chart-vision/cv1/arms.py llm IMAGES_DIR OUT.jsonl

It calls the production prompt directly (``app.vision.gemini.analyse``: hosted model first, then
Gemini, as deployed), language "en", no symbol or timeframe hints, and runs ``finalize`` on the
answer. The engine path (``engine.read``) is bypassed. Kept per screenshot: the model that
answered, ``PROMPT_VERSION`` and the prompt's sha256, both temperatures, the UTC time, the
finalized ``support_levels``, ``resistance_levels``, ``price_axis`` and ``last_candle``. First
answer kept; an error is logged and counts as an empty answer (no axis, no levels).

Detector arm, with the frozen ONNX file (``ultralytics`` pinned in requirements.txt):

    python cv1/arms.py detect IMAGES_DIR OUT.jsonl --onnx best.onnx

CPU, 960 px letterbox, confidence 0.25, NMS IoU 0.7. Kept: every box (class, confidence, pixels)
and the image height. Prices are made later by ``cv1.extract`` with the LLM arm's ``price_axis``.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

IMGSZ = 960
CONF = 0.25
IOU = 0.7


def images(folder: str) -> list[Path]:
    return sorted(Path(folder).glob("T1-*.jpg"))


def detect(folder: str, out: str, onnx: str) -> None:
    from ultralytics import YOLO

    model = YOLO(onnx, task="detect")
    with open(out, "w") as f:
        for path in images(folder):
            r = model.predict(str(path), imgsz=IMGSZ, conf=CONF, iou=IOU, device="cpu")[0]
            boxes = [
                {"cls": r.names[int(c)], "conf": float(p), "xyxy": [float(v) for v in xyxy]}
                for c, p, xyxy in zip(
                    r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist(), strict=True
                )
            ]
            row = {"id": path.stem, "height": r.orig_shape[0], "width": r.orig_shape[1]}
            f.write(json.dumps({**row, "boxes": boxes}) + "\n")


async def _llm(folder: str, out: str) -> None:
    sys.path.insert(0, str(Path.cwd()))
    from app.core.config import get_settings
    from app.vision import gemini, open_model
    from app.vision.images import prepare
    from app.vision.schemas import finalize

    settings = get_settings()
    meta = {
        "prompt_version": gemini.PROMPT_VERSION,
        "prompt_sha256": hashlib.sha256(gemini.prompt().encode()).hexdigest(),
        "temperature_hosted": open_model.TEMPERATURE,
        "temperature_gemini": gemini.TEMPERATURE,
    }
    with open(out, "w") as f:  # noqa: ASYNC230 - one sequential script, nothing else waits
        for path in images(folder):
            row = {"id": path.stem, "utc": datetime.now(UTC).isoformat(), **meta}
            try:
                image = prepare(path.read_bytes(), settings.chart_image_max_bytes)
                result = await gemini.analyse(image, "en")
                a = finalize(result.analysis, "en")
                row |= {
                    "model": result.model,
                    "support": a.support_levels,
                    "resistance": a.resistance_levels,
                    "price_axis": [[t.price, t.y] for t in a.price_axis],
                    "last_candle": a.last_candle.model_dump() if a.last_candle else None,
                }
            except Exception as exc:  # noqa: BLE001 - logged, counts as an empty answer
                row |= {"error": f"{type(exc).__name__}: {exc}", "support": [], "resistance": []}
                row |= {"price_axis": [], "last_candle": None}
            f.write(json.dumps(row) + "\n")
            f.flush()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("arm", choices=("llm", "detect"))
    p.add_argument("images")
    p.add_argument("out")
    p.add_argument("--onnx")
    a = p.parse_args(argv)
    if a.arm == "detect":
        detect(a.images, a.out, a.onnx)
    else:
        asyncio.run(_llm(a.images, a.out))


if __name__ == "__main__":
    main()
