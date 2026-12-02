"""TRIAD events (docs/triad.md): store what the engine pushes, read it back for admins.

Advisory only: nothing here sends anything to the engine or places an order."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    MetaData,
    String,
    Table,
    and_,
    func,
    literal_column,
    or_,
    select,
    true,
    tuple_,
)
from sqlalchemy.dialects.postgresql import JSONB, distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.triad import TriadEvent
from app.schemas.triad import TriadEventIn

# the view of migration 0027 (not in the app metadata: Alembic and the ERD only see tables)
setups = Table(
    "triad_setups",
    MetaData(),
    Column("setup_id", String, primary_key=True),
    Column("brain", String),
    Column("symbol", String),
    Column("magic", BigInteger),
    Column("state", String),
    Column("signal_ts", DateTime(timezone=True)),
    Column("signal", JSONB),
    Column("skipped", JSONB),
    Column("opened_ts", DateTime(timezone=True)),
    Column("opened", JSONB),
    Column("closed_ts", DateTime(timezone=True)),
    Column("closed", JSONB),
    Column("first_ts", DateTime(timezone=True)),
    Column("last_ts", DateTime(timezone=True)),
    Column("events", BigInteger),
    Column("result_source", String),
    Column("paper", JSONB),
)


_STORED = (
    "schema",
    "type",
    "brain",
    "engine_version",
    "magic",
    "symbol",
    "setup_id",
    "seq",
    "ts",
    "data",
)


@dataclass(frozen=True)
class PushOutcome:
    inserted: int
    updated: int
    duplicates: int


def _row(event: TriadEventIn) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "schema": event.schema_,
        "type": event.type,
        "brain": event.brain,
        "engine_version": event.engine_version,
        "magic": event.magic,
        "symbol": event.symbol,
        "setup_id": event.setup_id,
        "seq": event.seq,
        "ts": event.ts,
        "data": event.data,
    }


async def push(session: AsyncSession, events: list[TriadEventIn]) -> PushOutcome:
    """Upsert on ``event_id``. An event stored exactly as sent is left alone (a duplicate); a
    changed one replaces the stored version. Within one batch the last copy of an id wins."""
    rows = {e.event_id: _row(e) for e in events}
    table = TriadEvent.__table__
    stmt = insert(table).values(list(rows.values()))
    current = tuple_(*(table.c[name] for name in _STORED))
    sent = tuple_(*(stmt.excluded[name] for name in _STORED))
    stmt = stmt.on_conflict_do_update(
        index_elements=[table.c.event_id],
        set_={**{name: stmt.excluded[name] for name in _STORED}, "updated_at": func.now()},
        where=current.is_distinct_from(sent),
    ).returning(table.c.event_id, (literal_column("xmax") == literal_column("0")).label("new"))
    written = (await session.execute(stmt)).all()
    await session.commit()
    inserted = sum(1 for row in written if row.new)
    updated = len(written) - inserted
    return PushOutcome(inserted, updated, len(events) - len(written))


# --- reads (admins) -------------------------------------------------------------------------------


def _expired(row: Any, now: datetime) -> bool:
    if row.state != "signalled" or not row.signal:
        return False
    exit_utc = row.signal.get("exit_utc")
    if not isinstance(exit_utc, str):
        return False
    try:
        moment = datetime.fromisoformat(exit_utc.replace("Z", "+00:00"))
    except ValueError:
        return False
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment < now


def _setup_view(row: Any, now: datetime) -> dict[str, Any]:
    return {**row._mapping, "expired": _expired(row, now)}


def _setup_filters(brain: str | None, symbol: str | None) -> list:
    filters = []
    if brain is not None:
        filters.append(setups.c.brain == brain)
    if symbol is not None:
        filters.append(setups.c.symbol == symbol)
    return filters


async def open_setups(
    session: AsyncSession,
    *,
    brain: str | None,
    symbol: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    """Setups not closed and not skipped: signalled (no trade yet) or with an open trade."""
    where = and_(setups.c.state.in_(("signalled", "open")), *_setup_filters(brain, symbol))
    total = await session.scalar(select(func.count()).select_from(setups).where(where))
    rows = await session.execute(
        select(setups).where(where).order_by(setups.c.last_ts.desc()).limit(limit).offset(offset)
    )
    now = datetime.now(UTC)
    return [_setup_view(r, now) for r in rows], total or 0


async def closed_setups(
    session: AsyncSession,
    *,
    brain: str | None,
    symbol: str | None,
    since: datetime | None,
    limit: int,
    offset: int,
    source: str = "demo_account",
) -> tuple[list[dict[str, Any]], int, dict[str, Any]]:
    """Closed trades, newest first, with a summary in R over every match. ``source``:
    ``demo_account`` (MT5 fills, the default), ``paper`` (LEVELS' virtual tracker) or ``all``."""
    filters = [setups.c.state == "closed", *_setup_filters(brain, symbol)]
    if source != "all":
        filters.append(setups.c.result_source == source)
    if since is not None:
        filters.append(setups.c.closed_ts >= since)
    where = and_(*filters)
    r = setups.c.closed["r"].as_float()
    profit = setups.c.closed["profit_usd"].as_float()
    summary = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(r > 0),
                func.count().filter(r <= 0),
                func.coalesce(func.sum(r), 0.0),
                func.avg(r),
                func.coalesce(func.sum(profit), 0.0),
            ).where(where)
        )
    ).one()
    rows = await session.execute(
        select(setups)
        .where(where)
        .order_by(setups.c.closed_ts.desc(), setups.c.setup_id)
        .limit(limit)
        .offset(offset)
    )
    now = datetime.now(UTC)
    trades, wins, losses, total_r, mean_r, profit_usd = summary
    return (
        [_setup_view(row, now) for row in rows],
        trades,
        {
            "trades": trades,
            "wins": wins,
            "losses": losses,
            "total_r": round(float(total_r), 4),
            "mean_r": None if mean_r is None else round(float(mean_r), 4),
            "profit_usd": round(float(profit_usd), 2),
        },
    )


