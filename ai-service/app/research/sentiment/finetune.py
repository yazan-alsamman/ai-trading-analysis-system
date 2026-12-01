"""Fine-tuned candidates F1, F2 and D1 (PREREG_SENTIMENT.md §4.2, §12.4) on train / validation.

    python -m app research sentiment pin deberta           # fetch + pin a checkpoint
    python -m app research sentiment finetune F1 [--smoke] # learning-rate grid, then 5 seeds
    python -m app research sentiment select                # mean validation macro-F1 per candidate

Only the train and validation splits are read (``baselines.load_development``); the test split is
never loaded here. Checkpoints come from ``data/sentiment/model-cache/<revision>/`` and are checked
against the SHA-256 in ``app/config/sentiment.toml`` before any training. Weights and per-row
predictions stay under ``data/sentiment/finetune/`` (git-ignored, never published)."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from app.research.sentiment import baselines as b
from app.research.sentiment.data import ChecksumError, Config

SEEDS = tuple(range(20261118, 20261123))  # PREREG §4.2
RATES = (2e-5, 3e-5, 5e-5)
BATCH = 32
EPOCHS = 5
MAX_LEN = 64
WARMUP = 0.1
WEIGHT_DECAY = 0.01
# F2 stage 1 on FinancialPhraseBank AllAgree (§12.4): fixed, no early stopping, no gold data
STAGE1_RATE = 2e-5
STAGE1_EPOCHS = 2


@dataclass(frozen=True)
class Candidate:
    id: str
    model: str  # key of [models.*] in sentiment.toml
    stage1_fpb: bool


CANDIDATES = {
    "F1": Candidate("F1", "finbert", stage1_fpb=False),
    "F2": Candidate("F2", "finbert", stage1_fpb=True),
    "D1": Candidate("D1", "deberta", stage1_fpb=False),
}


@dataclass(frozen=True)
class Checkpoint:
    key: str
    repo: str
    revision: str
    weights: str  # file name of the weights inside the snapshot
    sha256: str


def checkpoints(cfg: Config) -> dict[str, Checkpoint]:
    raw = tomllib.loads(cfg.path.read_text(encoding="utf-8")).get("models", {})
    return {
        key: Checkpoint(key, v["repo"], v.get("revision", ""), v["weights"], v.get("sha256", ""))
        for key, v in raw.items()
    }


def snapshot(cfg: Config, ck: Checkpoint) -> Path:
    if not ck.revision or not ck.sha256:
        raise ChecksumError(f"{ck.key}: revision not pinned; run `sentiment pin` and the addendum")
    folder = cfg.root / "model-cache" / ck.revision
    with (folder / ck.weights).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ck.sha256:
            raise ChecksumError(f"{ck.key}: weights do not match the pinned SHA-256")
    return folder


def pin(cfg: Config, key: str) -> dict:
    """Fetch a checkpoint into the model cache and pin it before any training.

    A model with a recorded revision is downloaded at that revision and checked against its
    SHA-256. A model without one (D1) is pinned to the hub's current ``main`` commit: the revision
    and SHA-256 are written to sentiment.toml and to ``model-cache/pins.json``, then copied into
    the §12.4 addendum."""
    from huggingface_hub import HfApi, snapshot_download

    ck = checkpoints(cfg)[key]
    revision = ck.revision or HfApi().model_info(ck.repo, revision="main").sha
    folder = cfg.root / "model-cache" / revision
    if not (folder / ck.weights).is_file():
        snapshot_download(ck.repo, revision=revision, local_dir=folder)
    with (folder / ck.weights).open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if ck.sha256:
        if digest != ck.sha256:
            raise ChecksumError(f"{key}: downloaded weights do not match the pinned SHA-256")
        return {
            "model": key,
            "repo": ck.repo,
            "revision": revision,
            "sha256": digest,
            "status": "verified",
        }
    write_pin(cfg.path, key, revision, digest)
    record = {
        "model": key,
        "repo": ck.repo,
        "revision": revision,
        "sha256": digest,
        "status": "pinned",
    }
    pins = cfg.root / "model-cache" / "pins.json"
    saved = json.loads(pins.read_text()) if pins.exists() else []
    pins.write_text(json.dumps(saved + [record], indent=2))
    return record


def write_pin(path: Path, key: str, revision: str, digest: str) -> None:
    """Set ``revision`` and ``sha256`` inside ``[models.<key>]`` of the TOML file, in place."""
    lines = path.read_text(encoding="utf-8").splitlines()
    try:
        start = lines.index(f"[models.{key}]")
    except ValueError as e:
        raise ValueError(f"[models.{key}] missing from {path.name}") from e
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("[")), len(lines))
    body = [ln for ln in lines[start + 1 : end] if not ln.startswith(("revision =", "sha256 ="))]
    while body and not body[-1].strip():
        body.pop()
    body += [f'revision = "{revision}"', f'sha256 = "{digest}"', ""]
    path.write_text("\n".join(lines[: start + 1] + body + lines[end:]) + "\n", encoding="utf-8")


def class_weights(labels: list[int], k: int = 3) -> np.ndarray:
    """w_c = n / (k * n_c) on the given (train) labels, as in gates G4."""
    counts = np.bincount(labels, minlength=k).astype(float)
    if (counts == 0).any():
        raise ValueError("a class is missing from the training labels")
    return len(labels) / (k * counts)


def head_order(id2label: dict) -> list[int]:
    """Row of the released head for each of ``LABELS``.

    FinBERT's released order is 0 positive, 1 negative, 2 neutral."""
    released = {str(v).lower(): int(k) for k, v in id2label.items()}
    if set(released) != set(b.LABELS):
        raise ValueError(f"unexpected label map {id2label}")
    return [released[label] for label in b.LABELS]


