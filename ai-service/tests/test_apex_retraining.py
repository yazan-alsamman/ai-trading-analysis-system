"""Verification suite for Phase 4 AI-Service Challenger Retraining & Synced ``.mqh`` Exporter."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.apex_core.retraining import (
    evaluate_challenger_gates,
    package_challenger_bundle,
)
from app.main import app


def test_challenger_gates_pass_and_fail() -> None:
    good = evaluate_challenger_gates(
        wf_metrics={"pf": 1.38, "sharpe": 3.45, "max_dd_pct": 10.2, "fold_pfs": [1.18, 1.32, 1.41]},
        stress_metrics={"pf_40pt": 1.24},
        placebo_p=0.008,
        max_parity_err=1.2e-10,
    )
    assert good.passed is True
    assert all(good.checks.values())

    bad = evaluate_challenger_gates(
        wf_metrics={"pf": 1.12, "sharpe": 1.20, "max_dd_pct": 21.0, "fold_pfs": [0.92, 1.30]},
        stress_metrics={"pf_40pt": 1.04},
        placebo_p=0.14,
        max_parity_err=1e-4,
    )
    assert bad.passed is False
    assert not any(bad.checks.values())
    assert len(bad.reasons_ar) == 7
    assert len(bad.reasons_en) == 7


def test_package_challenger_bundle_bit_exact_mqh_export(tmp_path: Path) -> None:
    """Exports all 19 real GOLD APEX boosters to synced .txt + .mqh and checks parity < 1e-8."""
    res = package_challenger_bundle(
        version_id="v5.07.0-test",
        train_cutoff_utc="2026-12-31T23:59:59Z",
        out_root=tmp_path,
        allow_clone_current=True,
    )
    assert res["models_count"] == 19
    assert res["worst_parity_err"] < 1e-8
    mqh = Path(res["mqh_artifact_path"])
    assert mqh.exists()
    content = mqh.read_text(encoding="utf-8")
    assert "#pragma once" in content
    assert "2026-12-31T23:59:59Z" in content
    assert "g_p03_round50_ai_h1_ntrees" in content or "ntrees" in content
    assert (Path(res["models_dir_path"]) / "manifest.json").exists()


def test_retrain_evaluate_gates_api_endpoint() -> None:
    client = TestClient(app)
    resp = client.post(
        "/v1/apex/retrain/evaluate-gates",
        json={
            "wf_metrics": {"pf": 1.36, "sharpe": 3.2, "max_dd_pct": 9.8, "fold_pfs": [1.15, 1.36]},
            "stress_metrics": {"pf_40pt": 1.21},
            "placebo_p": 0.012,
            "max_parity_err": 5e-11,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["passed"] is True