async def get_setup(session: AsyncSession, setup_id: str) -> dict[str, Any] | None:
    row = (await session.execute(select(setups).where(setups.c.setup_id == setup_id))).first()
    return None if row is None else _setup_view(row, datetime.now(UTC))


async def list_events(
    session: AsyncSession,
    *,
    type_: str | None,
    brain: str | None,
    setup_id: str | None,
    since: datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[TriadEvent], int]:
    filters = []
    if type_ is not None:
        filters.append(TriadEvent.type == type_)
    if brain is not None:
        filters.append(TriadEvent.brain == brain)
    if setup_id is not None:
        filters.append(TriadEvent.setup_id == setup_id)
    if since is not None:
        filters.append(TriadEvent.ts >= since)
    where = and_(true(), *filters)
    total = await session.scalar(select(func.count()).select_from(TriadEvent).where(where))
    items = await session.scalars(
        select(TriadEvent)
        .where(where)
        .order_by(TriadEvent.ts.desc(), TriadEvent.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(items), total or 0


async def status(
    session: AsyncSession, *, enabled: bool, stale_after: int, with_alerts: bool
) -> dict[str, Any]:
    """Last heartbeat per (brain, service), latest model per brain, latest alerts."""
    now = datetime.now(UTC)
    service = TriadEvent.data["service"].as_string()
    beats = await session.scalars(
        select(TriadEvent)
        .where(TriadEvent.type == "heartbeat")
        .ext(distinct_on(TriadEvent.brain, service))
        .order_by(TriadEvent.brain, service, TriadEvent.ts.desc(), TriadEvent.id.desc())
    )
    services = []
    for beat in beats:
        age = max(0, int((now - beat.ts).total_seconds()))
        services.append(
            {
                "brain": beat.brain,
                "service": str(beat.data.get("service", "")),
                "last_heartbeat": beat.ts,
                "age_seconds": age,
                "stale": age > stale_after,
                "data": beat.data,
            }
        )
    models = await session.scalars(
        select(TriadEvent)
        .where(TriadEvent.type == "model_retrained")
        .ext(distinct_on(TriadEvent.brain))
        .order_by(TriadEvent.brain, TriadEvent.ts.desc(), TriadEvent.id.desc())
    )
    alerts = []
    if with_alerts:
        alerts = await session.scalars(
            select(TriadEvent)
            .where(TriadEvent.type == "alert")
            .order_by(TriadEvent.ts.desc(), TriadEvent.id.desc())
            .limit(20)
        )
    open_count = await session.scalar(
        select(func.count())
        .select_from(setups)
        .where(or_(setups.c.state == "signalled", setups.c.state == "open"))
    )
    return {
        "enabled": enabled,
        "stale_after_seconds": stale_after,
        "services": services,
        "models": list(models),
        "alerts": list(alerts),
        "last_event_at": await session.scalar(select(func.max(TriadEvent.received_at))),
        "open_setups": open_count or 0,
    }
