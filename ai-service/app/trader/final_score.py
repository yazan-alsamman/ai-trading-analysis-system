"""Layer B, the final score, its grade and its bootstrap band (decisions 76 and 77, step E4b,
preregistration E4b-final-v1); and the classifier's probability floor (A1).

    Score_B  100 x P(good) from the Layer B logistic regression on the classifier's 94 inputs
    final    0.5 x Score_A (Layer A v3) + 0.5 x Score_B
    grade    A >= 80, B 65-79.99, C 50-64.99, D 35-49.99, E < 35 (the guide defines none)
    band     5th-95th percentile of the final score over 500 day-block resamples
             (app/trader/engine/bootstrap.py; the short-history rule of E4c-corrections-v1)
    offset   one additive log-odds offset for the October 2023 cost shift (E4c-corrections-v1
             A1), read from the Layer B JSON

Pure numpy at run time: Layer B is read from ``models/layer_b_logistic.json`` through
``models/layer_b_runtime.json``, both checked against their SHA-256 before use.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.trader.classifier import (  # noqa: F401  (FLOOR, floor_probabilities re-exported)
    FLOOR,
    MODELS_DIR,
    ModelIntegrityError,
    floor_probabilities,
    input_row,
    inputs_sha256,
    sha256_file,
)
from app.trader.engine import bootstrap
from app.trader.engine.score import rule_score
from app.trader.inference import Logistic

WEIGHT_A = WEIGHT_B = 0.5
GRADES = (("A", 80.0), ("B", 65.0), ("C", 50.0), ("D", 35.0), ("E", float("-inf")))
RESAMPLES = 500
BOOTSTRAP_SEED = 20261224
# SHA-256 of models/layer_b_runtime.json, which holds the SHA-256 of layer_b_logistic.json
LAYER_B_RUNTIME_SHA256 = "af787d371088e5cfbb3fb8f8d0150a34da37d3d78597248f2c16ff1c34f0c96c"


def grade(final: float | None) -> str | None:
    if final is None:
        return None
    return next(letter for letter, lower in GRADES if final >= lower)


def combine(score_a: float | None, score_b: float | None) -> float | None:
    if score_a is None or score_b is None:
        return None
    return WEIGHT_A * score_a + WEIGHT_B * score_b


@dataclass
class LayerB:
    manifest: dict
    model: Logistic

    @classmethod
    def load(cls, folder: Path = MODELS_DIR, manifest_sha256: str | None = None) -> LayerB:
        path = folder / "layer_b_runtime.json"
        expected = LAYER_B_RUNTIME_SHA256 if manifest_sha256 is None else manifest_sha256
        if sha256_file(path) != expected:
            raise ModelIntegrityError("layer_b_runtime.json does not match its recorded SHA-256")
        manifest = json.loads(path.read_text(encoding="utf-8"))
        for name, digest in manifest["files"].items():
            if sha256_file(folder / name) != digest:
                raise ModelIntegrityError(f"{name} does not match its recorded SHA-256")
        if manifest["inputs_sha256"] != inputs_sha256():
            raise ModelIntegrityError("Layer B's input list differs from this code's")
        spec = json.loads((folder / manifest["roles"]["model"]).read_text(encoding="utf-8"))
        return cls(manifest, Logistic(spec))

    def p_good(self, features: Mapping[str, object]) -> float:
        return float(self.model.predict_proba(input_row(features)[None, :])[0])


@cache
def default_layer_b() -> LayerB:
    return LayerB.load()


def feature_values(features: Mapping) -> dict:
    """Engine Feature objects -> plain values (None when unavailable)."""
    return {name: getattr(f, "value", f) for name, f in features.items()}


def scorer(config, layer_b: LayerB):
    """score_fn for the bootstrap: (features, detectors, trades) -> final score or None."""

    def score(features, detectors, trades):
        a = rule_score(features, detectors, trades, config.score, config.minimum)
        if a.total is None:
            return None
        return combine(a.total, 100.0 * layer_b.p_good(feature_values(features)))

    return score


def score_band(
    evaluation, config, layer_b: LayerB, resamples: int = RESAMPLES, seed: int = BOOTSTRAP_SEED
) -> bootstrap.Band:
    """The band of preregistration E4c-corrections-v1 A2: no band under 3 trading days; weekday-
    matched days when every weekday present has 2 or more, else days pooled."""
    days, _ = bootstrap.day_slots(evaluation.history)
    if len(days) < bootstrap.MIN_TRADING_DAYS:
        return bootstrap.Band(None, None, resamples, 0, seed, bootstrap.TOO_FEW_DAYS, None)
    method = bootstrap.method_for(days)
    fn = scorer(config, layer_b)
    scores = bootstrap.resample_scores(evaluation, config, fn, resamples, seed, method)
    return bootstrap.band(scores, resamples, seed, method=method)
