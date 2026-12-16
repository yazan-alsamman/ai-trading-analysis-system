"""Coach simulator sessions (docs/coach-simulator.md): start, reveal bars, trade, finish.

The server owns the replay: ``sim_sessions.cursor`` is the end of what the user has seen and
every query of ``sim_candles`` for a session stops before it, so no future bar ever leaves the
server. Each action loads the row ``FOR UPDATE``, applies the pure engine (``engine.py``) and
stores the state back.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.economic_event import EconomicEvent
from app.models.sim import SimCandle, SimSession
from app.models.user import User
from app.sim import engine, report, scoring
from app.sim.engine import Bar, SimError, SimState
from app.sim.scenarios import SCENARIOS, Scenario, get

STEPS: dict[str, timedelta] = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
}
CHART_TIMEFRAMES: dict[str, timedelta] = {**STEPS, "4h": timedelta(hours=4)}
MAX_STEPS = 500  # bars of the step timeframe per advance
MAX_1M_ROWS = 60_000
NEWS_LEAD = timedelta(minutes=15)  # "next event" stops this long before the release
EVENT_CURRENCY = "USD"


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code, {"code": code, "message": message})


def require_enabled() -> None:
    if not get_settings().sim_coach_enabled:
        raise _error(503, "not_configured", "the coach simulator is turned off")


def _sim_error(exc: SimError) -> HTTPException:
    return _error(exc.status, exc.code, exc.message)


def _scenario(key: str) -> Scenario:
    scenario = get(key)
    if scenario is None:
        raise _error(404, "not_found", "no such scenario")
    return scenario


# --- bars ------------------------------------------------------------------------------------


async def _bars(
    session: AsyncSession, symbol: str, start: datetime, end: datetime, limit: int = MAX_1M_ROWS
) -> list[Bar]:
    rows = await session.execute(
        select(
            SimCandle.ts,
            SimCandle.open,
            SimCandle.high,
            SimCandle.low,
            SimCandle.close,
            SimCandle.spread,
        )
        .where(SimCandle.symbol == symbol, SimCandle.ts >= start, SimCandle.ts < end)
        .order_by(SimCandle.ts)
        .limit(limit)
    )
    return [_bar(r) for r in rows]


def _bar(row) -> Bar:
    return Bar(
        ts=row.ts, open=row.open, high=row.high, low=row.low, close=row.close, spread=row.spread
    )


async def _last_bar_before(session: AsyncSession, symbol: str, at: datetime) -> Bar | None:
    row = (
        await session.execute(
            select(
                SimCandle.ts,
                SimCandle.open,
                SimCandle.high,
                SimCandle.low,
                SimCandle.close,
                SimCandle.spread,
            )
            .where(SimCandle.symbol == symbol, SimCandle.ts < at)
            .order_by(SimCandle.ts.desc())
            .limit(1)
        )
    ).first()
    return _bar(row) if row else None


async def coverage(session: AsyncSession) -> dict[str, dict[str, Any]]:
    """Per scenario: the 1m bars stored inside its window."""
    out: dict[str, dict[str, Any]] = {}
    for s in SCENARIOS:
        row = (
            await session.execute(
                select(func.count(), func.min(SimCandle.ts), func.max(SimCandle.ts)).where(
                    SimCandle.symbol == s.symbol,
                    SimCandle.ts >= s.history_start,
                    SimCandle.ts < s.end,
                )
            )
        ).one()
        # about 23 trading hours on 5 days of 7: the share of the expected bars that exist
        expected = (s.end - s.history_start).total_seconds() / 60 * (5 / 7) * (23 / 24)
        out[s.key] = {
            "bars": row[0],
            "first": row[1],
            "last": row[2],
            "coverage_pct": round(min(100.0, row[0] / max(expected, 1) * 100), 1),
        }
    return out


def scenario_view(s: Scenario, cov: dict[str, Any] | None = None) -> dict[str, Any]:
    bars = (cov or {}).get("bars", 0)
    return {
        "key": s.key,
        "symbol": s.symbol,
        "title_ar": s.title_ar,
        "title_en": s.title_en,
        "briefing_ar": s.briefing_ar,
        "briefing_en": s.briefing_en,
        "difficulty": s.difficulty,
        "skills_ar": list(s.skills_ar),
        "start": s.start,
        "end": s.end,
        "history_start": s.history_start,
        "days": round(s.days, 1),
        "initial_balance": s.initial_balance,
        "leverage": s.leverage,
        "contract_size": s.contract_size,
        "cost_per_lot": s.cost_per_lot,
        "min_lot": s.min_lot,
        "lot_step": s.lot_step,
        "max_lot": s.max_lot,
        "price_precision": s.price_precision,
        "available": bars > 0,
        "coverage_pct": (cov or {}).get("coverage_pct", 0.0),
    }


async def list_scenarios(session: AsyncSession) -> list[dict[str, Any]]:
    cov = await coverage(session)
    return [scenario_view(s, cov.get(s.key)) for s in SCENARIOS]


# --- calendar --------------------------------------------------------------------------------


async def _events(session: AsyncSession, start: datetime, end: datetime) -> list[EconomicEvent]:
    """High-impact USD events in [start, end): the newest stored version of each."""
    rows = (
        await session.execute(
            select(EconomicEvent)
            .where(
                EconomicEvent.currency == EVENT_CURRENCY,
                EconomicEvent.impact == "high",
                EconomicEvent.scheduled_at >= start,
                EconomicEvent.scheduled_at < end,
            )
            .order_by(EconomicEvent.event_key, EconomicEvent.fetched_at.desc())
        )
    ).scalars()
    newest: dict[str, EconomicEvent] = {}
    for e in rows:
        newest.setdefault(e.event_key, e)
    return sorted(newest.values(), key=lambda e: e.scheduled_at or start)


def _event_view(e: EconomicEvent, cursor: datetime) -> dict[str, Any]:
    released = e.scheduled_at is not None and e.scheduled_at < cursor
    return {
        "title": e.title,
        "currency": e.currency,
        "impact": e.impact,
        "scheduled_at": e.scheduled_at,
        "forecast": e.forecast,
        "previous": e.previous,
        "actual": e.actual if released else None,  # the future stays hidden
        "released": released,
    }


# --- sessions --------------------------------------------------------------------------------


async def _load(
    session: AsyncSession, user: User, session_id: uuid.UUID, lock: bool = False
) -> SimSession:
    query = select(SimSession).where(SimSession.id == session_id, SimSession.user_id == user.id)
    if lock:
        query = query.with_for_update()
    sim = (await session.execute(query)).scalar_one_or_none()
    if sim is None:
        raise _error(404, "not_found", "no such session")
    return sim


def _active(sim: SimSession) -> None:
    if sim.status != "active":
        raise _error(409, "finished", "the session is finished")


async def view(session: AsyncSession, sim: SimSession) -> dict[str, Any]:
    scenario = _scenario(sim.scenario_key)
    state = SimState.model_validate(sim.state)
    events = await _events(session, scenario.history_start, scenario.end)
    upcoming = [e for e in events if e.scheduled_at and e.scheduled_at >= sim.cursor]
    price = state.last_price
    positions = []
    for p in state.positions:
        open_pnl = state.gross(p.side, p.entry_price, price, p.lots) if price is not None else 0.0
        positions.append({**p.model_dump(mode="json"), "open_pnl": round(open_pnl, 2)})
    return {
        "id": sim.id,
        "scenario": scenario_view(scenario, {"bars": 1}),
        "step": sim.step,
        "status": sim.status,
        "cursor": sim.cursor,
        "progress_pct": round(
            max(0.0, min(1.0, (sim.cursor - scenario.start) / (scenario.end - scenario.start)))
            * 100,
            1,
        ),
        "account": state.summary(),
        "positions": positions,
        "orders": [o.model_dump(mode="json") for o in state.orders if o.status == "pending"],
        "trades": [t.model_dump(mode="json") for t in state.trades],
        "log": [e.model_dump(mode="json") for e in state.events[-50:]],
        "events": [_event_view(e, sim.cursor) for e in events if e.scheduled_at],
        "next_event": _event_view(upcoming[0], sim.cursor) if upcoming else None,
        "equity_curve": state.equity_curve,
        "score": sim.score,
        "report": sim.report,
        "created_at": sim.created_at,
        "finished_at": sim.finished_at,
    }


async def list_sessions(
    session: AsyncSession, user: User, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    base = select(SimSession).where(SimSession.user_id == user.id)
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await session.execute(
            base.order_by(SimSession.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars()
    items = []
    for sim in rows:
        scenario = get(sim.scenario_key)
        score = sim.score or {}
        items.append(
            {
                "id": sim.id,
                "scenario_key": sim.scenario_key,
                "title_ar": scenario.title_ar if scenario else sim.scenario_key,
                "status": sim.status,
                "step": sim.step,
                "total": score.get("total"),
                "grade": score.get("grade"),
                "return_pct": score.get("return_pct"),
                "created_at": sim.created_at,
                "finished_at": sim.finished_at,
            }
        )
    return items, total


async def start(session: AsyncSession, user: User, key: str, step: str) -> SimSession:
    require_enabled()
    scenario = _scenario(key)
    if step not in STEPS:
        raise _error(422, "invalid_step", f"step must be one of {', '.join(STEPS)}")
    active = (
        await session.execute(
            select(func.count()).where(SimSession.user_id == user.id, SimSession.status == "active")
        )
    ).scalar_one()
    if active >= get_settings().sim_max_active_sessions:
        raise _error(409, "too_many_sessions", "finish or abandon an active session first")
    warm = await _last_bar_before(session, scenario.symbol, scenario.start)
    if warm is None or warm.ts < scenario.history_start:
        raise _error(409, "not_available", "this scenario's bars are not imported yet")
    state = engine.new_state(scenario)
    engine.warm_up(state, warm)
    releases = await _events(session, scenario.start, scenario.end)
    state.news_times = [e.scheduled_at for e in releases if e.scheduled_at]
    now = datetime.now(UTC)
    sim = SimSession(
        user_id=user.id,
        scenario_key=key,
        step=step,
        status="active",
        cursor=scenario.start,
        state=state.model_dump(mode="json"),
        created_at=now,
        updated_at=now,
    )
    session.add(sim)
    await session.flush()
    return sim


async def chart(
    session: AsyncSession, user: User, session_id: uuid.UUID, timeframe: str
) -> list[dict[str, Any]]:
    """The bars from the history start up to the cursor (never after), in ``timeframe``."""
    if timeframe not in CHART_TIMEFRAMES:
        raise _error(
            422, "invalid_timeframe", f"timeframe must be one of {', '.join(CHART_TIMEFRAMES)}"
        )
    sim = await _load(session, user, session_id)
    scenario = _scenario(sim.scenario_key)
    bars = await _bars(session, scenario.symbol, scenario.history_start, sim.cursor, 200_000)
    return [b.model_dump() for b in engine.aggregate(bars, CHART_TIMEFRAMES[timeframe])]


def _save(sim: SimSession, state: SimState) -> None:
    sim.state = state.model_dump(mode="json")
    sim.updated_at = datetime.now(UTC)


async def advance(
    session: AsyncSession,
    user: User,
    session_id: uuid.UUID,
    *,
    steps: int = 1,
    to: str | None = None,
) -> tuple[SimSession, list[dict[str, Any]], list[dict[str, Any]]]:
    """Reveal ``steps`` bars of the session's step timeframe (weekends and gaps skipped), or
    up to 15 minutes before the next high-impact event (``to="next_event"``). Returns the row,
    the new bars (step timeframe) and the log entries this advance added."""
    require_enabled()
    sim = await _load(session, user, session_id, lock=True)
    _active(sim)
    scenario = _scenario(sim.scenario_key)
    state = SimState.model_validate(sim.state)
    interval = STEPS[sim.step]
    if to == "next_event":
        events = await _events(session, sim.cursor + interval, scenario.end)
        if events and events[0].scheduled_at:
            at = events[0].scheduled_at - NEWS_LEAD
            seconds = int(interval.total_seconds())
            target = datetime.fromtimestamp(int(at.timestamp()) // seconds * seconds, tz=UTC)
            target = max(target, sim.cursor + interval)
        else:
            target = scenario.end
        bars = await _bars(session, scenario.symbol, sim.cursor, min(target, scenario.end))
        if len(bars) >= MAX_1M_ROWS:  # a long jump: stop after the bars loaded
            target = bars[-1].ts + timedelta(minutes=1)
    else:
        steps = max(1, min(steps, MAX_STEPS))
        per = int(interval.total_seconds() // 60)
        limit = min(MAX_1M_ROWS, steps * per * 4)
        bars = await _bars(session, scenario.symbol, sim.cursor, scenario.end, limit)
        buckets = engine.aggregate(bars, interval)
        if len(bars) >= limit and len(buckets) > 1:
            buckets = buckets[:-1]  # the last bucket may be cut by the limit
            bars = [b for b in bars if b.ts < buckets[-1].ts + interval]
        if len(buckets) > steps:
            target = buckets[steps].ts
            bars = [b for b in bars if b.ts < target]
        elif buckets:
            target = min(buckets[-1].ts + interval, scenario.end)
        else:
            target = scenario.end
    target = min(target, scenario.end)
    seen = len(state.events)
    engine.run(state, bars)
    sim.cursor = max(sim.cursor, target)
    _save(sim, state)
    new_log = [e.model_dump(mode="json") for e in state.events[seen:]]
    if sim.cursor >= scenario.end:
        await _finish(session, sim, scenario, state)
    return sim, [b.model_dump() for b in engine.aggregate(bars, interval)], new_log


async def act(session: AsyncSession, user: User, session_id: uuid.UUID, action, **kwargs):
    """Apply an engine action (``engine.place_order`` ...) to a locked session."""
    require_enabled()
    sim = await _load(session, user, session_id, lock=True)
    _active(sim)
    state = SimState.model_validate(sim.state)
    try:
        result = action(state, **kwargs)
    except SimError as exc:
        if exc.code == "insufficient_margin":  # the rejection is logged in the state
            _save(sim, state)
            await session.commit()
        raise _sim_error(exc) from None
    _save(sim, state)
    return sim, result


async def finish(session: AsyncSession, user: User, session_id: uuid.UUID) -> SimSession:
    """End early: the account is closed at the last revealed price, then scored."""
    require_enabled()
    sim = await _load(session, user, session_id, lock=True)
    _active(sim)
    scenario = _scenario(sim.scenario_key)
    await _finish(session, sim, scenario, SimState.model_validate(sim.state))
    return sim


async def abandon(session: AsyncSession, user: User, session_id: uuid.UUID) -> SimSession:
    sim = await _load(session, user, session_id, lock=True)
    _active(sim)
    sim.status = "abandoned"
    sim.finished_at = datetime.now(UTC)
    sim.updated_at = sim.finished_at
    return sim


async def score_context(
    session: AsyncSession, scenario: Scenario, state: SimState, cursor: datetime
) -> scoring.Context:
    bars = await _bars(session, scenario.symbol, scenario.history_start, cursor, 200_000)
    m15 = engine.aggregate(bars, timedelta(minutes=15))
    atr_at: dict[int, float] = {}
    for t in state.trades:
        key = t.position_id or t.id  # a partial close is scored with its position
        if key in atr_at:
            continue
        closed = [b for b in m15 if b.ts + timedelta(minutes=15) <= t.entry_time]
        if value := engine.atr(closed[-15:]):
            atr_at[key] = value
    first = next((b for b in bars if b.ts >= scenario.start), None)
    warm = [b for b in bars if b.ts < scenario.start]
    ref = warm[-1].close if warm else (first.open if first else None)
    buy_hold = None
    if ref and state.last_price:
        buy_hold = (state.last_price / ref - 1) * 100
    days = {b.ts.date() for b in bars if b.ts >= scenario.start}
    events = await _events(session, scenario.start, cursor)
    return scoring.Context(
        atr_at_entry=atr_at,
        events=[(e.scheduled_at, e.title) for e in events if e.scheduled_at],
        buy_hold_pct=buy_hold,
        trading_days=float(max(len(days), 1)),
    )


async def _finish(
    session: AsyncSession, sim: SimSession, scenario: Scenario, state: SimState
) -> None:
    engine.finish(state)
    ctx = await score_context(session, scenario, state, sim.cursor)
    result = scoring.score(state, ctx)
    sim.score = result
    sim.status = "finished"
    sim.finished_at = datetime.now(UTC)
    _save(sim, state)
    sim.report = await report.build(scenario, state, result)


async def regenerate_report(session: AsyncSession, user: User, session_id: uuid.UUID) -> SimSession:
    """Ask the model again (e.g. the first report came from the template)."""
    require_enabled()
    sim = await _load(session, user, session_id, lock=True)
    if sim.status != "finished" or sim.score is None:
        raise _error(409, "not_finished", "the session is not finished")
    scenario = _scenario(sim.scenario_key)
    sim.report = await report.build(scenario, SimState.model_validate(sim.state), sim.score)
    sim.updated_at = datetime.now(UTC)
    return sim
