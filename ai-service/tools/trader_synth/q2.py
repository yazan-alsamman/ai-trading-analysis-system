"""Step Q2a: calibration comparison requested by the project supervisor, run as a SEPARATE
experimental engine (preregistration Q2-calibration-comparison-v1). Used by notebook
11_calibration_experiment.ipynb.

The served engine is unchanged: nothing here writes under app/. app/ code is imported read-only
(the floor, the isotonic apply function, the frozen classifier for the reproducibility check and
the OOD rule). Data come through the normal E4a loaders, which refuse the test split. A candidate
calibrator, if the pre-registered rule names one, is written only to
tools/trader_synth/experimental/q2/ as JSON with its SHA-256 in a manifest there.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from app.trader.classifier import (
    CLASSES,
    MANIFEST_SHA256,
    MODELS_DIR,
    UNCLEAR_BELOW,
    TraderClassifier,
    calibrate,
    floor_probabilities,
    sha256_file,
)
from app.trader.engine.config import file_hash
from tools.trader_synth import classifier as tc
from tools.trader_synth import private_scan
from tools.trader_synth.generator import CONFIG_DIR, load_toml

ROOT = Path(__file__).resolve().parents[2]
PREREG_Q2_PATH = CONFIG_DIR / "preregistration_Q2.toml"
PREREG_Q2_SHA256 = "b72dbe7aca768fbbbeb11ed801d416cb182411fb56b5e6e68e9ad1d2fde6ab12"
RESULTS_PATH = ROOT / "docs" / "trader" / "results" / "Q2_calibration_comparison.json"
EXPERIMENTAL_DIR = ROOT / "tools" / "trader_synth" / "experimental" / "q2"
VARIANTS = ("none", "isotonic", "sigmoid")
TOLERANCE = 1e-9
QUALIFY_MARGIN = 0.005
CLOSE_MARGIN = 0.002
LOGIT_CLIP = 1e-6


def load_prereg() -> dict:
    data, _ = load_toml(PREREG_Q2_PATH)
    sha = file_hash(PREREG_Q2_PATH.read_bytes())
    if sha != PREREG_Q2_SHA256:
        raise SystemExit(f"preregistration_Q2.toml changed: {sha} is not the registered hash.")
    return data


# --- data and the retrained classifier -----------------------------------------------------------


def load_data(private: Path) -> dict:
    """Training (split into fitting part and hold-out as E4a) and validation; never the test."""
    prereg = tc.load_prereg()
    tr = tc.load_split(private, "train")
    lab = tc.Labels.from_meta(tr["meta"])
    fit_idx, hold_idx = tc.holdout_split(lab, prereg["holdout"]["share"], prereg["holdout"]["seed"])
    va = tc.load_split(private, "validation")
    return {"prereg_e4a": prereg, "x": tr["X"].to_numpy(), "lab": lab, "fit_idx": fit_idx,
            "hold_idx": hold_idx, "xv": va["X"].to_numpy(),
            "lv": tc.Labels.from_meta(va["meta"])}  # fmt: skip


def e4a_manifest() -> dict:
    """The frozen E4a library manifest (configuration and rounds), checked against its hash."""
    path = MODELS_DIR / "manifest.json"
    if sha256_file(path) != MANIFEST_SHA256:
        raise SystemExit("app/trader/models/manifest.json does not match its recorded SHA-256")
    return json.loads(path.read_text(encoding="utf-8"))


def retrain(data: dict, manifest: dict) -> tc.Fitted:
    """The frozen configuration and rounds (selected by E4a's CV) refitted on the fitting part."""
    fit_idx, lab = data["fit_idx"], data["lab"]
    return tc.fit_model("lightgbm", manifest["config"], data["x"][fit_idx], lab.subset(fit_idx),
                        np.arange(len(fit_idx)), data["prereg_e4a"],
                        rounds=int(manifest["rounds"]))  # fmt: skip


def max_diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.abs(np.asarray(a) - np.asarray(b)).max())


# --- calibrators ---------------------------------------------------------------------------------


def logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, LOGIT_CLIP, 1 - LOGIT_CLIP)
    return np.log(p / (1 - p))


def fit_sigmoid(raw_hold: np.ndarray, lab_hold: tc.Labels) -> dict:
    """Platt per class (Q1's method): logistic map on logit(p_k), one-vs-rest, row weights."""
    from sklearn.linear_model import LogisticRegression

    rows, y, w = tc.expand(np.arange(len(lab_hold)), lab_hold)
    a, b = [], []
    for k in range(len(CLASSES)):
        m = LogisticRegression(alpha=1e-6, max_iter=1000)
        m.fit(logit(raw_hold[rows, k])[:, None], (y == k).astype(int), sample_weight=w)
        a.append(float(m.coef_[0, 0]))
        b.append(float(m.intercept_[0]))
    return {"method": "sigmoid", "classes": list(CLASSES), "a": a, "b": b,
            "logit_clip": LOGIT_CLIP}  # fmt: skip


def apply_sigmoid(raw: np.ndarray, params: dict) -> np.ndarray:
    z = logit(np.atleast_2d(raw)) * np.asarray(params["a"]) + np.asarray(params["b"])
    p = 1.0 / (1.0 + np.exp(-z))
    return p / p.sum(axis=1, keepdims=True)


def variant_probs(raw: np.ndarray, isotonic: list, sigmoid: dict) -> dict[str, np.ndarray]:
    """Every variant, calibrated, renormalised and then floored (the engine's floor)."""
    unfloored = {"none": raw, "isotonic": calibrate(raw, isotonic),
                 "sigmoid": apply_sigmoid(raw, sigmoid)}  # fmt: skip
    return {v: floor_probabilities(unfloored[v]) for v in VARIANTS}


