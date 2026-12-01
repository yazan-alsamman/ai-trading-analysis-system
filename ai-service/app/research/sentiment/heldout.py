"""The one S1 / S3 read of the test split (PREREG_SENTIMENT.md §4.3, §8; approved at a9df605).

    python -m app research sentiment s1-test

Order of work, and it stops at the first failure, before any test label is read:

1. Refuses to run if a result already exists (the test split is read once; a rerun needs a dated
   addendum and is logged as a new look).
2. Recomputes the SHA-256 of every trial file listed in ``docs/sentiment/finetune_summary.json``
   and stops if one is missing or differs.
3. Checks that each final trial was trained on today's train / validation rows (fingerprints in
   its ``result.json``), and that its saved weights reproduce its ``validation.csv`` predictions
   (at most ``MAX_VALIDATION_FLIPS`` rows may differ, for GPU arithmetic).
4. Re-derives C2 (TF-IDF + logistic regression, C chosen on validation, fitted on train) and
   checks its validation macro-F1 against the registered value.

Then it loads the test split and scores F1, F2, D1 (all five seeds), C2 and, descriptively, C0,
C1 and C3. S1: the chosen model's mean test macro-F1 against C2's, with a headline-level bootstrap
(10,000 resamples, seed 20261119) of the difference; S3: F2 against F1 the same way. Output goes to
``data/sentiment/heldout/`` (git-ignored): ``s1_result.json`` (numbers only, no headline text) and
``test_predictions.csv`` (row id, label and each model's prediction)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from app.research.sentiment import baselines as b
from app.research.sentiment import finetune as ft
from app.research.sentiment.data import ROOT, ChecksumError, Config

SUMMARY = ROOT / "docs" / "sentiment" / "finetune_summary.json"
BOOTSTRAP = 10_000
SEED = 20261119  # PREREG §4.3
MAX_VALIDATION_FLIPS = 2
C2_VALIDATION = 0.8644  # registered C2 validation macro-F1 (TRIALS, notebook 03), 4 decimals
LABEL_ID = {label: i for i, label in enumerate(b.LABELS)}


def out_dir(cfg: Config) -> Path:
    return cfg.root / "heldout"


# ------------------------------------------------------------------------------- checks


def sha(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_trials(cfg: Config, summary: dict) -> int:
    """Every file hash in the committed summary must match the trial files on disk."""
    bad = []
    for trial, files in summary["files"].items():
        cid, folder = trial.split("/")
        for name, digest in files.items():
            path = ft.out_dir(cfg, cid) / folder / name
            if not path.is_file():
                bad.append(f"{trial}/{name}: missing")
            elif sha(path) != digest:
                bad.append(f"{trial}/{name}: differs")
    if bad:
        raise ChecksumError("trial files differ from finetune_summary.json: " + "; ".join(bad))
    return sum(len(f) for f in summary["files"].values())


def final_trials(summary: dict) -> dict[str, list[str]]:
    """Folder names of the five final seeds of each candidate, at its chosen rate."""
    out = {}
    for cid, row in summary["candidates"].items():
        out[cid] = [f"lr-{row['rate']:g}-seed-{seed}" for seed in ft.SEEDS]
        missing = [f for f in out[cid] if f"{cid}/{f}" not in summary["files"]]
        if missing:
            raise ChecksumError(f"{cid}: final trials without a committed hash: {missing}")
    return out


def load_test(cfg: Config) -> pd.DataFrame:
    manifest = json.loads((cfg.processed / "manifest.json").read_text(encoding="utf-8"))
    for name, file in cfg.files.items():
        if manifest["files"].get(name, {}).get("sha256", "") != file.sha256:
            raise ChecksumError(f"{name}: processed manifest does not match the configuration")
    split = manifest["split"]
    mask = (ds.field("split") == "test") & ds.field("in_classifier_set")
    mask &= ds.field("date") > pd.Timestamp(split["val_last"])
    dataset = ds.dataset(cfg.processed / "gold_headlines.parquet", format="parquet")
    frame = dataset.to_table(filter=mask, columns=["row_id", "headline", "label"]).to_pandas()
    if len(frame) != split["counts"]["test"] or not set(frame["label"]) <= set(b.LABELS):
        raise ValueError("unexpected classifier population for test")
    return frame.sort_values("row_id", kind="stable").reset_index(drop=True)


# ------------------------------------------------------------------------------- scoring


def macro_f1(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Macro-F1 over the last axis for label-id arrays (zero_division = 0, as sklearn)."""
    f1 = []
    for c in range(len(b.LABELS)):
        tp = ((y == c) & (p == c)).sum(-1)
        denom = (y == c).sum(-1) + (p == c).sum(-1)
        f1.append(np.where(denom > 0, 2 * tp / np.maximum(denom, 1), 0.0))
    return np.mean(f1, axis=0)