def stop_early(history: list[float]) -> bool:
    """Stop after the first epoch whose validation macro-F1 does not beat the best so far."""
    return len(history) >= 2 and history[-1] <= max(history[:-1])


def choose_rate(grid: list[dict]) -> float:
    """Best validation macro-F1 at the first seed; ties go to the smaller rate."""
    return min(grid, key=lambda r: (-r["macro_f1"], r["rate"]))["rate"]


def summarise(results: dict[str, list[dict]]) -> dict:
    """Mean and SD of the 5 final seeds per candidate; the chosen model is the best mean (§4.3)."""
    rows = {}
    for cid, final in results.items():
        if sorted(r["seed"] for r in final) != list(SEEDS):
            raise ValueError(f"{cid}: needs exactly the five registered seeds")
        scores = np.array([r["macro_f1"] for r in final])
        rows[cid] = {
            "rate": final[0]["rate"],
            "mean_macro_f1": float(scores.mean()),
            "sd_macro_f1": float(scores.std(ddof=1)),
            "seeds": {str(r["seed"]): r["macro_f1"] for r in final},
        }
    chosen = max(rows, key=lambda c: (rows[c]["mean_macro_f1"], -list(CANDIDATES).index(c)))
    out = {"candidates": rows, "chosen": chosen}
    if {"F1", "F2"} <= rows.keys():  # S3, reported on validation here, decided on test later
        out["s3_validation_f2_minus_f1"] = rows["F2"]["mean_macro_f1"] - rows["F1"]["mean_macro_f1"]
    return out


def fingerprint(frame: pd.DataFrame, cols: list[str]) -> str:
    return hashlib.sha256(frame[cols].to_csv(index=False).encode()).hexdigest()


def init_missing(model, missing: list[str], std: float) -> list[str]:
    """Normal(0, std) weights and zero biases for every parameter the checkpoint did not hold."""
    import torch

    params = dict(model.named_parameters())
    done = []
    with torch.no_grad():
        for name in missing:
            if name not in params:
                continue
            p = params[name]
            if name.endswith("bias") or p.dim() == 1:
                p.zero_()
            else:
                p.normal_(0.0, std)
            done.append(name)
    return done


def nonfinite_grads(model) -> list[str]:
    import torch

    return [
        n
        for n, p in model.named_parameters()
        if p.grad is not None and not torch.isfinite(p.grad).all()
    ]


def postmortem(model, optimizer, inputs: dict, y, w) -> dict:
    """What is non-finite when the loss is: weights, optimizer state, or only this forward pass."""
    import torch

    state = optimizer.state
    bad_state = [
        n
        for n, p in model.named_parameters()
        if any(
            torch.is_tensor(v) and v.is_floating_point() and not torch.isfinite(v).all()
            for v in state.get(p, {}).values()
        )
    ]
    out: dict = {
        "nonfinite_weights": [
            n for n, p in model.named_parameters() if not torch.isfinite(p).all()
        ][:8],
        "nonfinite_adam_state": bad_state[:8],
        "lengths": [int(inputs["attention_mask"].sum(1).min()), inputs["input_ids"].shape[1]],
    }
    with torch.no_grad():
        for mode in ("train", "eval"):
            model.train(mode == "train")
            logits = model(**inputs).logits.float()
            out[f"{mode}_logits_finite"] = bool(torch.isfinite(logits).all())
            out[f"{mode}_loss"] = float(torch.nn.functional.cross_entropy(logits, y, weight=w))
    model.train()
    return out


