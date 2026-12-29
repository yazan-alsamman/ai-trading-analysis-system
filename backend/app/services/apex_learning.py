"""Self-Learning Pillar Health Monitor & Champion-vs-Challenger Retraining Governance.

1. **Daily Self-Learning Pillar Health Monitor** (``evaluate_all_pillars``):
   - Computes rolling live PF, Avg R, one-sided lower Page-Hinkley/CUSUM drift score,
     Bayesian posterior probability of positive edge ``P(mean_R > 0 | data)``, and average
     execution slippage drift across the last 60 closed trades per pillar.
   - Suggests safe bounded weights only (``1.0x`` healthy -> ``0.8x`` watch -> ``0.5x`` dampened
     -> ``0.0x`` shadow); NEVER auto-raises risk above ``1.0x`` and NEVER discards Admin overrides.
2. **Human-in-the-Loop Champion vs Challenger Governance**:
   - Registers Challenger runs (e.g. ``v5.07.0`` with ``2026-12-31`` cutoff for 2027 trading),
     enforces 7 institutional gates (Purged WF PF/Sharpe/DD/Fold floor + Stress 40pt + Placebo
     p < 0.05 + MQL5 parity), and handles explicit Admin ``Approve/Promote`` and ``Rollback``.
"""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.apex import ApexModelChallenger, ApexPillarHealth, ApexSetup
from app.models.user import User
from app.services import apex_ai_client
from app.services.apex_risk import PILLAR_META

# Institutional gate thresholds (mirrored identically with ai-service/app/apex_core/retraining.py)
GATE_THRESHOLDS = {
    "min_wf_pf": 1.25,
    "min_wf_sharpe": 1.80,
    "max_wf_dd_pct": 16.0,
    "min_fold_pf": 1.05,
    "min_stress_pf": 1.15,
    "max_placebo_p": 0.05,
    "max_parity_err": 1e-8,
}

# Self-Learning CUSUM & Bayesian Edge parameters
# Monte-Carlo calibrated for 2R/1R asymmetric payouts so a healthy +0.15R pillar triggers
# Shadow in < 2.5% of 60-trade windows (well below the 5% false-positive ceiling), while a
# truly broken negative-edge pillar still triggers Auto-Shadow promptly.
BASELINE_MU_R = 0.0  # neutral reference for negative-edge drift detection
CUSUM_SLACK_K = 0.25  # slack allowance so normal 2R/1R losing streaks don't false-alarm
PRIOR_MU = 0.06  # weakly informative prior on mean R
PRIOR_SD = 0.35
DEFAULT_OBS_SD = 1.15
MIN_SAMPLE_FOR_SLIPPAGE = 12
MIN_SAMPLE_FOR_PENALTY = 15
WINDOW_MAX_TRADES = 60


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def compute_pillar_health_metrics(
    r_values: list[float],
    slippages_pts: list[float],
) -> dict[str, Any]:
    """Compute CUSUM negative drift, Bayesian Edge posterior, live PF, and safe suggested weight."""
    n = len(r_values)
    avg_slip = round(sum(slippages_pts) / len(slippages_pts), 2) if slippages_pts else 0.0

    if n == 0:
        return {
            "window_trades": 0,
            "live_pf": None,
            "live_avg_r": None,
            "cusum_score": 0.0,
            "bayesian_edge_prob": round(_normal_cdf(PRIOR_MU / PRIOR_SD), 4),
            "avg_slippage_pts": avg_slip,
            "status": "healthy",
            "suggested_weight": 1.0,
            "notes": "No closed live trades yet — full baseline weight active.",
        }

    gross_pos = sum(r for r in r_values if r > 0)
    gross_neg = abs(sum(r for r in r_values if r < 0))
    live_pf = (
        round(gross_pos / gross_neg, 3)
        if gross_neg > 1e-9
        else (round(min(gross_pos + 1.0, 9.99), 3) if gross_pos > 0 else 0.0)
    )
    mean_r = sum(r_values) / n

    # Sample std with floor so tiny variance doesn't over-concentrate posterior
    if n >= 2:
        var = sum((r - mean_r) ** 2 for r in r_values) / (n - 1)
        obs_sd = max(0.50, math.sqrt(var))
    else:
        obs_sd = DEFAULT_OBS_SD

    # Conjugate Normal-Normal posterior for true mean R -> P(mu > 0 | data)
    prior_prec = 1.0 / (PRIOR_SD**2)
    like_prec = n / (obs_sd**2)
    post_var = 1.0 / (prior_prec + like_prec)
    post_mu = post_var * (prior_prec * PRIOR_MU + like_prec * mean_r)
    post_sd = math.sqrt(post_var)
    bayes_prob = _normal_cdf(post_mu / max(post_sd, 1e-9))

    # One-sided lower CUSUM tracking sustained negative drift below (BASELINE_MU_R - CUSUM_SLACK_K)
    cusum = 0.0
    max_cusum = 0.0
    for r in r_values:
        # positive increment when realized R is worse than expected target minus slack
        step = (BASELINE_MU_R - CUSUM_SLACK_K) - r
        cusum = max(0.0, cusum + step)
        if cusum > max_cusum:
            max_cusum = cusum
    # Use current active CUSUM (so recovering pillars naturally heal back toward 0!)
    cusum_score = round(cusum, 3)

    # Safe decision tiers (bounded to [0.0, 1.0])
    # Calibrated against 2R/1R variance (< 5% false-positive Shadow on healthy +0.15R pillars)
    if n < MIN_SAMPLE_FOR_SLIPPAGE:
        st, weight = "healthy", 1.0
        note = f"Warm-up window ({n}/{MIN_SAMPLE_FOR_PENALTY} closed trades) — monitoring only."
    elif n < MIN_SAMPLE_FOR_PENALTY:
        if avg_slip > 45.0:
            st, weight = "dampened", 0.5
            note = (
                f"Risk dampened to 0.5x due to severe slippage ({avg_slip:.1f}pt over {n} trades)."
            )
        elif avg_slip > 32.0:
            st, weight = "watch", 0.8
            note = f"Elevated slippage watch ({avg_slip:.1f}pt over {n} trades)."
        else:
            st, weight = "healthy", 1.0
            note = f"Warm-up window ({n}/{MIN_SAMPLE_FOR_PENALTY} closed trades) — monitoring only."
    elif cusum_score >= 9.0 or (n >= 25 and bayes_prob < 0.05):
        st, weight = "shadow", 0.0
        note = (
            f"Auto-Shadow triggered (CUSUM={cusum_score:.2f}, Bayesian Edge={bayes_prob:.1%}, "
            f"PF={live_pf:.2f})."
        )
    elif (
        cusum_score >= 6.0 or (n >= 20 and (bayes_prob < 0.15 or live_pf < 0.85)) or avg_slip > 45.0
    ):
        st, weight = "dampened", 0.5
        note = (
            f"Risk dampened to 0.5x (CUSUM={cusum_score:.2f}, PF={live_pf:.2f}, "
            f"Slippage={avg_slip:.1f}pt)."
        )
    elif cusum_score >= 4.0 or live_pf < 1.00 or avg_slip > 32.0:
        st, weight = "watch", 0.8
        note = f"Elevated drift watch (CUSUM={cusum_score:.2f}, PF={live_pf:.2f})."
    else:
        st, weight = "healthy", 1.0
        note = f"Healthy live edge (PF={live_pf:.2f}, Bayesian Edge={bayes_prob:.1%})."

    return {
        "window_trades": n,
        "live_pf": live_pf,
        "live_avg_r": round(mean_r, 4),
        "cusum_score": cusum_score,
        "bayesian_edge_prob": round(bayes_prob, 4),
        "avg_slippage_pts": avg_slip,
        "status": st,
        "suggested_weight": weight,
        "notes": note,
    }


