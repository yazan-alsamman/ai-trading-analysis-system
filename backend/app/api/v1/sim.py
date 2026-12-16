"""Trading coach simulator (docs/coach-simulator.md): historical gold scenarios replayed bar by
bar on a virtual account, a rule score out of 100 and an AI coaching report. JWT only; off
unless ``SIM_COACH_ENABLED``."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.common import Page
from app.schemas.sim import (
    SimAdvance,
    SimAdvanceRead,
    SimBar,
    SimClose,
    SimLevelsUpdate,
    SimOrderCreate,
    SimScenarioRead,
    SimSessionItem,
    SimSessionRead,
    SimStart,
)
from app.sim import engine, service

router = APIRouter(prefix="/me/sim", tags=["coach-simulator"])


async def _view(session, sim):
    data = await service.view(session, sim)
    await session.commit()
    return data


@router.get("/scenarios", response_model=list[SimScenarioRead])
async def list_scenarios(user: CurrentUser, session: SessionDep):
    """The scenarios; `available` is false until their bars are imported on the server."""
    service.require_enabled()
    return await service.list_scenarios(session)


@router.post(
    "/sessions",
    response_model=SimSessionRead,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "`not_available`, `too_many_sessions`"}},
)
async def start_session(data: SimStart, user: CurrentUser, session: SessionDep):
    """Start a scenario: a fresh virtual account, the cursor at the scenario's start."""
    sim = await service.start(session, user, data.scenario_key, data.step)
    return await _view(session, sim)


@router.get("/sessions", response_model=Page[SimSessionItem])
async def list_sessions(
    user: CurrentUser,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = await service.list_sessions(session, user, limit, offset)
    return Page[SimSessionItem](items=items, total=total, limit=limit, offset=offset)


@router.get("/sessions/{session_id}", response_model=SimSessionRead)
async def get_session(session_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    sim = await service._load(session, user, session_id)
    return await _view(session, sim)


@router.get("/sessions/{session_id}/bars", response_model=list[SimBar])
async def get_bars(
    session_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    timeframe: Annotated[Literal["1m", "5m", "15m", "1h", "4h"], Query()] = "5m",
):
    """Every bar from the scenario's history start up to the cursor, never after it."""
    return await service.chart(session, user, session_id, timeframe)


@router.post("/sessions/{session_id}/advance", response_model=SimAdvanceRead)
async def advance(data: SimAdvance, session_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Reveal the next `steps` bars (step timeframe), or jump to 15 minutes before the next
    high-impact USD event (`to: next_event`). Pending orders and SL/TP run on every 1m bar.
    Reaching the end finishes the session (score and report)."""
    sim, bars, log = await service.advance(session, user, session_id, steps=data.steps, to=data.to)
    return {"session": await _view(session, sim), "bars": bars, "log": log}


@router.post("/sessions/{session_id}/orders", response_model=SimSessionRead)
async def place_order(
    data: SimOrderCreate, session_id: uuid.UUID, user: CurrentUser, session: SessionDep
):
    """A market order fills at the last revealed close; limit / stop orders wait for a bar."""
    sim, _ = await service.act(
        session, user, session_id, engine.place_order,
        side=data.side, type_=data.type, lots=data.lots, price=data.price,
        stop_loss=data.stop_loss, take_profit=data.take_profit, note=data.note, tags=data.tags,
    )  # fmt: skip
    return await _view(session, sim)


@router.delete("/sessions/{session_id}/orders/{order_id}", response_model=SimSessionRead)
async def cancel_order(
    session_id: uuid.UUID, order_id: int, user: CurrentUser, session: SessionDep
):
    sim, _ = await service.act(session, user, session_id, engine.cancel_order, order_id=order_id)
    return await _view(session, sim)


@router.patch("/sessions/{session_id}/positions/{position_id}", response_model=SimSessionRead)
async def update_position(
    data: SimLevelsUpdate,
    session_id: uuid.UUID,
    position_id: int,
    user: CurrentUser,
    session: SessionDep,
):
    """Move (or remove with null) the stop loss and take profit. A widened stop is scored."""
    sim, _ = await service.act(
        session, user, session_id, engine.update_levels, position_id=position_id,
        stop_loss=data.stop_loss, take_profit=data.take_profit,
    )  # fmt: skip
    return await _view(session, sim)


@router.post("/sessions/{session_id}/positions/{position_id}/close", response_model=SimSessionRead)
async def close_position(
    session_id: uuid.UUID,
    position_id: int,
    user: CurrentUser,
    session: SessionDep,
    data: SimClose | None = None,
):
    """Close the position, or only ``lots`` of it (a partial close, scored as management)."""
    sim, _ = await service.act(
        session, user, session_id, engine.close_position, position_id=position_id,
        lots=data.lots if data else None,
    )  # fmt: skip
    return await _view(session, sim)


@router.post("/sessions/{session_id}/finish", response_model=SimSessionRead)
async def finish(session_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """End now: positions close at the last revealed price, then the score and the report."""
    sim = await service.finish(session, user, session_id)
    return await _view(session, sim)


@router.post("/sessions/{session_id}/abandon", response_model=SimSessionRead)
async def abandon(session_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Drop the session without a score (frees an active slot)."""
    sim = await service.abandon(session, user, session_id)
    return await _view(session, sim)


@router.post("/sessions/{session_id}/report", response_model=SimSessionRead)
async def regenerate_report(session_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Write the AI report again (when the first one came from the template)."""
    sim = await service.regenerate_report(session, user, session_id)
    return await _view(session, sim)