def check_finite(model, inputs: dict, cid: str) -> None:
    """Fail before training when a weight or the first batch's logits are not finite."""
    import torch

    low = sorted({str(p.dtype) for p in model.parameters()} - {"torch.float32"})
    if low:  # transformers 5 loads a checkpoint in its stored dtype unless told otherwise
        raise TypeError(f"{cid}: weights must be float32 for training, found {low}")
    bad = [n for n, p in model.named_parameters() if not torch.isfinite(p).all()]
    if bad:
        raise FloatingPointError(f"{cid}: non-finite weights after loading: {bad[:5]}")
    was_training = model.training
    model.eval()
    with torch.inference_mode():
        logits = model(**inputs).logits
    model.train(was_training)
    if not torch.isfinite(logits).all():
        raise FloatingPointError(f"{cid}: non-finite logits on the first batch before training")


def out_dir(cfg: Config, cid: str) -> Path:
    return cfg.root / "finetune" / cid


def finetune(cfg: Config, cid: str, smoke: bool = False) -> dict:
    """Grid over RATES with the first seed, then the chosen rate with all five seeds.

    ``smoke`` runs one rate, one seed, one epoch on 256 train rows to check the setup; its output
    goes to a separate folder and is never read by ``select``."""
    import torch
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        get_linear_schedule_with_warmup,
        set_seed,
    )

    cand = CANDIDATES[cid]
    folder = snapshot(cfg, checkpoints(cfg)[cand.model])
    train, validation = b.load_development(cfg)
    assert set(train.row_id).isdisjoint(validation.row_id)
    fpb = pd.read_parquet(cfg.processed / "fpb.parquet") if cand.stage1_fpb else None
    if smoke:
        train = train.sample(n=min(256, len(train)), random_state=SEEDS[0]).sort_values("row_id")
    labels = list(b.LABELS)
    label_ids = {label: i for i, label in enumerate(labels)}
    # DeBERTa-v3: the slow SentencePiece tokenizer it was released with; the converted fast one
    # warns about a wrong regex on recent transformers (2026-12-01 Colab run)
    tokenizer = AutoTokenizer.from_pretrained(
        folder, local_files_only=True, use_fast=cand.model == "finbert"
    )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    # FinBERT: fp16 mixed precision on GPU. DeBERTa-v3 runs in fp32 (TF32 matmuls on GPU): its
    # first bf16 run collapsed to one class with non-finite logits (§12.4, 2026-12-01).
    dtype = torch.float16 if device.type == "cuda" and cand.model == "finbert" else None
    if device.type == "cuda":
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True
    use_scaler = dtype == torch.float16

    def encode(texts: list[str]) -> list[list[int]]:
        return tokenizer(texts, truncation=True, max_length=MAX_LEN)["input_ids"]

    x_train, x_val = encode(train.headline.tolist()), encode(validation.headline.tolist())
    y_train = torch.tensor(train.label.map(label_ids).tolist(), dtype=torch.long, device=device)
    w_train = torch.tensor(class_weights(y_train.tolist()), dtype=torch.float, device=device)
    if fpb is not None:
        x_fpb = encode(fpb.sentence.tolist())
        y_fpb = torch.tensor(fpb.label.map(label_ids).tolist(), dtype=torch.long, device=device)
        w_fpb = torch.tensor(class_weights(y_fpb.tolist()), dtype=torch.float, device=device)

    def batch(inputs, idx):
        seqs = [inputs[i] for i in idx]
        width = max(map(len, seqs))
        ids = torch.tensor(
            [s + [tokenizer.pad_token_id] * (width - len(s)) for s in seqs], device=device
        )
        return {"input_ids": ids, "attention_mask": ids.ne(tokenizer.pad_token_id).long()}

    def load_model():
        if cand.model == "finbert":  # keep the released head, reordered to our label order
            model = AutoModelForSequenceClassification.from_pretrained(
                folder, local_files_only=True, dtype=torch.float32
            )
            order = torch.tensor(head_order(model.config.id2label))
            head = model.classifier
            with torch.no_grad():
                head.weight.copy_(head.weight[order])
                head.bias.copy_(head.bias[order])
            model.config.id2label = dict(enumerate(labels))
            model.config.label2id = label_ids
        else:  # new 3-way head
            model, info = AutoModelForSequenceClassification.from_pretrained(
                folder,
                local_files_only=True,
                dtype=torch.float32,
                num_labels=3,
                id2label=dict(enumerate(labels)),
                label2id=label_ids,
                output_loading_info=True,
            )
            # initialise the new modules ourselves: some transformers versions leave them as
            # uninitialised memory, which gave D1 non-finite logits at the first step
            init_missing(model, info["missing_keys"], model.config.initializer_range)
        model = model.to(device)
        check_finite(model, batch(x_train, range(min(BATCH, len(x_train)))), cid)
        return model

    def train_epochs(model, x, y, w, rate, epochs, seed, evaluate_each):
        optimizer = torch.optim.AdamW(model.parameters(), lr=rate, weight_decay=WEIGHT_DECAY)
        steps = math.ceil(len(x) / BATCH) * epochs
        schedule = get_linear_schedule_with_warmup(optimizer, math.ceil(WARMUP * steps), steps)
        scaler = torch.amp.GradScaler(device.type, enabled=use_scaler)
        rng = np.random.default_rng(seed)
        for epoch in range(1, epochs + 1):
            model.train()
            order = rng.permutation(len(x))
            for step, start in enumerate(range(0, len(order), BATCH)):
                ix = order[start : start + BATCH]
                optimizer.zero_grad(set_to_none=True)
                with torch.autocast(device.type, dtype=dtype, enabled=dtype is not None):
                    logits = model(**batch(x, ix)).logits
                loss = torch.nn.functional.cross_entropy(logits.float(), y[ix.tolist()], weight=w)
                if not use_scaler and not torch.isfinite(loss):
                    found = postmortem(model, optimizer, batch(x, ix), y[ix.tolist()], w)
                    raise FloatingPointError(
                        f"{cid}: non-finite loss at epoch {epoch} step {step} "
                        f"(lr {schedule.get_last_lr()[0]:.3g}): {json.dumps(found)}"
                    )
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                norm = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                if not use_scaler and not torch.isfinite(norm):
                    raise FloatingPointError(
                        f"{cid}: non-finite gradients at epoch {epoch} step {step} "
                        f"(loss {float(loss):.4f}): {nonfinite_grads(model)[:5]}"
                    )
                scale = scaler.get_scale()
                scaler.step(optimizer)
                scaler.update()
                if scaler.get_scale() >= scale:
                    schedule.step()
            if evaluate_each is not None and evaluate_each(epoch):
                return

    def predict(model) -> list[str]:
        model.eval()
        out: list[str] = []
        with torch.inference_mode():
            for start in range(0, len(x_val), BATCH):
                logits = model(**batch(x_val, range(start, min(start + BATCH, len(x_val))))).logits
                out.extend(labels[i] for i in logits.argmax(1).tolist())
        return out

    root = out_dir(cfg, cid + ("-smoke" if smoke else ""))
    root.mkdir(parents=True, exist_ok=True)
    signature = {
        "candidate": cid,
        "checkpoint": checkpoints(cfg)[cand.model].sha256,
        "train": fingerprint(train, ["row_id", "headline", "label"]),
        "validation": fingerprint(validation, ["row_id", "headline", "label"]),
        "fpb": fingerprint(fpb, ["sentence", "label"]) if fpb is not None else None,
        "torch": str(torch.__version__),
        "device": str(device),
        "dtype": str(dtype),
    }
    epochs = 1 if smoke else EPOCHS
    print(f"{cid} on {device} ({dtype}): train={len(train)} validation={len(validation)}")

    def trial(rate: float, seed: int) -> dict:
        folder_t = root / f"lr-{rate:g}-seed-{seed}"
        result_file = folder_t / "result.json"
        if result_file.exists():
            saved = json.loads(result_file.read_text())
            # the code hash is recorded, not matched: fixes that leave a candidate's run unchanged
            # (such as D1's precision) must not retrain the others
            if {k: v for k, v in saved["signature"].items() if k != "code"} == signature:
                return saved
        folder_t.mkdir(exist_ok=True)
        set_seed(seed)
        model = load_model()
        if fpb is not None:  # F2 stage 1, fixed settings, no gold data, no evaluation
            train_epochs(model, x_fpb, y_fpb, w_fpb, STAGE1_RATE, STAGE1_EPOCHS, seed, None)
        history: list[float] = []
        best: dict = {}

        def after_epoch(epoch: int) -> bool:
            predicted = predict(model)
            score = b.evaluate(validation.label, predicted)["macro_f1"]
            history.append(score)
            print(f"{cid} lr {rate:g} seed {seed} epoch {epoch}: macro-F1 {score:.5f}", flush=True)
            if stop_early(history):
                return True
            best.update(epoch=epoch, macro_f1=score)
            model.save_pretrained(folder_t)
            tokenizer.save_pretrained(folder_t)
            pd.DataFrame(
                {"row_id": validation.row_id, "label": validation.label, "prediction": predicted}
            ).to_csv(folder_t / "validation.csv", index=False)
            return False

        train_epochs(model, x_train, y_train, w_train, rate, epochs, seed, after_epoch)
        result = {
            "rate": rate,
            "seed": seed,
            "best_epoch": best["epoch"],
            "macro_f1": best["macro_f1"],
            "history": history,
            "signature": signature,
            "code": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        }
        tmp = result_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, indent=2))
        os.replace(tmp, result_file)
        model.to("cpu")
        if device.type == "cuda":
            torch.cuda.empty_cache()
        return result

    if smoke:
        return {"smoke": trial(RATES[0], SEEDS[0])}
    # a failed run must not leave an earlier selection behind for `select` to read
    (root / "selection.json").unlink(missing_ok=True)
    grid = [trial(rate, SEEDS[0]) for rate in RATES]
    rate = choose_rate(grid)
    final = [trial(rate, seed) for seed in SEEDS]
    selection = {"candidate": cid, "grid": grid, "rate": rate, "final": final}
    (root / "selection.json").write_text(json.dumps(selection, indent=2))
    return selection