def bootstrap(y: np.ndarray, a: list[np.ndarray], c: list[np.ndarray], chunk: int = 500) -> dict:
    """Headline-level bootstrap of mean macro-F1 of ``a`` (seeds) minus mean of ``c``."""
    rng = np.random.default_rng(SEED)
    diffs = []
    done = 0
    while done < BOOTSTRAP:
        k = min(chunk, BOOTSTRAP - done)
        ix = rng.integers(0, len(y), size=(k, len(y)))
        yy = y[ix]
        fa = np.mean([macro_f1(yy, p[ix]) for p in a], axis=0)
        fc = np.mean([macro_f1(yy, p[ix]) for p in c], axis=0)
        diffs.append(fa - fc)
        done += k
    d = np.concatenate(diffs)
    point = float(np.mean([macro_f1(y, p) for p in a]) - np.mean([macro_f1(y, p) for p in c]))
    lo, hi = np.percentile(d, [2.5, 97.5])
    return {
        "difference": point,
        "ci95": [float(lo), float(hi)],
        "share_at_or_below_zero": float((d <= 0).mean()),
        "resamples": BOOTSTRAP,
        "seed": SEED,
    }


def calibration(y: np.ndarray, probs: list[np.ndarray], bins: int = 10) -> dict:
    """Reliability of the top-class probability, pooled over seeds (§7 item 5, reported only)."""
    conf = np.concatenate([p.max(1) for p in probs])
    hit = np.concatenate([(p.argmax(1) == y) for p in probs]).astype(float)
    edges = np.linspace(1 / len(b.LABELS), 1.0, bins + 1)
    which = np.clip(np.digitize(conf, edges[1:-1]), 0, bins - 1)
    rows, ece = [], 0.0
    for k in range(bins):
        m = which == k
        if m.any():
            rows.append(
                {
                    "bin": [float(edges[k]), float(edges[k + 1])],
                    "n": int(m.sum()),
                    "confidence": float(conf[m].mean()),
                    "accuracy": float(hit[m].mean()),
                }
            )
            ece += m.mean() * abs(conf[m].mean() - hit[m].mean())
    per_seed = [
        float(np.mean(np.abs(p.max(1) - (p.argmax(1) == y))))  # mean |conf - correct|
        for p in probs
    ]
    return {"ece": float(ece), "bins": rows, "mean_abs_gap_per_seed": per_seed}


