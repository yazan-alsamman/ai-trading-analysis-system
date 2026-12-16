"""CV-5 runners (PREREG_CV5 section 5). Run after approval only, once per screenshot, in list order.

    python cv5/arms.py detect IMAGES_DIR detect.jsonl --onnx best.onnx    # as CV1 (frozen v4)
    python cv5/arms.py read IMAGES_DIR detect.jsonl read.jsonl            # the reader, no LLM
    cd backend && python ../chart-vision/cv5/arms.py llm IMAGES_DIR llm.jsonl   # as CV1
    ... --pattern "G5-*.jpg"                                              # the gold shots

The detector and LLM arms are CV1's frozen ``cv1/arms.py``, pointed at the T5 images. The reader
needs tesseract (version recorded per row) and the detector output.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import cv1.arms as base

PATTERN = ["T5-*.jpg"]  # --pattern "G5-*.jpg" for the gold shots


def images(folder: str) -> list[Path]:
    return sorted(Path(folder).glob(PATTERN[0]))


base.images = images  # CV1's runners, unchanged, on the T5 files


def tesseract_version() -> str:
    out = subprocess.run(["tesseract", "--version"], capture_output=True, text=True, check=False)
    return (out.stdout or out.stderr).splitlines()[0].strip()


def read_arm(folder: str, detect_jsonl: str, out: str) -> None:
    from PIL import Image

    from cv5.read import read

    dets = {r["id"]: r for r in map(json.loads, Path(detect_jsonl).read_text().splitlines())}
    version = tesseract_version()
    with open(out, "w") as f:
        for path in images(folder):
            r = read(Image.open(path), dets[path.stem]["boxes"])
            row = {
                "id": path.stem,
                "utc": datetime.now(UTC).isoformat(),
                "tesseract": version,
                "prices": r.prices,
                "axis": r.axis,
                "candles": r.candles,
                "last_close": r.last_close,
                "atr": r.atr,
            }
            f.write(json.dumps(row) + "\n")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("arm", choices=("llm", "detect", "read"))
    p.add_argument("images")
    p.add_argument("out", nargs="+")
    p.add_argument("--onnx")
    p.add_argument("--pattern", default=PATTERN[0])
    a = p.parse_args(argv)
    PATTERN[0] = a.pattern
    if a.arm == "detect":
        base.detect(a.images, a.out[0], a.onnx)
    elif a.arm == "read":
        read_arm(a.images, a.out[0], a.out[1])
    else:
        asyncio.run(base._llm(a.images, a.out[0]))


if __name__ == "__main__":
    main()
