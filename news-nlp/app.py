"""news-nlp: classify gold headlines with the frozen F2 FinBERT model (finbert-gold-v1).

PREREG_SENTIMENT §11: a separate container without torch, the ONNX export of the chosen model in
fp32, onnxruntime on CPU. Only the backend calls it (no published port).

Model folder (``MODEL_DIR``, mounted read-only):
    model.onnx       exported by export_onnx.py (with a PyTorch parity check)
    tokenizer.json   the fast tokenizer saved with the fine-tuned weights
    config.json      the Hugging Face config (id2label)
    model_info.json  written by export_onnx.py: version, hashes, parity result

Without a model the service still starts (so a deploy never fails on it) and /classify answers
503; /health says whether the model is loaded.
"""

from __future__ import annotations

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

log = logging.getLogger("news-nlp")

LABELS = ("negative", "neutral", "positive")
MAX_LEN = (
    64  # the training length (finetune.MAX_LEN); longer headlines are truncated as in training
)
MAX_BATCH = 64
MAX_CHARS = 1000


class Classifier:
    def __init__(self, folder: Path, threads: int = 1):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        config = json.loads((folder / "config.json").read_text())
        id2label = {int(k): str(v).lower() for k, v in config["id2label"].items()}
        if sorted(id2label.values()) != sorted(LABELS):
            raise ValueError(f"unexpected label map {id2label}")
        self.order = [id2label[i] for i in range(len(id2label))]
        info_file = folder / "model_info.json"
        self.info: dict[str, Any] = json.loads(info_file.read_text()) if info_file.exists() else {}
        self.version = str(self.info.get("model", "finbert-gold-v1"))

        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tokenizer.enable_truncation(max_length=MAX_LEN)
        pad_id = int(config.get("pad_token_id") or 0)
        tokenizer.enable_padding(pad_id=pad_id, pad_token=tokenizer.id_to_token(pad_id) or "[PAD]")
        self.tokenizer = tokenizer

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self.inputs = {i.name for i in self.session.get_inputs()}

    def probabilities(self, texts: list[str]) -> np.ndarray:
        """Softmax probabilities, one row per text, columns in ``LABELS`` order."""
        encodings = self.tokenizer.encode_batch(texts)
        feed = {
            "input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encodings], dtype=np.int64),
            "token_type_ids": np.array([e.type_ids for e in encodings], dtype=np.int64),
        }
        logits = self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0]
        logits = logits.astype(np.float64)
        logits -= logits.max(axis=1, keepdims=True)
        p = np.exp(logits)
        p /= p.sum(axis=1, keepdims=True)
        return p[:, [self.order.index(label) for label in LABELS]]


class ClassifyRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=MAX_BATCH)


class State:
    classifier: Classifier | None = None
    error: str | None = None


state = State()


def load(folder: Path) -> None:
    try:
        state.classifier = Classifier(folder, int(os.environ.get("NLP_THREADS", "1")))
        state.error = None
        log.warning("loaded %s from %s", state.classifier.version, folder)
    except Exception as exc:  # noqa: BLE001 - missing or broken model: keep serving /health
        state.classifier = None
        state.error = f"{type(exc).__name__}: {exc}"
        log.warning("no model loaded from %s (%s)", folder, state.error)


@asynccontextmanager
async def lifespan(_: FastAPI):
    load(Path(os.environ.get("MODEL_DIR", "/models")))
    yield


app = FastAPI(title="news-nlp", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    c = state.classifier
    return {
        "status": "ok",
        "model_loaded": c is not None,
        "model": c.version if c else None,
        "error": state.error,
    }


@app.post("/classify")
def classify(data: ClassifyRequest) -> dict:
    c = state.classifier
    if c is None:
        raise HTTPException(503, "model not loaded")
    texts = [t.strip() for t in data.texts]
    if any(not t or len(t) > MAX_CHARS for t in texts):
        raise HTTPException(422, f"every text must have 1 to {MAX_CHARS} characters")
    started = time.perf_counter()
    p = c.probabilities(texts)
    results = []
    for row in p:
        probs = {label: round(float(v), 6) for label, v in zip(LABELS, row, strict=True)}
        results.append(
            {
                "label": LABELS[int(row.argmax())],
                "probabilities": probs,
                "score": round(float(row[2] - row[0]), 6),  # P(positive) - P(negative), §11
            }
        )
    return {
        "model": c.version,
        "results": results,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
    }
