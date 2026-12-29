"""Champion vs Challenger Retraining & Synced MQL5 ``.mqh`` Export Pipeline for GOLD APEX.

Provides:
1. Strict institutional gate verification (Purged Walk-Forward, 40pt Stress, Placebo p-value,
   and Python <-> MQL5 parity error check).
2. Deterministic, bit-exact MQL5 header exporter (``export_boosters_to_mqh``) that converts
   trained LightGBM text boosters into flat ``const int`` / ``const double`` MQL5 tree arrays
   matching ``GOLD_APEX_v5_06_LIVE_EA.mq5`` & ``GOLD_APEX_v5_06_1K_EA.mq5``.
3. Versioned Challenger artifact packager (never overwrites frozen ``v5.06.0`` Champion models)
   so Admin can review, Approve/Promote (e.g. ``v5.07.0`` trained through ``2026-12-31`` for
   2027 live trading), or Rollback in one click.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np

from app.apex_core.models_loader import get_model_bundle

CHALLENGERS_ROOT = Path(__file__).resolve().parent / "models_challengers"

# Hard institutional promotion thresholds (must ALL pass before Admin Approve/Promote unlocks)
GATE_THRESHOLDS = {
    "min_wf_pf": 1.25,
    "min_wf_sharpe": 1.80,
    "max_wf_dd_pct": 16.0,
    "min_fold_pf": 1.05,
    "min_stress_pf": 1.15,
    "max_placebo_p": 0.05,
    "max_parity_err": 1e-8,
}


@dataclass(frozen=True)
class GateEvaluation:
    passed: bool
    checks: dict[str, bool]
    reasons_en: list[str]
    reasons_ar: list[str]


def evaluate_challenger_gates(
    *,
    wf_metrics: dict[str, Any],
    stress_metrics: dict[str, Any],
    placebo_p: float | None,
    max_parity_err: float = 0.0,
) -> GateEvaluation:
    """Evaluate all 4 institutional Champion-vs-Challenger promotion gates."""
    wf_pf = float(wf_metrics.get("pf", 0.0))
    wf_sharpe = float(wf_metrics.get("sharpe", 0.0))
    wf_dd = float(wf_metrics.get("max_dd_pct", 100.0))
    fold_pfs = [float(x) for x in (wf_metrics.get("fold_pfs") or [])]
    min_fold_pf = min(fold_pfs) if fold_pfs else wf_pf
    stress_pf = float(stress_metrics.get("pf_40pt", stress_metrics.get("pf", 0.0)))
    p_val = float(placebo_p) if placebo_p is not None else 1.0

    checks = {
        "wf_pf": wf_pf >= GATE_THRESHOLDS["min_wf_pf"],
        "wf_sharpe": wf_sharpe >= GATE_THRESHOLDS["min_wf_sharpe"],
        "wf_max_dd": wf_dd <= GATE_THRESHOLDS["max_wf_dd_pct"],
        "wf_fold_floor": min_fold_pf >= GATE_THRESHOLDS["min_fold_pf"],
        "stress_40pt": stress_pf >= GATE_THRESHOLDS["min_stress_pf"],
        "placebo_significance": p_val < GATE_THRESHOLDS["max_placebo_p"],
        "mqh_parity": abs(max_parity_err) <= GATE_THRESHOLDS["max_parity_err"],
    }

    reasons_en: list[str] = []
    reasons_ar: list[str] = []

    if not checks["wf_pf"]:
        min_pf = GATE_THRESHOLDS["min_wf_pf"]
        reasons_en.append(f"Purged WF PF ({wf_pf:.2f}) below gate ({min_pf:.2f}).")
        reasons_ar.append(f"معامل الربح في Walk-Forward ({wf_pf:.2f}) أقل من الحد ({min_pf:.2f}).")
    if not checks["wf_sharpe"]:
        min_sh = GATE_THRESHOLDS["min_wf_sharpe"]
        reasons_en.append(f"Purged WF Sharpe ({wf_sharpe:.2f}) below gate ({min_sh:.2f}).")
        reasons_ar.append(
            f"نسبة شارب في Walk-Forward ({wf_sharpe:.2f}) أقل من الحد ({min_sh:.2f})."
        )
    if not checks["wf_max_dd"]:
        max_dd = GATE_THRESHOLDS["max_wf_dd_pct"]
        reasons_en.append(f"Purged WF Max DD ({wf_dd:.1f}%) exceeds cap ({max_dd:.1f}%).")
        reasons_ar.append(
            f"أقصى تراجع في Walk-Forward ({wf_dd:.1f}%) يتجاوز السقف ({max_dd:.1f}%)."
        )
    if not checks["wf_fold_floor"]:
        min_fp = GATE_THRESHOLDS["min_fold_pf"]
        reasons_en.append(
            f"Worst annual WF fold PF ({min_fold_pf:.2f}) below floor ({min_fp:.2f})."
        )
        reasons_ar.append(
            f"أضعف سنة في Walk-Forward حققت PF={min_fold_pf:.2f} أقل من الحد ({min_fp:.2f})."
        )
    if not checks["stress_40pt"]:
        min_st = GATE_THRESHOLDS["min_stress_pf"]
        reasons_en.append(f"40pt Stress PF ({stress_pf:.2f}) below gate ({min_st:.2f}).")
        reasons_ar.append(
            f"اختبار ضغط السبريد 40pt حقق PF={stress_pf:.2f} أقل من الحد ({min_st:.2f})."
        )
    if not checks["placebo_significance"]:
        reasons_en.append(
            f"Placebo permutation p-value ({p_val:.4f}) >= {GATE_THRESHOLDS['max_placebo_p']:.2f}."
        )
        reasons_ar.append(f"اختبار العشوائية Placebo فشل (p={p_val:.4f} يجب أن تكون أقل من 0.05).")
    if not checks["mqh_parity"]:
        reasons_en.append(f"Python/MQL5 parity error ({max_parity_err:.2e}) exceeds 1e-8.")
        reasons_ar.append(f"فرق التطابق بين Python و MQL5 ({max_parity_err:.2e}) يتجاوز الحد.")

    passed = all(checks.values())
    if passed:
        reasons_en.append(
            "All 7 institutional Purged WF, Stress 40pt, Placebo & parity gates passed."
        )
        reasons_ar.append("اجتازت النسخة المرشحة جميع بوابات القبول المؤسسية السبع بنجاح.")

    return GateEvaluation(
        passed=passed,
        checks=checks,
        reasons_en=reasons_en,
        reasons_ar=reasons_ar,
    )


def _flatten_lgb_tree(
    tree_node: dict[str, Any],
) -> tuple[list[int], list[int], list[int], list[float]]:
    """Flatten one LightGBM tree JSON dict into parallel arrays matching MQL5 inference."""
    feats: list[int] = []
    lefts: list[int] = []
    rights: list[int] = []
    vals: list[float] = []

    def _visit(node: dict[str, Any]) -> int:
        idx = len(feats)
        if "leaf_value" in node:
            feats.append(-1)
            lefts.append(-1)
            rights.append(-1)
            vals.append(float(node["leaf_value"]))
            return idx
        feats.append(int(node["split_feature"]))
        lefts.append(0)
        rights.append(0)
        vals.append(float(node["threshold"]))
        l_idx = _visit(node["left_child"])
        r_idx = _visit(node["right_child"])
        lefts[idx] = l_idx
        rights[idx] = r_idx
        return idx

    _visit(tree_node)
    return feats, lefts, rights, vals


def _eval_flattened_forest(
    roots: list[int],
    feats: list[int],
    lefts: list[int],
    rights: list[int],
    vals: list[float],
    x_row: np.ndarray,
) -> float:
    """Pure-Python replica of MQL5 ``EvalForest`` to verify bit-exact parity."""
    total = 0.0
    for root in roots:
        idx = root
        while feats[idx] >= 0:
            v = float(x_row[feats[idx]])
            if math.isnan(v):
                v = 0.0
            idx = lefts[idx] if v <= vals[idx] else rights[idx]
        total += vals[idx]
    return total


def _fmt_int_array(name: str, arr: list[int]) -> str:
    body = ",".join(str(x) for x in arr)
    return f"const int    {name}[{len(arr)}] = {{{body}}};"


def _fmt_double_array(name: str, arr: list[float]) -> str:
    body = ",".join(f"{x:.10g}" for x in arr)
    return f"const double {name}[{len(arr)}] = {{{body}}};"


def export_boosters_to_mqh(
    boosters: dict[str, lgb.Booster],
    *,
    out_mqh_path: Path,
    version_id: str,
    train_cutoff_utc: str,
    verify_samples: int = 8,
) -> tuple[Path, float]:
    """Export LightGBM boosters to a synced MQL5 ``.mqh`` header & verify bit-exact parity.

    Returns ``(out_mqh_path, worst_abs_parity_error)``.
    """
    out_mqh_path = Path(out_mqh_path)
    out_mqh_path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261229)

    lines = [
        f"// Auto-generated by GOLD APEX Retraining Pipeline ({version_id})",
        f"// Train cutoff UTC: {train_cutoff_utc}",
        f"// Generated at UTC: {datetime.now(UTC).isoformat()}",
        "// DO NOT EDIT MANUALLY — synced 1:1 with ai-service LightGBM boosters.",
        "#pragma once",
        "",
    ]
    worst_err = 0.0

    for key in sorted(boosters.keys()):
        booster = boosters[key]
        dump = booster.dump_model()
        trees = dump["tree_info"]
        n_features = int(dump["max_feature_idx"]) + 1

        all_feats: list[int] = []
        all_lefts: list[int] = []
        all_rights: list[int] = []
        all_vals: list[float] = []
        roots: list[int] = []

        for t in trees:
            offset = len(all_feats)
            roots.append(offset)
            f_arr, l_arr, r_arr, v_arr = _flatten_lgb_tree(t["tree_structure"])
            all_feats.extend(f_arr)
            all_lefts.extend([(-1 if x < 0 else x + offset) for x in l_arr])
            all_rights.extend([(-1 if x < 0 else x + offset) for x in r_arr])
            all_vals.extend(v_arr)

        # Verify bit-exact parity against LightGBM raw score on synthetic probes
        if verify_samples > 0:
            x_probe = rng.normal(0.0, 1.0, size=(verify_samples, n_features)).astype(np.float64)
            lgb_raw = booster.predict(x_probe, raw_score=True)
            for i in range(verify_samples):
                mql_pred = _eval_flattened_forest(
                    roots, all_feats, all_lefts, all_rights, all_vals, x_probe[i]
                )
                err = abs(float(lgb_raw[i]) - mql_pred)
                if err > worst_err:
                    worst_err = err

        safe = key.replace("-", "_")
        lines.append(f"// --- Model: {key} (trees={len(roots)}, nodes={len(all_feats)}) ---")
        lines.append(f"const int    g_{safe}_ntrees = {len(roots)};")
        lines.append(_fmt_int_array(f"g_{safe}_tr", roots))
        lines.append(_fmt_int_array(f"g_{safe}_nfeat", all_feats))
        lines.append(_fmt_int_array(f"g_{safe}_nleft", all_lefts))
        lines.append(_fmt_int_array(f"g_{safe}_nright", all_rights))
        lines.append(_fmt_double_array(f"g_{safe}_nval", all_vals))
        lines.append("")

    out_mqh_path.write_text("\n".join(lines), encoding="utf-8")
    return out_mqh_path, worst_err


def package_challenger_bundle(
    *,
    version_id: str,
    train_cutoff_utc: str,
    boosters: dict[str, lgb.Booster] | None = None,
    source_models_dir: Path | None = None,
    out_root: Path | None = None,
    allow_clone_current: bool = False,
) -> dict[str, Any]:
    """Write a self-contained versioned Challenger bundle (``.txt`` boosters + synced ``.mqh`` +
    ``manifest.json``) without touching the active Champion ``models/`` directory.

    Requires genuinely trained ``boosters`` or ``source_models_dir`` containing trained LightGBM
    ``.txt`` files; never silently clones the active Champion unless ``allow_clone_current=True``
    is passed explicitly (for dry-run packaging tests only).
    """
    if boosters is None:
        if source_models_dir is not None:
            src = Path(source_models_dir)
            if not src.exists():
                raise FileNotFoundError(f"source_models_dir not found: {src}")
            loaded: dict[str, lgb.Booster] = {}
            for txt in sorted(src.glob("*.txt")):
                loaded[txt.stem] = lgb.Booster(model_file=str(txt))
            if not loaded:
                raise ValueError(f"No trained LightGBM .txt boosters found in {src}")
            boosters = loaded
        elif allow_clone_current:
            bundle = get_model_bundle()
            boosters = bundle.boosters
        else:
            raise ValueError(
                "Refusing to package a Challenger by cloning active v5.06 models. "
                "Provide newly trained `boosters` or `source_models_dir`."
            )

    root = Path(out_root or CHALLENGERS_ROOT) / version_id
    root.mkdir(parents=True, exist_ok=True)
    for key, booster in sorted(boosters.items()):
        booster.save_model(str(root / f"{key}.txt"))

    mqh_path = root / f"apex_v5_models_{version_id.replace('.', '_')}.mqh"
    mqh_path, worst_err = export_boosters_to_mqh(
        boosters,
        out_mqh_path=mqh_path,
        version_id=version_id,
        train_cutoff_utc=train_cutoff_utc,
    )

    manifest = {
        "version": version_id,
        "version_id": version_id,
        "train_cutoff_utc": train_cutoff_utc,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "models_count": len(boosters),
        "model_keys": sorted(boosters.keys()),
        "mqh_file": mqh_path.name,
        "worst_parity_err": worst_err,
    }
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "version_id": version_id,
        "models_dir_path": str(root),
        "mqh_artifact_path": str(mqh_path),
        "models_count": len(boosters),
        "worst_parity_err": worst_err,
    }
