"""The v4 detector's plot-area box with onnxruntime alone (no torch, no Ultralytics package).

PREREG_CV5 ran the detector through ``ultralytics==8.3.240`` (``YOLO(best.onnx).predict(path,
imgsz=960, conf=0.25, iou=0.7)``). The reader only uses the ``plot_area`` box with the highest
confidence, so this module reproduces exactly that box and nothing else:

1. Decode the upload with OpenCV (BGR), as Ultralytics' ``cv2.imread`` does.
2. Letterbox to the model's input: scale ``r = min(H / h, W / w)``, ``cv2.resize`` INTER_LINEAR
   to ``(round(w r), round(h r))``, pad with 114 centred (``round(d - 0.1)`` before,
   ``round(d + 0.1)`` after). A model with a dynamic input is padded only to a multiple of the
   stride (Ultralytics' ``auto``), as ``predict`` does for it.
3. BGR to RGB, HWC to CHW, float32 / 255.
4. Output ``(1, 4 + nc, N)``: each anchor's class is its highest score, kept when ``> conf``.
   The best ``plot_area`` anchor is the box Ultralytics returns first for that class: class-aware
   NMS never removes the highest-scoring box of a class, so no NMS is needed for it.
5. ``xywh`` to ``xyxy``, minus the padding, divided by ``r``, clipped to the image.

The model file is checked against ``EXPECTED_SHA256`` (the frozen v4 ``best.onnx``) before it is
loaded: any other file is refused.
"""

from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

EXPECTED_SHA256 = "102e1b643f7a53442e17588a287a71346be09874ae7b7afadf37fe72af2e1782"
IMGSZ = 960  # cv1.arms.IMGSZ
CONF = 0.25  # cv1.arms.CONF
STRIDE = 32
PAD = 114


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


@dataclass(frozen=True)
class Box:
    cls: str
    conf: float
    xyxy: tuple[float, float, float, float]

    def as_dict(self) -> dict:
        return {"cls": self.cls, "conf": self.conf, "xyxy": list(self.xyxy)}


def letterbox(img: np.ndarray, shape: tuple[int, int], auto: bool) -> tuple[np.ndarray, float]:
    """Ultralytics ``LetterBox(shape, auto=auto, stride=32)`` on one BGR image."""
    h, w = img.shape[:2]
    r = min(shape[0] / h, shape[1] / w)
    new_w, new_h = round(w * r), round(h * r)
    dw, dh = shape[1] - new_w, shape[0] - new_h
    if auto:
        dw, dh = dw % STRIDE, dh % STRIDE
    dw, dh = dw / 2, dh / 2
    if (w, h) != (new_w, new_h):
        img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    top, bottom = round(dh - 0.1), round(dh + 0.1)
    left, right = round(dw - 0.1), round(dw + 0.1)
    img = cv2.copyMakeBorder(img, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(PAD,) * 3)
    return img, r


def decode(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("the image cannot be decoded")
    return img


class Detector:
    def __init__(self, model: Path, threads: int = 1, check_hash: bool = True):
        import onnxruntime as ort

        if check_hash:
            got = sha256(model)
            if got != EXPECTED_SHA256:
                raise ValueError(f"{model} is not the frozen v4 model (sha256 {got})")
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        meta = self.session.get_modelmeta().custom_metadata_map
        names = ast.literal_eval(meta["names"])  # Ultralytics writes the class map here
        self.names = {int(k): str(v) for k, v in names.items()}
        self.plot_area = next(k for k, v in self.names.items() if v == "plot_area")
        inp = self.session.get_inputs()[0]
        self.input = inp.name
        hw = inp.shape[2:]
        self.dynamic = not all(isinstance(v, int) for v in hw)
        self.shape = (IMGSZ, IMGSZ) if self.dynamic else (int(hw[0]), int(hw[1]))

    def plot_area_box(self, bgr: np.ndarray) -> Box | None:
        """The highest-confidence ``plot_area`` box in image pixels, or None."""
        h, w = bgr.shape[:2]
        img, r = letterbox(bgr, self.shape, auto=self.dynamic)
        x = np.ascontiguousarray(img[..., ::-1].transpose(2, 0, 1))[None].astype(np.float32) / 255
        out = self.session.run(None, {self.input: x})[0][0]  # (4 + nc, N)
        scores = out[4:]
        best_cls = scores.argmax(0)
        best = scores.max(0)
        mask = (best > CONF) & (best_cls == self.plot_area)
        if not mask.any():
            return None
        i = int(np.flatnonzero(mask)[best[mask].argmax()])
        cx, cy, bw, bh = (float(v) for v in out[:4, i])
        pad_x = round((x.shape[3] - w * r) / 2 - 0.1)
        pad_y = round((x.shape[2] - h * r) / 2 - 0.1)
        x0 = min(max((cx - bw / 2 - pad_x) / r, 0.0), w)
        y0 = min(max((cy - bh / 2 - pad_y) / r, 0.0), h)
        x1 = min(max((cx + bw / 2 - pad_x) / r, 0.0), w)
        y1 = min(max((cy + bh / 2 - pad_y) / r, 0.0), h)
        return Box("plot_area", float(best[i]), (x0, y0, x1, y1))