# --- metrics -------------------------------------------------------------------------------------


def brier(p: np.ndarray, lab: tc.Labels) -> float:
    return float(((p - lab.mass()) ** 2).sum(axis=1).mean())


def class_ece(p: np.ndarray, lab: tc.Labels, k: int, bins: int = 10) -> float:
    conf, target = p[:, k], lab.mass()[:, k]
    which = np.clip(np.digitize(conf, np.linspace(0, 1, bins + 1)[1:-1]), 0, bins - 1)
    return float(sum((which == b).mean() * abs(conf[which == b].mean() - target[which == b].mean())
                     for b in range(bins) if (which == b).any()))  # fmt: skip


def metrics(p: np.ndarray, lab: tc.Labels, ood: np.ndarray) -> dict:
    conf = tc.confident_stats(p, ood, lab, UNCLEAR_BELOW)
    ece_class = {c: class_ece(p, lab, k) for k, c in enumerate(CLASSES)}
    return {
        "log_loss": tc.log_loss_soft(p, lab),
        "brier": brier(p, lab),
        "ece_top": tc.ece_top(p, lab),
        "ece_class_mean": float(np.mean(list(ece_class.values()))),
        "ece_class": ece_class,
        "macro_f1_pure": tc.macro_f1(p, lab),
        "coverage": conf["coverage"],
        "confident_accuracy_pure": conf["confident_accuracy_pure"],
        "confident_accuracy_blend": conf["confident_accuracy_blend"],
    }


# --- the pre-registered rule ---------------------------------------------------------------------


def decide(val_log_loss: dict[str, float]) -> dict:
    """Q2 rule on the validation log losses (with the floor)."""
    iso = val_log_loss["isotonic"]
    gains = {v: iso - val_log_loss[v] for v in ("none", "sigmoid")}
    qualifying = [v for v, g in gains.items() if g >= QUALIFY_MARGIN]
    if not qualifying:
        candidate, why = None, "no variant is at least 0.005 below isotonic; isotonic remains"
    elif len(qualifying) == 2 and abs(val_log_loss["none"] - val_log_loss["sigmoid"]) <= \
            CLOSE_MARGIN:  # fmt: skip
        candidate = "none"
        why = ("both 'none' and 'sigmoid' qualify and are within 0.002 of each other; 'none' has "
               "fewer parameters")  # fmt: skip
    else:
        candidate = min(qualifying, key=lambda v: val_log_loss[v])
        names = ", ".join(qualifying)
        why = f"the qualifying variant with the lowest validation log loss ({names})"
    return {"gain_vs_isotonic": gains, "qualifying": qualifying, "candidate": candidate,
            "why": why}  # fmt: skip


# --- outputs -------------------------------------------------------------------------------------


def save_candidate(candidate: str, sigmoid: dict, extra: dict,
                   folder: Path = EXPERIMENTAL_DIR) -> dict:  # fmt: skip
    """The candidate's calibrator as JSON (no pickle) and a manifest with its SHA-256."""
    if candidate == "isotonic":
        raise ValueError("isotonic is the served calibrator, not a candidate")
    folder.mkdir(parents=True, exist_ok=True)
    if candidate == "sigmoid":
        cal = sigmoid
    else:
        cal = {"method": "none", "classes": list(CLASSES),
               "description": "no calibrator: the raw LightGBM probabilities"}  # fmt: skip
    cal = {**cal, "floor": "0.005, app.trader.classifier.floor_probabilities, after this step",
           "not_served": True}  # fmt: skip
    name = f"calibrator_{candidate}.json"
    (folder / name).write_text(json.dumps(cal, indent=1) + "\n", encoding="utf-8", newline="\n")
    digest = hashlib.sha256((folder / name).read_bytes()).hexdigest()
    manifest = {"preregistration": "Q2-calibration-comparison-v1",
                "preregistration_sha256": PREREG_Q2_SHA256, "candidate": candidate,
                "served": False, "files": {name: digest}, **extra}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n",
                                          encoding="utf-8", newline="\n")  # fmt: skip
    return {"file": name, "sha256": digest}


PRIVATE_MARKERS = ("Users", "\\", "trader_id")  # private values: private_scan (SHA-256)


def check_aggregates(obj) -> None:
    """Aggregates only: numbers, short labels and relative paths; no absolute path, no trader
    id, no per-trader array."""
    if isinstance(obj, dict):
        for v in obj.values():
            check_aggregates(v)
    elif isinstance(obj, list):
        if len(obj) > 64:
            raise ValueError("a long list looks like per-trader data")
        for v in obj:
            check_aggregates(v)
    elif isinstance(obj, str):
        if (
            any(m in obj for m in PRIVATE_MARKERS)
            or (len(obj) > 1 and obj[1] == ":")
            or private_scan.find(obj)
        ):
            raise ValueError(f"not an aggregate string: {obj[:40]!r}")
    elif not isinstance(obj, int | float | bool | type(None)):
        raise ValueError(f"unexpected type {type(obj)}")


def rounded(obj):
    """Floats to 6 significant digits (so a tiny difference stays visible, never rounds to 0)."""
    if isinstance(obj, dict):
        return {k: rounded(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [rounded(v) for v in obj]
    if isinstance(obj, float):
        return float(f"{obj:.6g}")
    return obj


def save_results(results: dict, path: Path = RESULTS_PATH) -> dict:
    check_aggregates(results)
    out = rounded(results)
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return out


def frozen() -> TraderClassifier:
    return TraderClassifier.load()