def diagnose(cfg: Config, cid: str = "D1") -> dict:
    """One forward/backward on the first train batch under several settings; no weight update,
    no validation read. Says which settings give non-finite gradients and where."""
    import traceback

    import torch
    import transformers
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    cand = CANDIDATES[cid]
    folder = snapshot(cfg, checkpoints(cfg)[cand.model])
    train, _ = b.load_development(cfg)
    labels = list(b.LABELS)
    tokenizer = AutoTokenizer.from_pretrained(
        folder, local_files_only=True, use_fast=cand.model == "finbert"
    )
    model, info = AutoModelForSequenceClassification.from_pretrained(
        folder, local_files_only=True, num_labels=3, output_loading_info=True, dtype=torch.float32
    )
    if cand.model != "finbert":
        init_missing(model, info["missing_keys"], model.config.initializer_range)
    rows = train.sample(n=BATCH, random_state=SEEDS[0])
    ids = [tokenizer(t, truncation=True, max_length=MAX_LEN)["input_ids"] for t in rows.headline]
    y_all = torch.tensor([labels.index(v) for v in rows.label])
    pad = tokenizer.pad_token_id
    report: dict = {
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "tokenizer": type(tokenizer).__name__,
        "weight_dtypes": sorted({str(p.dtype) for p in model.parameters()}),
        "pad_token_id": pad,
        "max_token_id": max(max(s) for s in ids),
        "vocab_size": model.config.vocab_size,
        "lengths": [min(map(len, ids)), max(map(len, ids))],
        "unk_share": float(np.mean([t == tokenizer.unk_token_id for s in ids for t in s])),
        "max_abs_weight": max(float(p.abs().max()) for p in model.parameters()),
        "nonfinite_weights": [
            n for n, p in model.named_parameters() if not torch.isfinite(p).all()
        ],
        "missing_keys": sorted(info["missing_keys"]),
        "runs": {},
    }

    def make(seqs, device):
        width = max(map(len, seqs))
        x = torch.tensor([s + [pad] * (width - len(s)) for s in seqs], device=device)
        return {"input_ids": x, "attention_mask": x.ne(pad).long()}

    def run(name, device, train_mode=True, tf32=True, one_by_one=False, anomaly=False):
        torch.backends.cuda.matmul.allow_tf32 = tf32
        torch.backends.cudnn.allow_tf32 = tf32
        m = model.to(device)
        m.train(train_mode)
        m.zero_grad(set_to_none=True)
        torch.manual_seed(SEEDS[0])
        try:
            with torch.autograd.set_detect_anomaly(anomaly):
                groups = [[i] for i in range(4)] if one_by_one else [list(range(BATCH))]
                losses = []
                for g in groups:
                    logits = m(**make([ids[i] for i in g], device)).logits
                    loss = torch.nn.functional.cross_entropy(logits.float(), y_all[g].to(device))
                    loss.backward()
                    losses.append(float(loss))
            bad = nonfinite_grads(m)
            report["runs"][name] = {"loss": losses, "nonfinite_grads": len(bad), "first": bad[:5]}
        except Exception as exc:  # anomaly mode raises at the op that made the NaN
            tail = traceback.format_exception_only(type(exc), exc)[-1].strip()
            report["runs"][name] = {"error": tail[:500]}
        print(name, report["runs"][name], flush=True)

    def steps(name, device, foreach, n=4, rate=2e-5):
        """A few real AdamW steps on fixed batches, each run from a fresh checkpoint load."""
        fresh, info2 = AutoModelForSequenceClassification.from_pretrained(
            folder,
            local_files_only=True,
            num_labels=3,
            output_loading_info=True,
            dtype=torch.float32,
        )
        init_missing(fresh, info2["missing_keys"], fresh.config.initializer_range)
        fresh = fresh.to(device).train()
        opt = torch.optim.AdamW(
            fresh.parameters(), lr=rate, weight_decay=WEIGHT_DECAY, foreach=foreach
        )
        torch.manual_seed(SEEDS[0])
        log = []
        for k in range(n):
            g = list(range((k * 8) % BATCH, (k * 8) % BATCH + 8))
            opt.zero_grad(set_to_none=True)
            loss = torch.nn.functional.cross_entropy(
                fresh(**make([ids[i] for i in g], device)).logits.float(), y_all[g].to(device)
            )
            if not torch.isfinite(loss):
                log.append(
                    {
                        "step": k,
                        "loss": "nan",
                        **postmortem(
                            fresh, opt, make([ids[i] for i in g], device), y_all[g].to(device), None
                        ),
                    }
                )
                break
            loss.backward()
            norm = float(torch.nn.utils.clip_grad_norm_(fresh.parameters(), 1.0))
            opt.step()
            bad = [n for n, p in fresh.named_parameters() if not torch.isfinite(p).all()]
            log.append(
                {
                    "step": k,
                    "loss": round(float(loss), 4),
                    "grad_norm": round(norm, 3),
                    "nonfinite_weights_after": bad[:5],
                }
            )
        report["runs"][name] = log
        print(name, log, flush=True)
        fresh.to("cpu")
        del fresh, opt
        if device.type == "cuda":
            torch.cuda.empty_cache()

    gpu = torch.device("cuda") if torch.cuda.is_available() else None
    if gpu is not None:
        steps("gpu_adamw_foreach", gpu, foreach=True)
        steps("gpu_adamw_plain", gpu, foreach=False)
        run("gpu_train_tf32", gpu)
        run("gpu_train_no_tf32", gpu, tf32=False)
        run("gpu_eval_no_dropout", gpu, train_mode=False, tf32=False)
        run("gpu_unpadded", gpu, tf32=False, one_by_one=True)
        run("gpu_anomaly", gpu, tf32=False, anomaly=True)
    run("cpu_train", torch.device("cpu"))
    steps("cpu_adamw", torch.device("cpu"), foreach=False, n=3)
    return report


