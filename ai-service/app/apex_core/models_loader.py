"""Lazy, low-RAM LightGBM model & strictly-causal OOS calibration registry for APEX Core.

Loads the 19 active GOLD APEX v5.06 boosters from ``app/apex_core/models/`` on first use
(or from ``APEX_MODELS_DIR`` when promoted via Champion/Challenger). Memory footprint stays
well under 120 MB RSS on CPU.
"""

from __future__ import annotations

import bisect
import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np

from app.apex_core.config import FEATURE_SETS

DEFAULT_MODELS_DIR = Path(__file__).resolve().parent / "models"


@dataclass
class CausalCalibrationBuffer:
    """Python mirror of ``GOLD_APEX_v5_06_LIVE_EA.mq5`` daily-rolled ``side='left'`` buffer."""

    raw_buf: list[float]
    sorted_buf: list[float] = field(default_factory=list)
    day_pending: list[float] = field(default_factory=list)
    max_cap: int = 800

    def __post_init__(self) -> None:
        self.raw_buf = [float(v) for v in self.raw_buf[-self.max_cap :]]
        self.sorted_buf = sorted(self.raw_buf)

    def percentile(self, value: float) -> float:
        n = len(self.sorted_buf)
        if n < 40 or not math.isfinite(value):
            return 0.0
        idx = bisect.bisect_left(self.sorted_buf, value)
        return float(idx) / float(n)

    def record_day_pred(self, value: float) -> None:
        if math.isfinite(value):
            self.day_pending.append(float(value))

    def roll_day(self) -> None:
        if not self.day_pending:
            return
        merged = self.raw_buf + self.day_pending
        if len(merged) > self.max_cap:
            merged = merged[-self.max_cap :]
        self.raw_buf = merged
        self.sorted_buf = sorted(self.raw_buf)
        self.day_pending = []


class ApexModelBundle:
    """Container holding all 19 LightGBM boosters, manifest, and 2026 calibration buffers."""

    def __init__(self, models_dir: Path | None = None) -> None:
        env_dir = os.environ.get("APEX_MODELS_DIR", "").strip()
        self.models_dir = models_dir or (Path(env_dir) if env_dir else DEFAULT_MODELS_DIR)
        self.manifest: dict[str, Any] = {}
        self.boosters: dict[str, lgb.Booster] = {}
        self.init_buffers: dict[str, list[float]] = {}
        self.head_meta: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        manifest_path = self.models_dir / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(
                f"APEX models manifest not found at {manifest_path}. "
                "Export models into ai-service/app/apex_core/models/ first."
            )
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.head_meta = dict(self.manifest.get("heads", {}))

        cal_path = self.models_dir / "calibration_2026.json"
        if cal_path.exists():
            raw_cal = json.loads(cal_path.read_text(encoding="utf-8"))
            self.init_buffers = {k: [float(x) for x in v] for k, v in raw_cal.items()}

        for head_name, meta in self.head_meta.items():
            model_file = self.models_dir / meta["file"]
            if model_file.exists():
                self.boosters[head_name] = lgb.Booster(model_file=str(model_file))

    @property
    def version(self) -> str:
        return str(self.manifest.get("version", "5.06.0"))

    def make_calibration_buffers(self) -> dict[str, CausalCalibrationBuffer]:
        return {head: CausalCalibrationBuffer(list(buf)) for head, buf in self.init_buffers.items()}

    def feature_names(self, head_name: str) -> tuple[str, ...]:
        fset = self.head_meta[head_name]["feature_set"]
        return FEATURE_SETS[fset]

    def is_binary(self, head_name: str) -> bool:
        return bool(self.head_meta[head_name]["is_binary"])

    def predict_head(self, head_name: str, x_row: np.ndarray) -> float:
        booster = self.boosters[head_name]
        arr = np.asarray(x_row, dtype=np.float32).reshape(1, -1)
        return float(booster.predict(arr)[0])

    def predict_contrib_head(self, head_name: str, x_row: np.ndarray) -> tuple[np.ndarray, float]:
        """Return ``(feature_shap_contributions, base_value)`` in raw booster margin space."""
        booster = self.boosters[head_name]
        arr = np.asarray(x_row, dtype=np.float32).reshape(1, -1)
        contrib = np.asarray(booster.predict(arr, pred_contrib=True), dtype=np.float64).reshape(-1)
        return contrib[:-1], float(contrib[-1])

    def predict_raw_margin(self, head_name: str, x_row: np.ndarray) -> float:
        """Return raw log-odds (binary) or regression score matching ``pred_contrib`` sum."""
        booster = self.boosters[head_name]
        arr = np.asarray(x_row, dtype=np.float32).reshape(1, -1)
        return float(booster.predict(arr, raw_score=True)[0])


_BUNDLE_CACHE: ApexModelBundle | None = None


def get_model_bundle(force_reload: bool = False, models_dir: Path | None = None) -> ApexModelBundle:
    """Return cached singleton ``ApexModelBundle`` (or reload when promoted)."""
    global _BUNDLE_CACHE
    if (
        force_reload
        or _BUNDLE_CACHE is None
        or (models_dir is not None and _BUNDLE_CACHE.models_dir != models_dir)
    ):
        _BUNDLE_CACHE = ApexModelBundle(models_dir=models_dir)
    return _BUNDLE_CACHE


def compute_consensus_score(p2: float, p3: float, pr: float) -> float:
    """Exact mirror of ``ComputeConsScore`` in ``GOLD_APEX_v5_06_LIVE_EA.mq5``."""
    mu = (p2 + p3 + pr) / 3.0
    var = ((p2 - mu) ** 2 + (p3 - mu) ** 2 + (pr - mu) ** 2) / 3.0
    sd = math.sqrt(var)
    return max(0.0, min(1.0, mu - 0.50 * sd))


def calc_conviction_mult(pct: float, threshold: float, enabled: bool = True) -> float:
    """Exact mirror of ``CalcConvictionMult`` in ``GOLD_APEX_v5_06_LIVE_EA.mq5``."""
    if not enabled:
        return 1.0
    span = max(1.0 - threshold, 0.05)
    rel = max(0.0, min(1.0, (pct - threshold) / span))
    if rel < 0.30:
        return 0.70
    if rel >= 0.70:
        return 1.30
    return 1.00
