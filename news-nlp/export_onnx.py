"""One-off: export the frozen F2 weights to ONNX (fp32) and check parity with PyTorch.

Runs on the server in a throwaway container that has torch (docs/news-nlp.md), never in the
news-nlp image:

    python export_onnx.py --weights /work/f2 --out /models --seed 20261118

``--weights`` holds the Hugging Face folder saved by finetune.py (model.safetensors, config.json,
tokenizer.json, tokenizer_config.json). Writes model.onnx, tokenizer.json, config.json and
model_info.json to ``--out``. Fails (exit 1, nothing written) when the largest absolute
probability difference between ONNX and PyTorch is 1e-4 or more (PREREG_SENTIMENT §11).
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

MAX_LEN = 64
TOLERANCE = 1e-4
# Parity inputs: written for this check (not from any dataset), short and long, with and without
# truncation. PREREG §11 also names the test headlines; that run needs the data and is separate.
PARITY_TEXTS = [
    "Gold rises as dollar weakens after soft US jobs data",
    "Gold falls to two-week low as Treasury yields climb",
    "Gold steady ahead of Fed decision",
    "Gold prices little changed in quiet holiday trade",
    "Bullion jumps 2% as safe-haven demand surges on Middle East tensions",
    "Gold slips as strong US retail sales lift rate-hike bets",
    "Spot gold hits record high above $2,500 an ounce",
    "Gold extends losses for third straight session",
    "Gold edges higher on weaker dollar, investors await CPI",
    "Gold drops as risk appetite returns to equity markets",
    "Central bank gold buying hits record in first quarter",
    "SPDR Gold Trust holdings fall 0.5% on Tuesday",
    "Gold flat as traders weigh mixed economic signals",
    "Gold futures settle lower after hawkish Fed minutes",
    "Gold climbs as inflation fears boost hedging demand",
    "Gold tumbles below key support as dollar rallies",
    "India's gold imports rise sharply in October",
    "Gold rebounds from early losses on bargain hunting",
    "Gold under pressure as US dollar index climbs to one-month high",
    "Gold gains as geopolitical worries persist; silver also up",
    "gold",
    "Gold",
    "XAU/USD",
    "Gold prices rise",
    "Gold prices fall",
    "Gold prices unchanged",
    "Gold rallies, gold rallies, gold rallies " * 8,
    (
        "Gold falls as dollar firms; traders now focus on payrolls, inflation, retail sales, PMI "
        "data, central bank speeches and geopolitical headlines from several regions this week"
    ),
    "Gold eases 0.3% to $1,912.40 an ounce by 0830 GMT",
    "Gold set for weekly gain as rate-cut hopes grow",
    "Gold set for weekly loss as rate-cut hopes fade",
    "Palladium surges while gold holds steady",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    import onnxruntime as ort
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--candidate", default="F2")
    ap.add_argument("--rate", default="5e-05")
    ap.add_argument("--version", default="finbert-gold-v1")
    args = ap.parse_args()

    tokenizer = AutoTokenizer.from_pretrained(args.weights)
    model = AutoModelForSequenceClassification.from_pretrained(args.weights, dtype=torch.float32)
    model.eval()

    enc = tokenizer(
        PARITY_TEXTS, truncation=True, max_length=MAX_LEN, padding=True, return_tensors="pt"
    )
    names = ["input_ids", "attention_mask", "token_type_ids"]
    with torch.no_grad():
        torch_p = torch.softmax(model(**{k: enc[k] for k in names}).logits.float(), -1).numpy()

    labels = [model.config.id2label[i].lower() for i in range(model.config.num_labels)]
    with tempfile.TemporaryDirectory() as tmp:
        onnx_file = Path(tmp) / "model.onnx"
        axes = {0: "batch", 1: "sequence"}
        # trace with a tiny input (2 x 8 tokens): the graph is the same, the peak memory is not
        dummy = tokenizer(
            PARITY_TEXTS[:2], truncation=True, max_length=8, padding=True, return_tensors="pt"
        )
        torch.onnx.export(
            model,
            (dummy["input_ids"], dummy["attention_mask"], dummy["token_type_ids"]),
            str(onnx_file),
            input_names=names,
            output_names=["logits"],
            dynamic_axes={**{n: axes for n in names}, "logits": {0: "batch"}},
            opset_version=17,
            do_constant_folding=True,
            dynamo=False,
        )
        del model, dummy  # free the PyTorch copy before onnxruntime loads its own
        gc.collect()
        options = ort.SessionOptions()
        options.enable_cpu_mem_arena = False
        session = ort.InferenceSession(str(onnx_file), options, providers=["CPUExecutionProvider"])
        feed = {n: enc[n].numpy().astype(np.int64) for n in names}
        logits = session.run(None, feed)[0].astype(np.float64)
        logits -= logits.max(axis=1, keepdims=True)
        onnx_p = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
        # one at a time too (no padding), as single headlines arrive from the endpoint
        single = 0.0
        for i, text in enumerate(PARITY_TEXTS):
            e = tokenizer([text], truncation=True, max_length=MAX_LEN, return_tensors="np")
            lg = session.run(None, {n: e[n].astype(np.int64) for n in names})[0][0]
            p = np.exp(lg - lg.max()) / np.exp(lg - lg.max()).sum()
            single = max(single, float(np.abs(p - torch_p[i]).max()))
        diff = max(float(np.abs(onnx_p - torch_p).max()), single)
        agree = int((onnx_p.argmax(1) == torch_p.argmax(1)).sum())
        print(
            f"parity: max |p_onnx - p_torch| = {diff:.2e} on {len(PARITY_TEXTS)} texts; "
            f"labels agree {agree}/{len(PARITY_TEXTS)}"
        )
        if diff >= TOLERANCE:
            print(f"FAILED: parity {diff:.2e} >= {TOLERANCE}", file=sys.stderr)
            return 1

        args.out.mkdir(parents=True, exist_ok=True)
        shutil.copy(onnx_file, args.out / "model.onnx")
    for name in ("tokenizer.json", "config.json"):
        shutil.copy(args.weights / name, args.out / name)
    info = {
        "model": args.version,
        "candidate": args.candidate,
        "rate": args.rate,
        "seed": args.seed,
        "max_length": MAX_LEN,
        "labels": labels,
        "weights_sha256": sha256(args.weights / "model.safetensors"),
        "onnx_sha256": sha256(args.out / "model.onnx"),
        "parity_max_abs_diff": diff,
        "parity_texts": len(PARITY_TEXTS),
        "torch": torch.__version__,
        "onnxruntime": ort.__version__,
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (args.out / "model_info.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
