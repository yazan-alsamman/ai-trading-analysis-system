"""Check this service against the committed CV-5 arms, before it is served.

    python verify_cv5.py IMAGES_DIR best.onnx [OUT.json]

For each of the 102 CV-5 screenshots (T5-*.jpg, G5-*.jpg): the plot-area box from ``detector.py``
against the Ultralytics box in chart-vision/cv5/results/detect_*.jsonl, and the reader's prices
against read_*.jsonl. Prints the counts; writes the differences to OUT.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

import detector
from cv5_read import read

RESULTS = Path(__file__).resolve().parents[1] / "chart-vision" / "cv5" / "results"


def jsonl(name: str) -> dict:
    rows = (json.loads(line) for line in (RESULTS / name).read_text().splitlines() if line)
    return {r["id"]: r for r in rows}


def main() -> None:
    folder, model = Path(sys.argv[1]), Path(sys.argv[2])
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    det = detector.Detector(model)
    ref_boxes = {**jsonl("detect_t5.jsonl"), **jsonl("detect_g5.jsonl")}
    ref_read = {**jsonl("read_t5.jsonl"), **jsonl("read_g5.jsonl")}
    paths = sorted(folder.glob("T5-*.jpg")) + sorted(folder.glob("G5-*.jpg"))
    same_box = same_px = same_prices = 0
    diffs = []
    for path in paths:
        sid = path.stem
        box = det.plot_area_box(detector.decode(path.read_bytes()))
        areas = [b for b in ref_boxes[sid]["boxes"] if b["cls"] == "plot_area"]
        ref = max(areas, key=lambda b: b["conf"]) if areas else None
        if box is None or ref is None:
            ok = box is None and ref is None
            px = ok
            err = None
        else:
            err = max(abs(a - b) for a, b in zip(box.xyxy, ref["xyxy"], strict=True))
            ok = err < 0.05
            px = [round(v) for v in box.xyxy] == [round(v) for v in ref["xyxy"]]
        prices = read(Image.open(path), [box.as_dict()] if box else []).prices
        same = prices == ref_read[sid]["prices"]
        same_box += ok
        same_px += px
        same_prices += same
        if not (ok and same):
            diffs.append({"id": sid, "box_max_abs_px": err, "same_rounded_box": px, "prices": same})
    n = len(paths)
    print(f"plot_area within 0.05 px: {same_box}/{n}")
    print(f"plot_area same after rounding: {same_px}/{n}")
    print(f"prices equal to the committed reader arm: {same_prices}/{n}")
    if out:
        out.write_text(json.dumps({"n": n, "box": same_box, "box_rounded": same_px,
                                   "prices": same_prices, "diffs": diffs}, indent=1))  # fmt: skip


if __name__ == "__main__":
    main()
