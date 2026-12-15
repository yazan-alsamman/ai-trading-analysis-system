"""Gold headline baselines evaluated on the validation split."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.pipeline import FeatureUnion

from app.research.sentiment.data import ChecksumError, Config

LABELS = ("negative", "neutral", "positive")
SEED = 20261119
LM_THRESHOLDS = (1, 2, 3)
LR_C = (0.01, 0.1, 1.0, 10.0, 100.0)
FINBERT_ID = "ProsusAI/finbert"
FINBERT_REVISION = "0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031"
FINBERT_SHA256 = "e5897858ff819aad7629b96ce521ae5477952d03634ef5dd30ed2d76357a9f00"
LM_FILE = Path("raw/lexicon/LM_1993-2025.csv")
LM_SHA256 = "147cb24a1687ccde60363a0fa29c62be4097debcc698c01a83e51bb8a176dbb3"
GEMINI_MODEL = "gemini-3.6-flash"
GEMINI_KEY_FILE = "gemini-api-key.txt"
GEMINI_PROMPT = (
    "You classify financial news headlines by their likely effect on the price of gold. "
    "Answer with exactly one word: positive, negative, or neutral. Headline: {headline}"
)


def load_development(cfg: Config) -> tuple[pd.DataFrame, pd.DataFrame]:
    manifest = json.loads((cfg.processed / "manifest.json").read_text(encoding="utf-8"))
    for name, file in cfg.files.items():
        if manifest["files"].get(name, {}).get("sha256", "") != file.sha256:
            raise ChecksumError(f"{name}: processed manifest does not match the configuration")
    split = manifest["split"]
    boundaries = {
        "train": pd.Timestamp(split["train_last"]),
        "validation": pd.Timestamp(split["val_last"]),
    }
    dataset = ds.dataset(cfg.processed / "gold_headlines.parquet", format="parquet")
    frames = []
    for name, last in boundaries.items():
        mask = (ds.field("split") == name) & ds.field("in_classifier_set")
        mask &= ds.field("date") <= last
        if name == "validation":
            mask &= ds.field("date") > boundaries["train"]
        frame = dataset.to_table(filter=mask, columns=["row_id", "headline", "label"]).to_pandas()
        if len(frame) != split["counts"][name] or not set(frame["label"]) <= set(LABELS):
            raise ValueError(f"unexpected classifier population for {name}")
        frames.append(frame.sort_values("row_id", kind="stable"))
    return frames[0], frames[1]


def evaluate(truth: pd.Series, predicted) -> dict:
    return {
        "macro_f1": float(
            f1_score(truth, predicted, labels=LABELS, average="macro", zero_division=0)
        ),
        "accuracy": float(accuracy_score(truth, predicted)),
        "per_class_f1": dict(
            zip(
                LABELS,
                f1_score(truth, predicted, labels=LABELS, average=None, zero_division=0),
                strict=True,
            )
        ),
        "confusion_matrix": confusion_matrix(truth, predicted, labels=LABELS).tolist(),
    }


def lexicon(path: Path, validation: pd.DataFrame) -> dict:
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != LM_SHA256:
        raise ChecksumError("Loughran–McDonald dictionary checksum differs from the pinned export")
    dictionary = pd.read_csv(path, usecols=["Word", "Positive", "Negative"])
    positive = set(dictionary.loc[dictionary["Positive"] > 0, "Word"])
    negative = set(dictionary.loc[dictionary["Negative"] > 0, "Word"])
    if not positive or not negative:
        raise ValueError("Loughran–McDonald dictionary is missing a sentiment category")
    scores = []
    for headline in validation["headline"]:
        words = re.findall(r"[A-Z]+", headline.upper())
        scores.append(sum((word in positive) - (word in negative) for word in words))
    scores = np.asarray(scores)
    trials = []
    for threshold in LM_THRESHOLDS:
        predicted = np.where(
            scores >= threshold, "positive", np.where(scores <= -threshold, "negative", "neutral")
        )
        trials.append({"threshold": threshold, **evaluate(validation["label"], predicted)})
    return {
        **max(trials, key=lambda trial: trial["macro_f1"]),
        "grid_macro_f1": {str(trial["threshold"]): trial["macro_f1"] for trial in trials},
        "dictionary_sha256": digest,
    }


def tfidf_features(train, validation):
    vectorizer = FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2))),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5))),
        ]
    )
    train_x = vectorizer.fit_transform(train["headline"])
    val_x = vectorizer.transform(validation["headline"])
    return train_x, val_x


def tfidf_predict(train_x, labels, val_x, c):
    model = LogisticRegression(C=c, solver="lbfgs", random_state=SEED, max_iter=2000)
    model.fit(train_x, labels)
    return model.predict(val_x)


def tfidf_lr(train: pd.DataFrame, validation: pd.DataFrame) -> dict:
    train_x, val_x = tfidf_features(train, validation)
    trials = []
    for c in LR_C:
        predicted = tfidf_predict(train_x, train["label"], val_x, c)
        trials.append({"C": c, **evaluate(validation["label"], predicted)})
    return {
        **max(trials, key=lambda trial: trial["macro_f1"]),
        "grid_macro_f1": {str(trial["C"]): trial["macro_f1"] for trial in trials},
    }


def finbert(validation: pd.DataFrame, cache: Path) -> dict:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    checkpoint = cache / FINBERT_REVISION
    with (checkpoint / "model.safetensors").open("rb") as weights:
        digest = hashlib.file_digest(weights, "sha256").hexdigest()
    if digest != FINBERT_SHA256:
        raise ChecksumError("FinBERT weights do not match the pinned checkpoint")
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        checkpoint, use_safetensors=True, local_files_only=True
    ).eval()
    torch.set_num_threads(min(4, torch.get_num_threads()))
    labels = {i: label.lower() for i, label in model.config.id2label.items()}
    if set(labels.values()) != set(LABELS):
        raise ValueError("unexpected FinBERT label map")
    predicted = []
    headlines = validation["headline"].tolist()
    with torch.inference_mode():
        for start in range(0, len(headlines), 32):
            batch = tokenizer(
                headlines[start : start + 32], padding=True, truncation=True, return_tensors="pt"
            )
            predicted.extend(labels[i] for i in model(**batch).logits.argmax(dim=1).tolist())
    return {
        **evaluate(validation["label"], predicted),
        "checkpoint": FINBERT_ID,
        "revision": FINBERT_REVISION,
        "torch_version": torch.__version__,
    }


def gemini_requests(
    headlines: list[str], key: str | None, checkpoint: Path | None = None
) -> tuple[list[str], str | None]:
    import httpx
    from google import genai
    from google.genai import errors, types

    predicted = []
    version = None
    if checkpoint and checkpoint.is_file():
        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
        predicted, version = saved["labels"], saved["version"]
        if len(predicted) > len(headlines) or not set(predicted) <= set(LABELS):
            raise RuntimeError("Invalid local Gemini checkpoint.")
        if len(predicted) == len(headlines):
            return predicted, version
    if not key:
        raise RuntimeError("Awaiting an authorized Gemini run on the validation headlines.")
    options = types.HttpOptions(
        timeout=30_000,
        retry_options=types.HttpRetryOptions(attempts=4),
    )
    with genai.Client(api_key=key, http_options=options) as client:
        for index in range(len(predicted), len(headlines)):
            try:
                response = client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=GEMINI_PROMPT.format(headline=headlines[index]),
                    config=types.GenerateContentConfig(temperature=0),
                )
                label = (response.text or "").strip().lower()
            except errors.APIError as exc:
                message = f"Gemini returned HTTP {exc.code} on row {index + 1}."
                if exc.code == 429 and isinstance(exc.details, dict):
                    details = exc.details.get("error", exc.details).get("details", [])
                    if isinstance(details, list):
                        for detail in details:
                            if detail.get("@type") == "type.googleapis.com/google.rpc.QuotaFailure":
                                for violation in detail.get("violations", []):
                                    quota_id = violation.get("quotaId", "")
                                    if re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", quota_id):
                                        message += f" Quota: {quota_id}."
                raise RuntimeError(message) from None
            except httpx.HTTPError as exc:
                raise RuntimeError(f"Gemini {type(exc).__name__} on row {index + 1}.") from None
            if label not in LABELS:
                raise RuntimeError(f"Invalid Gemini label on row {index + 1}.")
            if index == 0:
                version = response.model_version
            if response.model_version != version:
                raise RuntimeError(f"Gemini model revision changed on row {index + 1}.")
            predicted.append(label)
            if checkpoint:
                scratch = checkpoint.with_suffix(".tmp")
                scratch.write_text(
                    json.dumps({"labels": predicted, "version": version}),
                    encoding="utf-8",
                )
                scratch.replace(checkpoint)
    return predicted, version


def gemini(validation: pd.DataFrame, key: str | None, root: Path) -> dict:
    headlines = validation["headline"].tolist()
    payload = json.dumps([GEMINI_MODEL, GEMINI_PROMPT, headlines], ensure_ascii=False)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    checkpoint = root / f"gemini-validation-{digest}.json"
    status_file = checkpoint.with_suffix(".status")
    try:
        predicted, version = gemini_requests(headlines, key, checkpoint)
    except RuntimeError as exc:
        if key:
            status_file.write_text(str(exc), encoding="utf-8")
        elif status_file.is_file():
            return {"status": "blocked", "reason": status_file.read_text(encoding="utf-8")}
        return {"status": "blocked", "reason": str(exc)}
    return {
        **evaluate(validation["label"], predicted),
        "model": GEMINI_MODEL,
        "model_version": version,
        "temperature": 0,
    }


def gemini_key(cfg: Config) -> str:
    key_file = cfg.root / GEMINI_KEY_FILE
    if key_file.is_file():
        key = key_file.read_text(encoding="utf-8-sig").strip()
        if key:
            return key
    return os.environ.get("GEMINI_API_KEY", "").strip()


def run(
    cfg: Config,
    models: tuple[str, ...] = ("C0", "C1", "C2", "C3", "C4"),
    *,
    run_gemini: bool = False,
) -> dict:
    train, validation = load_development(cfg)
    result = {"train_rows": len(train), "validation_rows": len(validation), "labels": LABELS}
    scores = {}
    if "C0" in models:
        label = train["label"].mode().iat[0]
        scores["C0"] = {"label": label, **evaluate(validation["label"], [label] * len(validation))}
    if "C1" in models:
        path = cfg.root / LM_FILE
        scores["C1"] = (
            lexicon(path, validation)
            if path.is_file()
            else {
                "status": "blocked",
                "reason": "Official Loughran–McDonald dictionary is missing.",
            }
        )
    if "C2" in models:
        scores["C2"] = tfidf_lr(train, validation)
    if "C3" in models:
        try:
            scores["C3"] = finbert(validation, cfg.root / "model-cache")
        except (ImportError, OSError, ChecksumError) as exc:
            scores["C3"] = {
                "status": "blocked",
                "reason": f"Could not load the pinned FinBERT checkpoint ({type(exc).__name__}).",
            }
    if "C4" in models:
        key = gemini_key(cfg) if run_gemini else None
        scores["C4"] = gemini(validation, key, cfg.root)
    return {**result, "models": scores}
