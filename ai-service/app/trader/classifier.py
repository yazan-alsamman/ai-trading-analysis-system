"""Trader-type classifier (decision 75, step E4a): engine features -> calibrated probabilities of
the eight archetypes, with the "Mixed / unclear profile" rule.

Inputs are the engine's own features only (never a detector output or the Layer A score; the
exclusions and their reasons are in the E4a pre-registration (docs/trader/registry.md) and
docs/trader/model_card_classifier.md). The model files live in ``app/trader/models/``; every file
is checked against the SHA-256 in ``manifest.json``, and the manifest against ``MANIFEST_SHA256``,
before anything is loaded. Stateless: nothing about a trader is kept or logged.

Run time is pure numpy (step E4b, part 0): the models are read from their JSON exports
(``classifier_runtime.json`` and the files it lists, every one checked against its SHA-256, the
runtime manifest against ``RUNTIME_MANIFEST_SHA256``) through ``app.trader.inference``. Neither
lightgbm nor scikit-learn is imported here. The E4a library files stay in ``models/`` unchanged,
as the record the export was made from (their hashes are in the runtime manifest).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from app.trader.inference import GradientBoostedTrees, IsolationForest, Isotonic

CLASSES = ("conservative", "disciplined", "aggressive", "gambler", "revenge", "martingale",
           "overtrader", "novice")  # fmt: skip
NUMERIC = (
    "no_sl_rate", "risk_pct_median", "risk_pct_p95", "max_loss_pct", "planned_rr_median",
    "realised_payoff", "loss_beyond_sl_rate", "max_drawdown", "exposure_peak", "leverage_used_p95",
    "risk_cv", "trades_per_day_mean", "trades_per_day_max", "trades_per_day_cv",
    "disposition_ratio", "hour_entropy", "tp_hit_rate", "early_close_rate", "weekend_hold_rate",
    "size_after_loss", "reentry_gap_after_loss", "martingale_index", "tilt_score", "overconfidence",
    "pnl_after_loss", "same_side_reentry", "mae_r", "mfe_r", "entry_efficiency", "exit_efficiency",
    "trend_alignment", "news_entry_rate", "spread_cost_r", "chase_rate", "win_rate",
    "breakeven_wr", "profit_factor", "expectancy_r", "sharpe_trade", "return_concentration",
    "median_hold_minutes", "long_share",
)  # fmt: skip
CATEGORICAL = {
    "style": ("scalper", "intraday", "swing"),
    "main_session": ("asia", "london", "london_new_york_overlap", "new_york", "late"),
}
MIN_TRADES = 10
UNCLEAR_BELOW = 0.40
UNCLEAR_LABEL = "Mixed / unclear profile"
# E4b-final-v1, A1: the floor on each calibrated class probability (post-hoc, disclosed)
FLOOR = 0.005
MODELS_DIR = Path(__file__).resolve().parent / "models"
# SHA-256 of models/manifest.json (E4a, the library files); unchanged since E4a
MANIFEST_SHA256 = "a904cdaa217cbdccc331d7133aefdfa74376d9cefdeb9a464e7416f3b8732b90"
# SHA-256 of models/classifier_runtime.json (E4b), which lists the JSON exports and their hashes
RUNTIME_MANIFEST_SHA256 = "48ebe245892faf54bf9d91c3d10bb891c0131cc33e05abe132fd91f40af8472b"
RUNTIME_FILES = {
    "model": "classifier_gbdt.json",
    "calibrator": "classifier_isotonic.json",
    "ood": "classifier_ood.json",
}


def input_columns() -> list[str]:
    """The 94 model inputs, in order (preregistration E4a-classifier-v1, inputs)."""
    cols = list(NUMERIC) + [f"{n}__missing" for n in NUMERIC]
    for name, values in CATEGORICAL.items():
        cols += [f"{name}={v}" for v in values] + [f"{name}__missing"]
    return cols


def inputs_sha256() -> str:
    return hashlib.sha256("\n".join(input_columns()).encode()).hexdigest()


def _is_missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def input_row(features: Mapping[str, object]) -> np.ndarray:
    """One trader's input vector from the engine features (name -> value, None when unavailable).
    Missing numeric values stay NaN; their indicator is 1."""
    num = [np.nan if _is_missing(features.get(n)) else float(features[n]) for n in NUMERIC]
    out = num + [float(math.isnan(v)) for v in num]
    for name, values in CATEGORICAL.items():
        value = features.get(name)
        out += [float(value == v) for v in values] + [float(_is_missing(value))]
    return np.asarray(out, dtype=float)


def inputs_frame(table: pd.DataFrame) -> pd.DataFrame:
    """Input matrix from a table with one ``f_<feature>`` column per engine feature."""
    rows = [input_row({n: r.get(f"f_{n}") for n in (*NUMERIC, *CATEGORICAL)})
            for r in table.to_dict("records")]  # fmt: skip
    return pd.DataFrame(np.vstack(rows) if rows else np.empty((0, len(input_columns()))),
                        columns=input_columns(), index=table.index)  # fmt: skip


def impute(x: np.ndarray, medians: np.ndarray) -> np.ndarray:
    """Numeric NaN -> the stored medians (the first len(NUMERIC) columns); other columns as is."""
    x = np.array(x, dtype=float, copy=True)
    k = len(NUMERIC)
    block = x[:, :k]
    nan = np.isnan(block)
    block[nan] = np.broadcast_to(medians, block.shape)[nan]
    x[:, :k] = block
    return x


def calibrate(probs: np.ndarray, calibrators: list) -> np.ndarray:
    """Isotonic per class (one-vs-rest), renormalised to sum to 1; a row whose calibrated values
    are all 0 keeps its uncalibrated probabilities."""
    probs = np.atleast_2d(probs)
    cal = np.column_stack([c.predict(probs[:, k]) for k, c in enumerate(calibrators)])
    total = cal.sum(axis=1, keepdims=True)
    return np.where(total > 0, cal / np.where(total > 0, total, 1.0), probs)


def floor_probabilities(probs: np.ndarray, floor: float = FLOOR) -> np.ndarray:
    """Every class probability below ``floor`` is raised to it, then each row is renormalised
    (E4b A1). A floored value ends a little below ``floor`` after the renormalisation, never 0."""
    p = np.maximum(np.atleast_2d(np.asarray(probs, dtype=float)), floor)
    return p / p.sum(axis=1, keepdims=True)


def decide(probs: np.ndarray, ood: np.ndarray, threshold: float = UNCLEAR_BELOW) -> list[dict]:
    """The output rule: "Mixed / unclear profile" when the top calibrated probability is below
    ``threshold`` or the trader is out of distribution, otherwise the top class."""
    probs = np.atleast_2d(probs)
    out = []
    for p, is_ood in zip(probs, np.atleast_1d(ood), strict=True):
        top = int(np.argmax(p))
        reasons = []
        if p[top] < threshold:
            reasons.append("low_probability")
        if bool(is_ood):
            reasons.append("out_of_distribution")
        out.append({
            "label": UNCLEAR_LABEL if reasons else CLASSES[top],
            "top_class": CLASSES[top],
            "top_probability": float(p[top]),
            "unclear": bool(reasons),
            "reasons": reasons,
        })  # fmt: skip
    return out


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ModelIntegrityError(RuntimeError):
    """A model file does not match its recorded SHA-256."""


@dataclass
class TraderClassifier:
    manifest: dict  # the runtime manifest
    model: GradientBoostedTrees
    calibrators: list[Isotonic]
    ood_model: IsolationForest
    prep: dict

    @property
    def medians(self) -> np.ndarray:
        return np.asarray(self.prep["medians"], dtype=float)

    @classmethod
    def load(
        cls, folder: Path = MODELS_DIR, manifest_sha256: str | None = None
    ) -> TraderClassifier:
        """Load the committed classifier, verifying every hash before reading the file."""
        manifest_path = folder / "classifier_runtime.json"
        expected = RUNTIME_MANIFEST_SHA256 if manifest_sha256 is None else manifest_sha256
        if sha256_file(manifest_path) != expected:
            raise ModelIntegrityError("classifier_runtime.json does not match its recorded SHA-256")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for name, digest in manifest["files"].items():
            if sha256_file(folder / name) != digest:
                raise ModelIntegrityError(f"{name} does not match its recorded SHA-256")
        if manifest["inputs_sha256"] != inputs_sha256():
            raise ModelIntegrityError("the model's input list differs from this code's")
        if manifest["family"] != "lightgbm":
            raise ModelIntegrityError("the run time serves the LightGBM export only")
        roles = manifest["roles"]

        def read(role: str) -> dict:
            return json.loads((folder / roles[role]).read_text(encoding="utf-8"))

        return cls(
            manifest=manifest,
            model=GradientBoostedTrees(read("model")),
            calibrators=[Isotonic(m) for m in read("calibrator")["maps"]],
            ood_model=IsolationForest(read("ood")),
            prep=read("preprocessing"),
        )

    def raw_probabilities(self, x: np.ndarray) -> np.ndarray:
        return self.model.predict_proba(np.atleast_2d(x))

    def out_of_distribution(self, x: np.ndarray) -> np.ndarray:
        scores = self.ood_model.score_samples(impute(np.atleast_2d(x), self.medians))
        return scores < float(self.manifest["ood_threshold"])

    def classify(self, features: Mapping[str, object], trades: int) -> dict:
        """One trader: calibrated, floored probabilities per archetype and the output label."""
        if trades < MIN_TRADES:
            return {"status": "insufficient_history", "label": None, "probabilities": None}
        x = input_row(features)[None, :]
        probs = floor_probabilities(calibrate(self.raw_probabilities(x), self.calibrators))
        ood = self.out_of_distribution(x)
        result = decide(probs, ood, float(self.manifest["unclear_below"]))[0]
        return {
            "status": "classified",
            **result,
            "probabilities": dict(zip(CLASSES, (float(v) for v in probs[0]), strict=True)),
            "model": self.manifest["model_id"],
        }
