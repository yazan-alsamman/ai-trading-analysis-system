"""Exploration only: the pixel reader vs CV1's detector arm on the 90 (now exploration) shots.

    python cv1/explore/eval_pixels.py --bars bars150.json.gz --out OUTDIR [--images DIR ...]

Arms, all scored with the frozen ``cv1/score.py`` against the same 150-bar truth:
- ``det``: the CV1 detector arm as run (LLM axis), from results/per_shot.csv.
- ``det_ocr``: the same detector boxes, axis read by OCR instead of the LLM.
- ``pix``: candles read from pixels, OCR axis, then ``compute_levels`` (the truth's own rule).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import statistics
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
CV1 = HERE.parent
sys.path.insert(0, str(CV1.parent))

from chartvision.levels import Bars, compute_levels
from chartvision.pixels import fit_axis, ocr_axis, read_candles
from cv1.extract import Box, detector_levels, sides
from cv1.score import error, false_levels, truth

IMAGES = [
    Path("/mnt/project-files/chart-vision/cv1-t1"),
    Path("/mnt/project-files/chart-vision/cv1-t1b"),
]


def image(k: str, dirs: list[Path]) -> Image.Image:
    for d in dirs:
        p = d / f"{k}.jpg"
        if p.exists():
            return Image.open(p).convert("RGB")
    raise FileNotFoundError(k)


def read(im: Image.Image, det: dict):
    pa = max((b for b in det["boxes"] if b["cls"] == "plot_area"), key=lambda b: b["conf"])
    x0, y0, x1, y1 = (round(v) for v in pa["xyxy"])
    lefts: list[float] = []
    ticks = ocr_axis(im.convert("L"), (x1 + 1, y0, min(x1 + 85, im.width), y1), lefts=lefts)
    f = fit_axis(ticks)
    if f:  # the detector's box can stop short of the last candle: run up to the grid labels
        span = abs(f(y0) - f(y1)) or 1.0
        grid = [
            lx for (pr, y), lx in zip(ticks, lefts, strict=True) if abs(f(y) - pr) < 0.01 * span
        ]
        if grid:
            x1 = max(x1, int(min(grid)) - 9)
    candles = read_candles(np.asarray(im), (x0, y0, x1, y1)) if f else []
    return f, candles, (x0, y0, x1, y1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--images", type=Path, nargs="*", default=IMAGES)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    allbars = json.loads(gzip.decompress(a.bars.read_bytes()))
    dets = {r["id"]: r for r in map(json.loads, (CV1 / "results/detect_t1.jsonl").open())}
    old = {r["id"]: r for r in csv.DictReader((CV1 / "results/per_shot.csv").open())}

    rows = []
    for k in sorted(allbars):
        raw = allbars[k]
        bars = Bars(*([float(r[i]) for r in raw] for i in range(3)))
        t, atr, ref = truth(bars, 150)
        im = image(k, a.images)
        f, candles, pane = read(im, dets[k])
        row = {
            "id": k,
            "cell": old[k]["cell"],
            "set": old[k]["set"],
            "e_det": float(old[k]["e_det"]),
        }
        if f is None:
            row.update(axis=False, n=0, e_det_ocr=2.0, e_pix=2.0, false_pix=0, last_err_atr=None)
            rows.append(row)
            continue
        h = im.height
        ticks = [(f(y), y / h) for y in (pane[1] + 5, pane[3] - 5)]
        boxes = [Box(b["cls"], b["conf"], *b["xyxy"]) for b in dets[k]["boxes"]]
        p_det = detector_levels(boxes, h, ticks, ref)
        pb = Bars(
            [f(c.high) for c in candles], [f(c.low) for c in candles], [f(c.close) for c in candles]
        )
        lv = compute_levels(pb, 8)
        p_pix = sides([*lv.support, *lv.resistance], ref)
        row.update(
            axis=True,
            n=len(candles),
            e_det_ocr=error(t, p_det, atr),
            e_pix=error(t, p_pix, atr),
            false_pix=false_levels(t, p_pix, atr),
            last_err_atr=abs(pb.close[-1] - ref) / atr if candles else None,
            atr_ratio=lv.atr / atr if candles else None,
        )
        rows.append(row)

    with (a.out / "pixels_per_shot.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=sorted({k for r in rows for k in r}))
        w.writeheader()
        w.writerows(rows)
    med = {c: statistics.median(r[c] for r in rows) for c in ("e_det", "e_det_ocr", "e_pix")}
    summary = {
        "n": len(rows),
        "axis_ok": sum(r["axis"] for r in rows),
        "median": med,
        "pix_le_0.5": sum(r["e_pix"] <= 0.5 for r in rows),
        "pix_ge_1": sum(r["e_pix"] >= 1 for r in rows),
        "false_pix": sum(r["false_pix"] for r in rows),
    }
    (a.out / "pixels_summary.json").write_text(json.dumps(summary, indent=2, default=float) + "\n")
    print(json.dumps(summary, indent=2, default=float))


if __name__ == "__main__":
    main()