def trial_hashes(cfg: Config, results: dict[str, list[dict]]) -> dict:
    """SHA-256 of each trial's result.json and validation predictions (grid and final), so the
    choice can be checked against the files kept outside the repository (no headline text)."""
    out: dict = {}
    for cid, final in results.items():
        for r in final:
            folder = out_dir(cfg, cid) / f"lr-{r['rate']:g}-seed-{r['seed']}"
            out[f"{cid}/{folder.name}"] = {
                name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
                for name in ("result.json", "validation.csv")
                if (folder / name).exists()
            }
    return out


def select(cfg: Config) -> dict:
    results, grids = {}, {}
    for cid in CANDIDATES:
        path = out_dir(cfg, cid) / "selection.json"
        if path.exists():
            saved = json.loads(path.read_text())
            results[cid], grids[cid] = saved["final"], saved.get("grid", [])
    if not results:
        raise FileNotFoundError("no candidate has finished; run `sentiment finetune` first")
    summary = summarise(results)
    summary["missing"] = [c for c in CANDIDATES if c not in results]
    keep = ("rate", "seed", "best_epoch", "macro_f1")
    summary["grid"] = {c: [{k: r[k] for k in keep} for r in g] for c, g in grids.items()}
    summary["files"] = trial_hashes(cfg, {c: grids[c] + results[c] for c in results})
    (cfg.root / "finetune" / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary
