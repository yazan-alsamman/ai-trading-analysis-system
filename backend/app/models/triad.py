"""TRIAD (docs/triad.md): what the MT5 gold engine on the VPS reports about itself, pushed with
``POST /triad/events`` (contract ``triad-push/0.1``). Advisory and demo only: the backend
stores and shows these events to admins and never sends anything back to the engine.

The current state of each setup is the view ``triad_setups`` (migration 0027), derived from
these rows; it is not a table of its own."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

TRIAD_EVENT_TYPES = (
    "signal",
    "signal_skipped",
    "trade_opened",
    "trade_closed",
    "paper_closed",
    "heartbeat",
    "model_retrained",
    "candidate_scored",
    "alert",
)
TRIAD_SETUP_EVENT_TYPES = (
    "signal",
    "signal_skipped",
    "trade_opened",
    "trade_closed",
    "paper_closed",
)
TRIAD_BRAINS = ("LEVELS", "TREND", "SWARM")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class TriadEvent(Base):
    """One event of the TRIAD engine, stored as sent. ``event_id`` is the engine's own
    deterministic id: a resend of the same event updates the row instead of adding one.
    ``data`` is the type-specific body (prices, R, lots; never account details)."""

    __tablename__ = "triad_events"
    __table_args__ = (
        CheckConstraint(_in("type", TRIAD_EVENT_TYPES), name="ck_triad_events_type"),
        CheckConstraint(_in("brain", TRIAD_BRAINS), name="ck_triad_events_brain"),
        CheckConstraint(
            f"setup_id IS NOT NULL OR NOT ({_in('type', TRIAD_SETUP_EVENT_TYPES)})",
            name="ck_triad_events_setup_id",
        ),
        UniqueConstraint("event_id", name="uq_triad_events_event_id"),
        Index("ix_triad_events_setup_id", "setup_id"),
        Index("ix_triad_events_type_ts", "type", "ts"),
        Index("ix_triad_events_brain_ts", "brain", "ts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(200))
    schema: Mapped[str] = mapped_column(String(32))
    type: Mapped[str] = mapped_column(String(32))
    brain: Mapped[str] = mapped_column(String(16))
    engine_version: Mapped[str | None] = mapped_column(String(64))
    magic: Mapped[int | None] = mapped_column(BigInteger)
    symbol: Mapped[str] = mapped_column(String(20))
    setup_id: Mapped[str | None] = mapped_column(String(200))
    seq: Mapped[int | None] = mapped_column(Integer)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class TriadExplain(Base):
    """One call of TRIAD's ``POST /explain`` (triad-explain/0.1, TRIAD_EXPLAIN.md §6) for a
    chart analysis: what was sent, what TRIAD answered or the error, and how long it took.
    Kept to review cases; deleted with the analysis (and so with the user)."""

    __tablename__ = "triad_explain"
    __table_args__ = (Index("ix_triad_explain_created", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    chart_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("chart_analyses.id", ondelete="CASCADE"), unique=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    extraction: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    request: Mapped[dict[str, Any]] = mapped_column(JSONB)
    response: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    http_status: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(64))
    verdict: Mapped[str | None] = mapped_column(String(16))
    candle_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    latency_ms: Mapped[int] = mapped_column(Integer)