def predict_folder(folder: Path, texts: list[str], device) -> np.ndarray:
    """Class probabilities in ``LABELS`` order from a saved trial (fp32, eval mode)."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    model = AutoModelForSequenceClassification.from_pretrained(
        folder, local_files_only=True, dtype=torch.float32
    ).to(device)
    if [model.config.id2label[i].lower() for i in range(3)] != list(b.LABELS):
        raise ValueError(f"{folder}: unexpected label order {model.config.id2label}")
    slow = model.config.model_type.startswith("deberta")
    tok = AutoTokenizer.from_pretrained(folder, local_files_only=True, use_fast=not slow)
    model.eval()
    out = []
    with torch.inference_mode():
        for start in range(0, len(texts), ft.BATCH):
            enc = tok(
                texts[start : start + ft.BATCH],
                truncation=True,
                max_length=ft.MAX_LEN,
                padding=True,
                return_tensors="pt",
            ).to(device)
            out.append(torch.softmax(model(**enc).logits.float(), -1).cpu().numpy())
    model.to("cpu")
    del model
    if device.type == "cuda":
        torch.cuda.empty_cache()
    probs = np.concatenate(out)
    if not np.isfinite(probs).all():
        raise FloatingPointError(f"{folder}: non-finite probabilities")
    return probs


def scores(y: np.ndarray, p: np.ndarray) -> dict:
    labels = np.array(b.LABELS)
    return b.evaluate(pd.Series(labels[y]), labels[p])


# ------------------------------------------------------------------------------- run


def run(cfg: Config, summary_path: Path = SUMMARY) -> dict:
    import torch

    result_file = out_dir(cfg) / "s1_result.json"
    if result_file.exists():
        raise RuntimeError(f"{result_file} exists: the test split is read once (PREREG §8)")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary["chosen"] != "F2":
        raise ValueError("the committed choice is F2 (§12.5); the summary says otherwise")
    n_hashed = verify_trials(cfg, summary)
    finals = final_trials(summary)

    train, validation = b.load_development(cfg)
    fp_train = ft.fingerprint(train, ["row_id", "headline", "label"])
    fp_val = ft.fingerprint(validation, ["row_id", "headline", "label"])
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    flips = {}
    for cid, folders in finals.items():
        for f in folders:
            folder = ft.out_dir(cfg, cid) / f
            sig = json.loads((folder / "result.json").read_text())["signature"]
            if (sig["train"], sig["validation"]) != (fp_train, fp_val):
                raise ChecksumError(f"{cid}/{f}: trained on other train / validation rows")
            saved = pd.read_csv(folder / "validation.csv")
            if saved.row_id.tolist() != validation.row_id.tolist():
                raise ChecksumError(f"{cid}/{f}: validation rows differ")
            again = predict_folder(folder, validation.headline.tolist(), device).argmax(1)
            n = int((np.array(b.LABELS)[again] != saved.prediction.to_numpy()).sum())
            flips[f"{cid}/{f}"] = n
            if n > MAX_VALIDATION_FLIPS:
                raise ChecksumError(f"{cid}/{f}: weights reproduce validation with {n} changes")

    c2_val = b.tfidf_lr(train, validation)
    if abs(c2_val["macro_f1"] - C2_VALIDATION) > 0.0001:
        raise ValueError(f"C2 validation macro-F1 {c2_val['macro_f1']:.4f}, not {C2_VALIDATION}")

    # ---- the test split is read from here on
    test = load_test(cfg)
    y = test.label.map(LABEL_ID).to_numpy()
    texts = test.headline.tolist()
    preds: dict[str, np.ndarray] = {}
    probs: dict[str, list[np.ndarray]] = {}
    for cid, folders in finals.items():
        probs[cid] = [predict_folder(ft.out_dir(cfg, cid) / f, texts, device) for f in folders]
        for seed, p in zip(ft.SEEDS, probs[cid], strict=True):
            preds[f"{cid}_{seed}"] = p.argmax(1)
    train_x, test_x = b.tfidf_features(train, test)
    c2 = b.tfidf_predict(train_x, train.label, test_x, c2_val["C"])
    preds["C2"] = pd.Series(c2).map(LABEL_ID).to_numpy()
    majority = train.label.mode().iat[0]
    preds["C0"] = np.full(len(test), LABEL_ID[majority])

    models: dict[str, dict] = {}
    for cid in finals:
        per_seed = [scores(y, preds[f"{cid}_{s}"]) for s in ft.SEEDS]
        f1s = np.array([r["macro_f1"] for r in per_seed])
        models[cid] = {
            "rate": summary["candidates"][cid]["rate"],
            "mean_macro_f1": float(f1s.mean()),
            "sd_macro_f1": float(f1s.std(ddof=1)),
            "seeds": {str(s): r for s, r in zip(ft.SEEDS, per_seed, strict=True)},
        }
    models["C2"] = {"C": c2_val["C"], "validation_macro_f1": c2_val["macro_f1"]}
    models["C2"].update(scores(y, preds["C2"]))
    models["C0"] = {"label": majority, **scores(y, preds["C0"])}
    lm = cfg.root / b.LM_FILE
    models["C1"] = _lexicon(lm, validation, test)
    models["C3"] = _finbert_released(cfg, test)

    s1 = bootstrap(y, [preds[f"F2_{s}"] for s in ft.SEEDS], [preds["C2"]])
    s1["passes"] = bool(s1["difference"] > 0 and s1["ci95"][0] > 0)
    s3 = bootstrap(y, [preds[f"F2_{s}"] for s in ft.SEEDS], [preds[f"F1_{s}"] for s in ft.SEEDS])
    result = {
        "chosen": "F2",
        "test_rows": len(test),
        "test_fingerprint": ft.fingerprint(test, ["row_id", "headline", "label"]),
        "label_shares": {k: float(v) for k, v in test.label.value_counts(normalize=True).items()},
        "checks": {
            "trial_files_hashed": n_hashed,
            "validation_reproduction_changes": flips,
            "c2_validation_macro_f1": c2_val["macro_f1"],
        },
        "models": models,
        "s1_f2_minus_c2": s1,
        "s3_f2_minus_f1": s3,
        "calibration_f2": calibration(y, probs["F2"]),
        "device": str(device),
        "torch": str(torch.__version__),
    }
    out_dir(cfg).mkdir(parents=True, exist_ok=True)
    labels = np.array(b.LABELS)
    pd.DataFrame(
        {"row_id": test.row_id, "label": test.label, **{k: labels[v] for k, v in preds.items()}}
    ).to_csv(out_dir(cfg) / "test_predictions.csv", index=False)
    result_file.write_text(json.dumps(result, indent=2))
    return result


def _lexicon(path: Path, validation: pd.DataFrame, test: pd.DataFrame) -> dict:
    """C1 with its threshold chosen on validation, then applied once to test (descriptive)."""
    if not path.is_file():
        return {"status": "not run", "reason": "Loughran-McDonald dictionary not present"}
    chosen = b.lexicon(path, validation)["threshold"]
    dictionary = pd.read_csv(path, usecols=["Word", "Positive", "Negative"])
    pos = set(dictionary.loc[dictionary["Positive"] > 0, "Word"])
    neg = set(dictionary.loc[dictionary["Negative"] > 0, "Word"])
    s = np.array(
        [
            sum((w in pos) - (w in neg) for w in re.findall(r"[A-Z]+", h.upper()))
            for h in test.headline
        ]
    )
    pred = np.where(s >= chosen, "positive", np.where(s <= -chosen, "negative", "neutral"))
    return {"threshold": chosen, **b.evaluate(test.label, pred)}


def _finbert_released(cfg: Config, test: pd.DataFrame) -> dict:
    """C3, ProsusAI/finbert as released (descriptive)."""
    try:
        return b.finbert(test, cfg.root / "model-cache")
    except (ImportError, OSError, ChecksumError) as exc:
        return {"status": "not run", "reason": type(exc).__name__}
