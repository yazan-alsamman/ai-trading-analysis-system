"""Local train/validation FinBERT F1 experiment. Results feed notebook 11."""

import gc
import hashlib
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/sentiment"
sys.path.insert(0, str(ROOT))
for overlay in (".finbert-cuda", ".finbert-transformers"):
    if (DATA / overlay).is_dir():
        sys.path.insert(0, str(DATA / overlay))

import numpy as np
import pandas as pd
import torch
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    get_linear_schedule_with_warmup,
    set_seed,
)

from app.research.sentiment import baselines as b
from app.research.sentiment.data import load_config

SEEDS = list(range(20261118, 20261123))
RATES = (2e-5, 3e-5, 5e-5)
BATCH = 32
EPOCHS = 5
OUT = DATA / "finbert-f1-validation"
SOURCE = DATA / "model-cache" / b.FINBERT_REVISION


def fingerprint(frame):
    return hashlib.sha256(
        frame[["row_id", "headline", "label"]].to_csv(index=False).encode()
    ).hexdigest()


def run():
    train, validation = b.load_development(load_config())
    assert (
        train.row_id.is_unique
        and validation.row_id.is_unique
        and set(train.row_id).isdisjoint(validation.row_id)
    )
    with (SOURCE / "model.safetensors").open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == b.FINBERT_SHA256
    tokenizer = AutoTokenizer.from_pretrained(SOURCE, local_files_only=True)
    label_ids = json.loads((SOURCE / "config.json").read_text())["label2id"]
    labels = np.array(sorted(label_ids, key=label_ids.get))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.set_num_threads(4)
    use_amp = device.type == "cuda"

    def encode(frame):
        return tokenizer(frame.headline.tolist(), truncation=True, max_length=64)["input_ids"]

    x_train, x_val = encode(train), encode(validation)
    targets = torch.tensor(train.label.map(label_ids).tolist(), dtype=torch.long, device=device)
    weights = len(train) / (3 * targets.bincount(minlength=3).float())

    def batch_inputs(inputs, indices):
        seqs = [inputs[i] for i in indices]
        width = max(map(len, seqs))
        input_ids = torch.tensor(
            [s + [tokenizer.pad_token_id] * (width - len(s)) for s in seqs], device=device
        )
        return {"input_ids": input_ids, "attention_mask": input_ids.ne(tokenizer.pad_token_id)}

    def predict(model):
        model.eval()
        predictions = []
        with torch.inference_mode():
            for start in range(0, len(x_val), BATCH):
                indices = range(start, min(start + BATCH, len(x_val)))
                logits = model(**batch_inputs(x_val, indices)).logits
                predictions.extend(labels[logits.argmax(1).cpu().numpy()].tolist())
        return predictions

    OUT.mkdir(exist_ok=True)
    signature = dict(
        train=fingerprint(train),
        validation=fingerprint(validation),
        checkpoint=b.FINBERT_SHA256,
        script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        torch=str(torch.__version__),
        device=str(device),
    )
    print(f"{device}: train={len(train)} validation={len(validation)}", flush=True)

    def trial(rate, seed):
        folder = OUT / f"lr-{rate:g}-seed-{seed}"
        folder.mkdir(exist_ok=True)
        result_file = folder / "result.json"
        if result_file.exists():
            saved = json.loads(result_file.read_text())
            if saved["signature"] == signature:
                return saved
        set_seed(seed)
        model = AutoModelForSequenceClassification.from_pretrained(
            SOURCE, local_files_only=True
        ).to(device)
        optimizer = torch.optim.AdamW(model.parameters(), lr=rate, weight_decay=0.01, foreach=False)
        steps = math.ceil(len(train) / BATCH) * EPOCHS
        schedule = get_linear_schedule_with_warmup(optimizer, math.ceil(0.1 * steps), steps)
        scaler = torch.amp.GradScaler(device.type, enabled=use_amp, init_scale=1024)
        rng = np.random.default_rng(seed)
        history = []
        best = -1.0
        for epoch in range(1, EPOCHS + 1):
            model.train()
            order = rng.permutation(len(train))
            for start in range(0, len(order), BATCH):
                ix = order[start : start + BATCH]
                optimizer.zero_grad(set_to_none=True)
                with torch.autocast(device_type=device.type, enabled=use_amp):
                    logits = model(**batch_inputs(x_train, ix)).logits
                    loss = torch.nn.functional.cross_entropy(
                        logits, targets[ix.tolist()], weight=weights
                    )
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scale = scaler.get_scale()
                scaler.step(optimizer)
                scaler.update()
                if scaler.get_scale() >= scale:
                    schedule.step()
            predictions = predict(model)
            score = b.evaluate(validation.label, predictions)["macro_f1"]
            history.append(score)
            print(f"{rate:g} seed {seed} epoch {epoch}: macro-F1 {score:.5f}", flush=True)
            if score <= best:
                break
            best, best_epoch = score, epoch
            model.save_pretrained(folder)
            tokenizer.save_pretrained(folder)
            pd.DataFrame(
                {"row_id": validation.row_id, "label": validation.label, "prediction": predictions}
            ).to_csv(folder / "validation.csv", index=False)
        result = dict(
            rate=rate,
            seed=seed,
            best_epoch=best_epoch,
            macro_f1=best,
            history=history,
            signature=signature,
        )
        tmp = result_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(result))
        os.replace(tmp, result_file)
        return result

    def fit(rate, seed):
        result = trial(rate, seed)
        gc.collect()
        if use_amp:
            torch.cuda.empty_cache()
        return result

    grid = [fit(rate, SEEDS[0]) for rate in RATES]
    rate = max(grid, key=lambda r: r["macro_f1"])["rate"]
    final = [fit(rate, seed) for seed in SEEDS]
    (OUT / "selection.json").write_text(
        json.dumps(dict(grid=grid, final=final, rate=rate), indent=2)
    )


if __name__ == "__main__":
    run()