async def evaluate_all_pillars(session: AsyncSession) -> list[ApexPillarHealth]:
    """Recompute Self-Learning health metrics for every active GOLD APEX & companion pillar."""
    now = datetime.now(UTC)
    closed_rows = list(
        await session.scalars(
            select(ApexSetup)
            .where(ApexSetup.state == "closed")
            .order_by(ApexSetup.closed_at.asc(), ApexSetup.created_at.asc())
        )
    )
    by_pillar: dict[str, list[ApexSetup]] = {}
    for row in closed_rows:
        by_pillar.setdefault(row.pillar, []).append(row)

    all_pillars = sorted(set(PILLAR_META.keys()) | set(by_pillar.keys()))
    updated_rows: list[ApexPillarHealth] = []

    for pillar in all_pillars:
        meta = PILLAR_META.get(pillar)
        sym = (
            meta.symbol
            if meta
            else (by_pillar[pillar][-1].symbol if pillar in by_pillar else "XAUUSD")
        )
        window = (by_pillar.get(pillar) or [])[-WINDOW_MAX_TRADES:]
        r_vals = [float(s.realized_r) for s in window if s.realized_r is not None]
        slips = [float(s.slippage_pts) for s in window if s.slippage_pts is not None]
        metrics = compute_pillar_health_metrics(r_vals, slips)

        existing = await session.get(ApexPillarHealth, pillar)
        if existing is None:
            existing = ApexPillarHealth(
                pillar=pillar,
                symbol=sym,
                updated_at=now,
                **metrics,
            )
            session.add(existing)
        else:
            existing.symbol = sym
            existing.window_trades = metrics["window_trades"]
            existing.live_pf = metrics["live_pf"]
            existing.live_avg_r = metrics["live_avg_r"]
            existing.cusum_score = metrics["cusum_score"]
            existing.bayesian_edge_prob = metrics["bayesian_edge_prob"]
            existing.avg_slippage_pts = metrics["avg_slippage_pts"]
            existing.status = metrics["status"]
            existing.suggested_weight = metrics["suggested_weight"]
            # Preserve manual admin notes if override is active
            if existing.override_status is None and existing.override_weight is None:
                existing.notes = metrics["notes"]
            existing.updated_at = now
        updated_rows.append(existing)

    await session.commit()
    return updated_rows


