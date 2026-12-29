"""Stateless FastAPI router for APEX Core mounted under ``/v1/apex/*`` in ``ai-service``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.apex_core import APEX_SCHEMA_VERSION, APEX_VERSION
from app.apex_core.config import ALL_PILLARS, active_symbols
from app.apex_core.explainer import explain_apex_setup
from app.apex_core.models_loader import get_model_bundle
from app.apex_core.multi_tp import build_multi_tp_plan
from app.apex_core.retraining import evaluate_challenger_gates, package_challenger_bundle
from app.apex_core.risk_fit import compute_risk_fit
from app.apex_core.schemas import (
    Direction,
    ExplainApexRequest,
    ExplainApexResponse,
    MultiTpPlan,
    RiskFitRequest,
    RiskFitResult,
    ShapExplanation,
    WhatIfRequest,
    WhatIfResponse,
)
from app.apex_core.shap_explainer import explain_tree_shap
from app.apex_core.what_if import simulate_what_if

router = APIRouter(prefix="/v1/apex", tags=["apex"])


class MultiTpRequest(BaseModel):
    symbol: str = "XAUUSD"
    pillar: str
    direction: Direction
    entry_price: float = Field(..., gt=0)
    sl_price: float = Field(..., gt=0)
    sl_dist: float | None = None
    structural_levels: list[float] | None = None
    datr: float | None = None


class ShapScoreRequest(BaseModel):
    pillar: str
    features: list[float]
    percentile_score: float = Field(default=0.75, ge=0.0, le=1.0)
    top_k: int = Field(default=5, ge=1, le=20)


class ChallengerGateRequest(BaseModel):
    wf_metrics: dict[str, Any]
    stress_metrics: dict[str, Any]
    placebo_p: float | None = None
    max_parity_err: float = 0.0


class ChallengerExportRequest(BaseModel):
    version_id: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    train_cutoff_utc: str = "2026-12-31T23:59:59Z"
    source_models_dir: str | None = None


class ModelReloadRequest(BaseModel):
    models_dir: str | None = None


@router.get("/health")
def apex_health() -> dict[str, Any]:
    """Return APEX Core readiness, loaded LightGBM model count, and active symbols."""
    try:
        bundle = get_model_bundle()
        models_loaded = len(bundle.boosters)
        version = bundle.version
        train_cutoff = bundle.manifest.get("train_cutoff_utc")
        status = "ok"
    except FileNotFoundError:
        models_loaded = 0
        version = APEX_VERSION
        train_cutoff = None
        status = "models_missing"
    return {
        "status": status,
        "engine": "GOLD_APEX",
        "version": version,
        "schema": APEX_SCHEMA_VERSION,
        "models_loaded": models_loaded,
        "train_cutoff_utc": train_cutoff,
        "active_symbols": active_symbols(),
        "active_gold_pillars": [
            p.pillar_id for p in ALL_PILLARS.values() if p.symbol == "XAUUSD" and p.enabled
        ],
    }


@router.post("/risk-fit", response_model=RiskFitResult)
def apex_risk_fit(req: RiskFitRequest) -> RiskFitResult:
    """Compute Trader DNA Fit Score (0-100), optimal lot, and $1K micro-account guards."""
    return compute_risk_fit(req.profile, req.setup)


@router.post("/multi-tp", response_model=MultiTpPlan)
def apex_multi_tp(req: MultiTpRequest) -> MultiTpPlan:
    """Generate Conservative, Balanced (official v5.06), and Runner physical Multi-TP plans."""
    return build_multi_tp_plan(
        symbol=req.symbol,
        pillar=req.pillar,
        direction=req.direction,
        entry_price=req.entry_price,
        sl_price=req.sl_price,
        sl_dist=req.sl_dist,
        structural_levels=req.structural_levels,
        datr=req.datr,
    )


@router.post("/explain", response_model=ExplainApexResponse)
def apex_explain(req: ExplainApexRequest) -> ExplainApexResponse:
    """Explain an APEX setup in AR/EN using TreeSHAP + Grounded LLM + verify.py."""
    return explain_apex_setup(req)


@router.post("/what-if", response_model=WhatIfResponse)
def apex_what_if(req: WhatIfRequest) -> WhatIfResponse:
    """Simulate which APEX pillars trigger if price closes at ``target_price`` now."""
    try:
        return simulate_what_if(req)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/shap-score", response_model=ShapExplanation)
def apex_shap_score(req: ShapScoreRequest) -> ShapExplanation:
    """Compute exact TreeSHAP attribution for a given AI pillar & feature vector."""
    spec = ALL_PILLARS.get(req.pillar)
    if spec is None or not spec.heads:
        raise HTTPException(status_code=422, detail=f"Pillar '{req.pillar}' has no ML heads.")
    try:
        return explain_tree_shap(
            pillar_id=req.pillar,
            x_row=np.asarray(req.features, dtype=np.float32),
            percentile_score=req.percentile_score,
            threshold=spec.threshold,
            top_k=req.top_k,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/retrain/evaluate-gates")
def apex_evaluate_gates(req: ChallengerGateRequest) -> dict[str, Any]:
    """Evaluate Purged WF, Stress 40pt, Placebo & MQL5 parity gates for a Challenger model."""
    res = evaluate_challenger_gates(
        wf_metrics=req.wf_metrics,
        stress_metrics=req.stress_metrics,
        placebo_p=req.placebo_p,
        max_parity_err=req.max_parity_err,
    )
    return {
        "passed": res.passed,
        "checks": res.checks,
        "reasons_en": res.reasons_en,
        "reasons_ar": res.reasons_ar,
    }


@router.post("/retrain/export-mqh")
def apex_export_mqh(req: ChallengerExportRequest) -> dict[str, Any]:
    """Package a synced Challenger bundle from trained boosters in ``source_models_dir``."""
    try:
        return package_challenger_bundle(
            version_id=req.version_id,
            train_cutoff_utc=req.train_cutoff_utc,
            source_models_dir=Path(req.source_models_dir) if req.source_models_dir else None,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/models/reload")
def apex_reload_models(req: ModelReloadRequest) -> dict[str, Any]:
    """Hot-reload active APEX LightGBM boosters from a promoted Challenger bundle (or default)."""
    target_dir = Path(req.models_dir) if req.models_dir else None
    try:
        bundle = get_model_bundle(force_reload=True, models_dir=target_dir)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "status": "reloaded",
        "version": bundle.version,
        "models_dir": str(bundle.models_dir),
        "models_loaded": len(bundle.boosters),
        "train_cutoff_utc": bundle.manifest.get("train_cutoff_utc")
        or bundle.manifest.get("training_cutoff"),
    }
