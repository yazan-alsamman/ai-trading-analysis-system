"""TRIAD (docs/triad.md): the MT5 gold engine on the VPS pushes its events here; the app and the
website read them.

Advisory and demo only. The push needs an API key with ``triad:write`` (admin keys only) in
``X-API-Key``. The reads need a login (never an API key, never ``signals:read``): every user
when ``TRIAD_READS_FOR_ALL_USERS`` is on, otherwise admins only. The raw events and the engine's
alert messages are always admin-only. Nothing here sends anything back to the engine."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status

from app.api.deps import AdminUser, CurrentUser, Principal, SessionDep, TriadWriter
from app.api.limits import enforce
from app.core import rate_limit
from app.core.config import get_settings
from app.core.rate_limit import LimiterUnavailable
from app.core.redis import get_redis
from app.models.user import User, UserRole
from app.schemas.common import Page
from app.schemas.triad import (
    ID_PATTERN,
    Brain,
    EventType,
    TriadClosedPage,
    TriadEventRead,
    TriadPushRequest,
    TriadPushResult,
    TriadSetupRead,
    TriadStatus,
)
from app.services import triad_service

router = APIRouter(prefix="/triad", tags=["triad"])


async def get_triad_reader(user: CurrentUser) -> User:
    """A login; regular users only while ``TRIAD_READS_FOR_ALL_USERS`` is on."""
    if user.role != UserRole.admin and not get_settings().triad_reads_for_all_users:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "TRIAD signals are for admins only")
    return user


TriadReader = Annotated[User, Depends(get_triad_reader)]
admin_router = APIRouter(prefix="/admin/triad", tags=["triad"])


async def limit_push(request: Request, principal: TriadWriter) -> Principal:
    """``TRIAD_PUSH_PER_MINUTE`` pushes per minute per key (or admin login), on top of the
    normal per-identity limit."""
    settings = get_settings()
    if settings.rate_limit_enabled:
        try:
            decision = await rate_limit.hit(
                get_redis(),
                f"triad-push:{principal.identity}",
                settings.triad_push_per_minute,
                tier="triad",
                group="triad",
            )
        except LimiterUnavailable as exc:
            rate_limit.fail_open.record("triad-push", exc)
        else:
            enforce(request, decision)
    return principal


@router.post(
    "/events",
    response_model=TriadPushResult,
    responses={503: {"description": "TRIAD_ENABLED=false"}},
)
async def push_events(
    data: TriadPushRequest,
    _: Annotated[Principal, Depends(limit_push)],
    session: SessionDep,
):
    """Store 1-500 TRIAD events (contract ``triad-push/0.1``), upserting on ``event_id``: a
    resend is a no-op (``duplicates``). Events may arrive in any ``seq`` order. One bad event
    rejects the whole batch with 422 and its index in ``loc``; nothing is stored then."""
    if not get_settings().triad_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "TRIAD ingest is not enabled")
    outcome = await triad_service.push(session, data.events)
    return TriadPushResult(
        accepted=outcome.inserted + outcome.updated,
        duplicates=outcome.duplicates,
        updated=outcome.updated,
    )


@router.get("/status", response_model=TriadStatus)
async def triad_status(user: TriadReader, session: SessionDep):
    """Service health from the last heartbeat of each brain and service (stale after
    ``TRIAD_HEARTBEAT_STALE_SECONDS``) and the latest model per brain. ``alerts`` (the engine's
    own messages) are filled for admins only."""
    settings = get_settings()
    return await triad_service.status(
        session,
        enabled=settings.triad_enabled,
        stale_after=settings.triad_heartbeat_stale_seconds,
        with_alerts=user.role == UserRole.admin,
    )


@router.get("/setups/open", response_model=Page[TriadSetupRead])
async def open_setups(
    _: TriadReader,
    session: SessionDep,
    brain: Brain | None = None,
    symbol: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Open signals: signalled (``expired`` once the time stop passed with no trade) or with an
    open trade on the demo account. Newest activity first."""
    items, total = await triad_service.open_setups(
        session, brain=brain, symbol=symbol, limit=limit, offset=offset
    )
    return Page[TriadSetupRead](items=items, total=total, limit=limit, offset=offset)


@router.get("/setups/closed", response_model=TriadClosedPage)
async def closed_setups(
    _: TriadReader,
    session: SessionDep,
    brain: Brain | None = None,
    symbol: Annotated[str | None, Query(max_length=20)] = None,
    since: datetime | None = None,
    source: Literal["demo_account", "paper", "all"] = "demo_account",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Closed trades with R, newest first, and a summary over every match. ``source``:
    ``demo_account`` (MT5 fills on the demo account, the default), ``paper`` (LEVELS' virtual
    tracker, incl. the observation books) or ``all``. Never mix them in one figure unless asked."""
    items, total, summary = await triad_service.closed_setups(
        session,
        brain=brain,
        symbol=symbol,
        since=since,
        limit=limit,
        offset=offset,
        source=source,
    )
    return TriadClosedPage(items=items, total=total, limit=limit, offset=offset, summary=summary)


@router.get("/setups/{setup_id}", response_model=TriadSetupRead)
async def get_setup(
    setup_id: Annotated[str, Path(max_length=200, pattern=ID_PATTERN)],
    _: TriadReader,
    session: SessionDep,
):
    setup = await triad_service.get_setup(session, setup_id)
    if setup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Setup not found")
    return setup


@admin_router.get("/events", response_model=Page[TriadEventRead])
async def list_events(
    _: AdminUser,
    session: SessionDep,
    type: EventType | None = None,  # noqa: A002 (the query parameter's name)
    brain: Brain | None = None,
    setup_id: Annotated[str | None, Query(max_length=200)] = None,
    since: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """The raw events as sent, newest ``ts`` first."""
    items, total = await triad_service.list_events(
        session,
        type_=type,
        brain=brain,
        setup_id=setup_id,
        since=since,
        limit=limit,
        offset=offset,
    )
    return Page[TriadEventRead](items=items, total=total, limit=limit, offset=offset)