async def override_pillar_health(
    session: AsyncSession,
    *,
    pillar: str,
    override_weight: float | None,
    override_status: str | None,
    notes: str | None,
) -> ApexPillarHealth:
    """Admin manual override of a pillar's risk multiplier or Shadow status."""
    now = datetime.now(UTC)
    row = await session.get(ApexPillarHealth, pillar)
    if row is None:
        meta = PILLAR_META.get(pillar)
        row = ApexPillarHealth(
            pillar=pillar,
            symbol=meta.symbol if meta else "XAUUSD",
            updated_at=now,
        )
        session.add(row)
    row.override_weight = override_weight
    row.override_status = override_status
    if notes is not None:
        row.notes = notes
    row.updated_at = now
    await session.commit()
    await session.refresh(row)
    return row


# --- Champion vs Challenger Governance -----------------------------------------------------------


def evaluate_challenger_gates_local(
    *,
    wf_metrics: dict[str, Any],
    stress_metrics: dict[str, Any],
    placebo_p: float | None,
    max_parity_err: float = 0.0,
) -> dict[str, Any]:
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
    return {"passed": all(checks.values()), "checks": checks}


async def list_challengers(session: AsyncSession) -> list[ApexModelChallenger]:
    return list(
        await session.scalars(
            select(ApexModelChallenger).order_by(ApexModelChallenger.created_at.desc())
        )
    )


async def register_challenger(
    session: AsyncSession,
    *,
    version_id: str,
    train_cutoff_utc: datetime,
    wf_metrics: dict[str, Any],
    stress_metrics: dict[str, Any],
    placebo_p: float | None,
    max_parity_err: float = 0.0,
    mqh_artifact_path: str | None = None,
    models_dir_path: str | None = None,
) -> ApexModelChallenger:
    existing = await session.scalar(
        select(ApexModelChallenger).where(ApexModelChallenger.version_id == version_id)
    )
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Challenger version '{version_id}' already exists",
        )

    gate_eval = evaluate_challenger_gates_local(
        wf_metrics=wf_metrics,
        stress_metrics=stress_metrics,
        placebo_p=placebo_p,
        max_parity_err=max_parity_err,
    )
    enriched_wf = {
        **wf_metrics,
        "gate_checks": gate_eval["checks"],
        "max_parity_err": max_parity_err,
    }
    row = ApexModelChallenger(
        id=uuid.uuid4(),
        version_id=version_id,
        status="passed_gates" if gate_eval["passed"] else "failed_gates",
        train_cutoff_utc=train_cutoff_utc,
        wf_metrics=enriched_wf,
        stress_metrics=stress_metrics,
        placebo_p=placebo_p,
        mqh_artifact_path=mqh_artifact_path,
        models_dir_path=models_dir_path,
        created_at=datetime.now(UTC),
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def promote_challenger(
    session: AsyncSession, admin: User, challenger_id: uuid.UUID
) -> ApexModelChallenger:
    row = await session.get(ApexModelChallenger, challenger_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Challenger run not found")
    if row.status != "passed_gates":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Cannot promote challenger in status '{row.status}'; must pass all gates first",
        )
    now = datetime.now(UTC)
    prev_promoted = list(
        await session.scalars(
            select(ApexModelChallenger).where(ApexModelChallenger.status == "promoted")
        )
    )
    for old in prev_promoted:
        old.status = "rolled_back"

    row.status = "promoted"
    row.approved_by = admin.id
    row.promoted_at = now
    reload_info = await apex_ai_client.reload_models(models_dir=row.models_dir_path)
    if reload_info is not None:
        row.wf_metrics = {
            **(row.wf_metrics or {}),
            "runtime_reloaded": True,
            "active_runtime_version": reload_info.get("version"),
        }
    await session.commit()
    await session.refresh(row)
    return row


async def rollback_challenger(
    session: AsyncSession, admin: User, challenger_id: uuid.UUID
) -> ApexModelChallenger:
    row = await session.get(ApexModelChallenger, challenger_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Challenger run not found")
    if row.status != "promoted":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Only an active promoted challenger can be rolled back (current: '{row.status}')",
        )
    row.status = "rolled_back"
    row.approved_by = admin.id
    reload_info = await apex_ai_client.reload_models(models_dir=None)
    if reload_info is not None:
        row.wf_metrics = {
            **(row.wf_metrics or {}),
            "runtime_reloaded": True,
            "rolled_back_to_version": reload_info.get("version"),
        }
    await session.commit()
    await session.refresh(row)
    return row
