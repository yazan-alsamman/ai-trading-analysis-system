"""GOLD APEX v5.06+ live platform endpoints (``/api/v1/apex/*`` & ``/api/v1/admin/apex/*``).

- ``POST /api/v1/apex/events``: Windows VPS ``apex-live-service`` one-way push (``X-API-Key``
  with ``apex:write`` scope, admin-owned keys only).
- ``GET /api/v1/apex/overview``: health, heartbeat status, verified track record, entitlement flag.
- ``GET /api/v1/apex/setups/open`` & ``closed`` & ``/{setup_id}``: live setups with per-user Fit
  Score, optimal lot sizing, Multi-TP options, TreeSHAP drivers, and timeline updates.
- ``GET /api/v1/apex/radar`` & ``POST /api/v1/apex/what-if``: live Near-Miss Radar & What-If.
- ``GET/PUT /api/v1/apex/trader-profile`` & ``POST /api/v1/apex/risk-preview``: Trader DNA wizard.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status

from app.api.deps import AdminUser, ApexWriter, CurrentUser, Principal, SessionDep
from app.api.limits import enforce
from app.core import rate_limit
from app.core.config import get_settings
from app.core.rate_limit import LimiterUnavailable
from app.core.redis import get_redis
from app.schemas.apex import (
    ID_PATTERN,
    ApexChallengerCreateIn,
    ApexChallengerRead,
    ApexClosedPage,
    ApexEventRead,
    ApexEventType,
    ApexOpenPage,
    ApexOverview,
    ApexPillarHealthRead,
    ApexPillarOverrideIn,
    ApexPushRequest,
    ApexPushResult,
    ApexRadarRead,
    ApexRiskPreviewIn,
    ApexRiskPreviewOut,
    ApexSetupRead,
    ApexTraderProfileIn,
    ApexTraderProfileRead,
    ApexWhatIfIn,
    ApexWhatIfOut,
)
from app.schemas.common import Page
from app.services import apex_learning, apex_service

router = APIRouter(prefix="/apex", tags=["apex"])
admin_router = APIRouter(prefix="/admin/apex", tags=["apex"])


async def limit_apex_push(request: Request, principal: ApexWriter) -> Principal:
    """Per-key push rate limit (``APEX_PUSH_PER_MINUTE``) for VPS event batches."""
    settings = get_settings()
    if settings.rate_limit_enabled:
        try:
            decision = await rate_limit.hit(
                get_redis(),
                f"apex-push:{principal.identity}",
                settings.apex_push_per_minute,
                tier="apex",
                group="apex",
            )
        except LimiterUnavailable as exc:
            rate_limit.fail_open.record("apex-push", exc)
        else:
            enforce(request, decision)
    return principal


@router.post(
    "/events",
    response_model=ApexPushResult,
    responses={503: {"description": "APEX_ENABLED=false"}},
)
async def push_events(
    data: ApexPushRequest,
    _: Annotated[Principal, Depends(limit_apex_push)],
    session: SessionDep,
) -> ApexPushResult:
    """Ingest 1-500 ``apex-push/1.0`` events idempotently, materialize setups/radar, and dispatch
    personalized Telegram, Push, Inbox, and WebSocket notifications."""
    if not get_settings().apex_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "GOLD APEX ingest is disabled")
    outcome = await apex_service.ingest_events(session, get_redis(), data.events)
    return ApexPushResult(
        accepted=outcome.accepted,
        duplicates=outcome.duplicates,
        setups_upserted=outcome.setups_upserted,
        notifications_queued=outcome.notifications_queued,
    )


@router.get("/overview", response_model=ApexOverview)
async def overview(user: CurrentUser, session: SessionDep) -> ApexOverview:
    """Engine liveness, active symbols, subscription entitlement, and verified track record."""
    return await apex_service.get_overview(session, user)


@router.get("/setups/open", response_model=ApexOpenPage)
async def open_setups(
    user: CurrentUser,
    session: SessionDep,
    symbol: Annotated[str | None, Query(max_length=24)] = None,
    pillar: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApexOpenPage:
    """Live open/signalled GOLD APEX setups with your personal Fit Score, optimal lot, Multi-TP,
    TreeSHAP drivers, and timeline updates (redacted preview when subscription is required)."""
    items, total, entitled = await apex_service.list_open_setups(
        session, user, symbol=symbol, pillar=pillar, limit=limit, offset=offset
    )
    return ApexOpenPage(
        entitled=entitled,
        subscription_required=get_settings().apex_require_subscription,
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/setups/closed", response_model=ApexClosedPage)
async def closed_setups(
    user: CurrentUser,
    session: SessionDep,
    symbol: Annotated[str | None, Query(max_length=24)] = None,
    pillar: Annotated[str | None, Query(max_length=64)] = None,
    since: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApexClosedPage:
    """Verified closed GOLD APEX track record with R-multiple and Profit Factor summary."""
    items, total, summary = await apex_service.list_closed_setups(
        session, user, symbol=symbol, pillar=pillar, since=since, limit=limit, offset=offset
    )
    return ApexClosedPage(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        summary=summary,
    )


@router.get("/setups/{setup_id}", response_model=ApexSetupRead)
async def get_setup(
    setup_id: Annotated[str, Path(max_length=200, pattern=ID_PATTERN)],
    user: CurrentUser,
    session: SessionDep,
) -> ApexSetupRead:
    """Detailed view of one GOLD APEX setup including TreeSHAP, Multi-TP, updates & personal lot."""
    return await apex_service.get_setup_detail(session, user, setup_id)


@router.get("/radar", response_model=ApexRadarRead)
async def get_radar(
    user: CurrentUser,
    session: SessionDep,
    symbol: Annotated[str, Query(max_length=24)] = "XAUUSD",
) -> ApexRadarRead:
    """Latest Near-Miss Radar & live market context for an active symbol."""
    return await apex_service.get_latest_radar(session, user, symbol=symbol)


@router.get("/trader-profile", response_model=ApexTraderProfileRead)
async def get_trader_profile(user: CurrentUser, session: SessionDep) -> ApexTraderProfileRead:
    """Your Trader DNA profile combined with your base account balance & leverage."""
    prof, risk_row = await apex_service.get_or_create_trader_profile(session, user)
    return apex_service.serialize_trader_profile(prof, risk_row)


@router.put("/trader-profile", response_model=ApexTraderProfileRead)
async def put_trader_profile(
    data: ApexTraderProfileIn,
    user: CurrentUser,
    session: SessionDep,
) -> ApexTraderProfileRead:
    """Save Trader DNA onboarding preferences (style, TP mode, risk limits, Telegram filter)."""
    return await apex_service.update_trader_profile(session, user, data)


@router.post("/risk-preview", response_model=ApexRiskPreviewOut)
async def risk_preview(
    data: ApexRiskPreviewIn,
    user: CurrentUser,
    session: SessionDep,
) -> ApexRiskPreviewOut:
    """Preview personal Fit Score, optimal lot, $1K micro warnings, and 3 Multi-TP plans."""
    return await apex_service.preview_risk(session, user, data)


@router.post("/what-if", response_model=ApexWhatIfOut)
async def what_if(
    data: ApexWhatIfIn,
    user: CurrentUser,
    session: SessionDep,
) -> ApexWhatIfOut:
    """Stateless What-If simulation: check which APEX pillars would trigger at a target price."""
    return await apex_service.run_what_if(session, user, data)


# --- Admin Routes --------------------------------------------------------------------------------


@admin_router.get("/events", response_model=Page[ApexEventRead])
async def admin_list_events(
    _: AdminUser,
    session: SessionDep,
    type: ApexEventType | None = None,  # noqa: A002
    symbol: Annotated[str | None, Query(max_length=24)] = None,
    setup_id: Annotated[str | None, Query(max_length=200)] = None,
    since: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ApexEventRead]:
    """Raw ``apex-push/1.0`` events as received from the VPS (admin only)."""
    items, total = await apex_service.list_events(
        session,
        type_=type,
        symbol=symbol,
        setup_id=setup_id,
        since=since,
        limit=limit,
        offset=offset,
    )
    return Page[ApexEventRead](
        items=[ApexEventRead.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@admin_router.get("/health", response_model=list[ApexPillarHealthRead])
async def admin_pillar_health(
    _: AdminUser,
    session: SessionDep,
) -> list[ApexPillarHealthRead]:
    """Self-Learning Pillar Health Monitor snapshot (admin only)."""
    rows = await apex_service.list_pillar_health(session)
    return [ApexPillarHealthRead.model_validate(r) for r in rows]


@admin_router.post("/health/evaluate", response_model=list[ApexPillarHealthRead])
async def admin_evaluate_pillar_health(
    _: AdminUser,
    session: SessionDep,
) -> list[ApexPillarHealthRead]:
    """Run CUSUM + Bayesian Edge + Slippage Drift audit immediately across all pillars."""
    rows = await apex_learning.evaluate_all_pillars(session)
    return [ApexPillarHealthRead.model_validate(r) for r in rows]


@admin_router.put("/health/{pillar}", response_model=ApexPillarHealthRead)
async def admin_override_pillar_health(
    pillar: Annotated[str, Path(max_length=64, pattern=ID_PATTERN)],
    data: ApexPillarOverrideIn,
    _: AdminUser,
    session: SessionDep,
) -> ApexPillarHealthRead:
    """Manually override a pillar's weight multiplier or Shadow status (null clears override)."""
    row = await apex_learning.override_pillar_health(
        session,
        pillar=pillar,
        override_weight=data.override_weight,
        override_status=data.override_status,
        notes=data.notes,
    )
    return ApexPillarHealthRead.model_validate(row)


