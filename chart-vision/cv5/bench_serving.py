"""CV-5 serving cost (PREREG_CV5 section 6): time the whole reader per screenshot, one thread.

    OMP_NUM_THREADS=1 python cv5/bench_serving.py IMAGES_DIR best.onnx OUT.json

Per image, timed together: the v4 detector (``cv1.arms`` settings: CPU, 960 px, conf 0.25,
IoU 0.7) and the frozen reader ``cv5.read.read`` (OCR + candles + levels). The model is loaded
once before timing, as a server would. The first 3 images warm up and are not counted. It also
checks that the levels equal the committed reader arm's, so the timed code is the tested code.
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from cv1.arms import CONF, IMGSZ, IOU
from cv5.read import read

WARMUP = 3


def main() -> None:
    folder, onnx, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    import torch
    from PIL import Image
    from ultralytics import YOLO

    torch.set_num_threads(1)
    model = YOLO(onnx, task="detect")
    ref = {}
    for f in ("read_t5.jsonl", "read_g5.jsonl"):
        for line in (HERE / "results" / f).read_text().splitlines():
            r = json.loads(line)
            ref[r["id"]] = r["prices"]
    paths = sorted(folder.glob("T5-*.jpg")) + sorted(folder.glob("G5-*.jpg"))
    times, same = [], 0
    for i, path in enumerate(paths):
        t0 = time.perf_counter()
        r = model.predict(
            str(path), imgsz=IMGSZ, conf=CONF, iou=IOU, device="cpu", verbose=False
        )[0]
        boxes = [
            {"cls": r.names[int(c)], "conf": float(p), "xyxy": [float(v) for v in xyxy]}
            for c, p, xyxy in zip(
                r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist()
            )
        ]
        reading = read(Image.open(path), boxes)
        dt = time.perf_counter() - t0
        same += reading.prices == ref[path.stem]
        if i >= WARMUP:
            times.append(dt)
    times.sort()
    q = lambda p: times[min(len(times) - 1, round(p * (len(times) - 1)))]
    tv = subprocess.run(
        ["tesseract", "--version"], capture_output=True, text=True, check=False
    )
    res = {
        "n_timed": len(times),
        "p50_s": statistics.median(times),
        "p95_s": q(0.95),
        "max_s": times[-1],
        "mean_s": statistics.mean(times),
        "requirement_p95_le_1_5s": q(0.95) <= 1.5,
        "levels_equal_committed_reader": f"{same}/{len(paths)}",
        "tesseract": (tv.stdout or tv.stderr).splitlines()[0],
        "threads": {
            "torch": torch.get_num_threads(),
            "OMP": os.environ.get("OMP_NUM_THREADS"),
        },
        "cpu": Path("/proc/cpuinfo")
        .read_text()
        .split("model name")[1]
        .split("\n")[0]
        .strip(": "),
    }
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