@admin_router.get("/challengers", response_model=list[ApexChallengerRead])
async def admin_list_challengers(
    _: AdminUser,
    session: SessionDep,
) -> list[ApexChallengerRead]:
    """List Champion-vs-Challenger retraining runs & promotion audit history."""
    rows = await apex_learning.list_challengers(session)
    return [ApexChallengerRead.model_validate(r) for r in rows]


@admin_router.post(
    "/challengers",
    response_model=ApexChallengerRead,
    status_code=status.HTTP_201_CREATED,
)
async def admin_register_challenger(
    data: ApexChallengerCreateIn,
    _: AdminUser,
    session: SessionDep,
) -> ApexChallengerRead:
    """Register and gate-check a new Challenger retraining run (e.g. v5.07 for 2027)."""
    row = await apex_learning.register_challenger(
        session,
        version_id=data.version_id,
        train_cutoff_utc=data.train_cutoff_utc,
        wf_metrics=data.wf_metrics,
        stress_metrics=data.stress_metrics,
        placebo_p=data.placebo_p,
        max_parity_err=data.max_parity_err,
        mqh_artifact_path=data.mqh_artifact_path,
        models_dir_path=data.models_dir_path,
    )
    return ApexChallengerRead.model_validate(row)


@admin_router.post("/challengers/{challenger_id}/promote", response_model=ApexChallengerRead)
async def admin_promote_challenger(
    challenger_id: uuid.UUID,
    admin: AdminUser,
    session: SessionDep,
) -> ApexChallengerRead:
    """Human-in-the-Loop Approve & Promote a gate-passing Challenger model."""
    row = await apex_learning.promote_challenger(session, admin, challenger_id)
    return ApexChallengerRead.model_validate(row)


@admin_router.post("/challengers/{challenger_id}/rollback", response_model=ApexChallengerRead)
async def admin_rollback_challenger(
    challenger_id: uuid.UUID,
    admin: AdminUser,
    session: SessionDep,
) -> ApexChallengerRead:
    """Roll back an active promoted Challenger to the frozen baseline Champion (v5.06.0)."""
    row = await apex_learning.rollback_challenger(session, admin, challenger_id)
    return ApexChallengerRead.model_validate(row)
