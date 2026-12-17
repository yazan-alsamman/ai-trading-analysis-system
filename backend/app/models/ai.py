"""AI engine storage (B8, docs/ai-contract.md): setups decided by ai-service, their state
events, the model registry, per-user sizes and explanations. The backend never creates a
setup: rows come from ai-service responses (``app/ai/store.py``)."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

STATES = "'DEVELOPING', 'ARMED', 'ACTIVE', 'CLOSED', 'EXPIRED', 'INVALIDATED'"
EXIT_TYPES = "'target', 'trailing', 'time'"


class AISetup(Base):
    """A setup as ai-service last described it. ``last_payload`` is the setup exactly as last
    returned (with ``state`` kept in step with transitions): the next evaluate request echoes it
    in ``open_setups``."""

    __tablename__ = "ai_setups"
    __table_args__ = (
        CheckConstraint(f"state IN ({STATES})", name="ck_ai_setups_state"),
        CheckConstraint("direction IN ('buy', 'sell')", name="ck_ai_setups_direction"),
        CheckConstraint(
            "probability IS NULL OR probability BETWEEN 0 AND 1", name="ck_ai_setups_probability"
        ),
        CheckConstraint(
            f"exit_type IS NULL OR exit_type IN ({EXIT_TYPES})", name="ck_ai_setups_exit_type"
        ),
        Index("ix_ai_setups_open", "instrument_id", "profile", "state"),
        Index("ix_ai_setups_created", text("created_at DESC")),
    )

    setup_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instruments.id", ondelete="CASCADE")
    )
    profile: Mapped[str] = mapped_column(String(32))
    direction: Mapped[str] = mapped_column(String(4))
    state: Mapped[str] = mapped_column(String(16))
    entry: Mapped[float | None] = mapped_column(Double)
    sl: Mapped[float | None] = mapped_column(Double)
    tp: Mapped[float | None] = mapped_column(Double)
    r_multiple: Mapped[float | None] = mapped_column(Double)
    probability: Mapped[float | None] = mapped_column(Double)
    ev_r: Mapped[float | None] = mapped_column(Double)
    ev_r_lower: Mapped[float | None] = mapped_column(Double)
    grade: Mapped[str | None] = mapped_column(String(4))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    horizon_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    realized_r: Mapped[float | None] = mapped_column(Double)
    # 0024 (contract 0.3.0): null means target (a tp); trailing / time have no tp
    exit_type: Mapped[str | None] = mapped_column(String(16))
    exit_reason: Mapped[str | None] = mapped_column(String(64))  # e.g. trailing_stop, time
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    features: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    last_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    strategy_version: Mapped[str | None] = mapped_column(String(64))
    model_version: Mapped[str | None] = mapped_column(String(128))
    features_version: Mapped[str | None] = mapped_column(String(64))
    first_request_id: Mapped[str] = mapped_column(String(160))
    last_request_id: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class AISetupEvent(Base):
    """Append-only history of a setup's states. ``from_state`` is null for its first
    appearance. Unique ``(setup_id, to_state, at)``: re-applying a response adds nothing. A stop
    move (reason ``sl_moved``, contract 0.3.0) stays in the same state and has the new ``sl``;
    each move has its own ``at``."""

    __tablename__ = "ai_setup_events"
    __table_args__ = (
        UniqueConstraint("setup_id", "to_state", "at", name="uq_ai_setup_events_setup_state_at"),
        CheckConstraint(
            f"from_state IS NULL OR from_state IN ({STATES})", name="ck_ai_setup_events_from"
        ),
        CheckConstraint(f"to_state IN ({STATES})", name="ck_ai_setup_events_to"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    setup_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("ai_setups.setup_id", ondelete="CASCADE")
    )
    from_state: Mapped[str | None] = mapped_column(String(16))
    to_state: Mapped[str] = mapped_column(String(16))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(255))
    realized_r: Mapped[float | None] = mapped_column(Double)
    sl: Mapped[float | None] = mapped_column(Double)  # 0024: the new stop of an sl_moved
    request_id: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class AIModelVersion(Base):
    """The model registry. At most one row is active (partial unique index). Versions that
    ai-service reports and nobody registered are added inactive, with a note."""

    __tablename__ = "ai_model_versions"
    __table_args__ = (
        Index(
            "uq_ai_model_versions_one_active",
            "is_active",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    model_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    training_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    training_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    data_hash: Mapped[str | None] = mapped_column(String(128))
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    notes: Mapped[str | None] = mapped_column(Text)


class AISetupSize(Base):
    """A setup sized for one user (B10, ``app/ai/sizing.py``): by ai-service ``/v1/size`` or,
    when it is unavailable, by the backend's B4 lot sizing (``source``). ``inputs`` is what the
    size depends on (account, risk, spec and setup hashes, guard): the same inputs reuse it."""

    __tablename__ = "ai_setup_sizes"
    __table_args__ = (
        CheckConstraint("source IN ('remote', 'local')", name="ck_ai_setup_sizes_source"),
    )

    setup_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("ai_setups.setup_id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lots: Mapped[float] = mapped_column(Double)
    risk_usd: Mapped[float] = mapped_column(Double)  # in the account currency (contract name)
    margin_required: Mapped[float | None] = mapped_column(Double)
    feasible: Mapped[bool] = mapped_column(Boolean)
    warnings: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(String(16), server_default="local")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class AISetupTake(Base):
    """A user says they took a setup (B10). ``lots`` / ``risk_amount`` default to their stored
    size; when the setup ends, ``apply_evaluation`` fills ``closed_at``, ``realized_r``,
    ``pnl = realized_r * risk_amount`` and ``close_reason`` (EXPIRED / INVALIDATED: 0)."""

    __tablename__ = "ai_setup_takes"
    __table_args__ = (Index("ix_ai_setup_takes_user", "user_id", text("taken_at DESC")),)

    setup_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("ai_setups.setup_id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    taken_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    lots: Mapped[float | None] = mapped_column(Double)
    risk_amount: Mapped[float | None] = mapped_column(Double)
    entry_price: Mapped[float | None] = mapped_column(Double)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    realized_r: Mapped[float | None] = mapped_column(Double)
    pnl: Mapped[float | None] = mapped_column(Double)
    close_reason: Mapped[str | None] = mapped_column(String(64))


class AISetupOutbox(Base):
    """A setup state change to notify (B11): written by ``apply_evaluation`` in its own
    transaction, so no alert is lost on a crash; sent by the ``ai_alerts.dispatch`` task.
    Unique ``(setup_id, to_state)`` for state changes and ``(setup_id, at)`` for stop moves
    (``sl`` set, 0024): a replayed evaluation never enqueues twice. DEVELOPING is never
    written."""

    __tablename__ = "ai_setup_outbox"
    __table_args__ = (
        Index(
            "uq_ai_setup_outbox_setup_state",
            "setup_id",
            "to_state",
            unique=True,
            postgresql_where=text("sl IS NULL"),
        ),
        Index(
            "uq_ai_setup_outbox_sl_moved",
            "setup_id",
            "at",
            unique=True,
            postgresql_where=text("sl IS NOT NULL"),
        ),
        CheckConstraint(
            "status IN ('pending', 'done', 'skipped', 'failed')", name="ck_ai_setup_outbox_status"
        ),
        CheckConstraint(f"to_state IN ({STATES})", name="ck_ai_setup_outbox_to"),
        Index(
            "ix_ai_setup_outbox_due",
            "next_attempt_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    setup_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("ai_setups.setup_id", ondelete="CASCADE")
    )
    from_state: Mapped[str | None] = mapped_column(String(16))
    to_state: Mapped[str] = mapped_column(String(16))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(255))
    realized_r: Mapped[float | None] = mapped_column(Double)
    sl: Mapped[float | None] = mapped_column(Double)  # 0024: set for a stop move (sl_moved)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    last_error: Mapped[str | None] = mapped_column(String(500))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AIAlertFollow(Base):
    """A user wants ARMED alerts of an instrument and profile (B11), optionally only from a
    grade (``min_grade``: A best; null: any grade). No automatic follow."""

    __tablename__ = "ai_alert_follows"
    __table_args__ = (
        CheckConstraint(
            "min_grade IS NULL OR min_grade IN ('A', 'B', 'C', 'D')",
            name="ck_ai_alert_follows_grade",
        ),
        Index("ix_ai_alert_follows_market", "instrument_id", "profile"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True
    )
    profile: Mapped[str] = mapped_column(String(32), primary_key=True)
    min_grade: Mapped[str | None] = mapped_column(String(1))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class AISetupExplanation(Base):
    """A setup explained by ai-service ``/v1/explain`` in one language (filled by B9/B11)."""

    __tablename__ = "ai_setup_explanations"
    __table_args__ = (
        CheckConstraint("lang IN ('ar', 'en')", name="ck_ai_setup_explanations_lang"),
    )

    setup_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("ai_setups.setup_id", ondelete="CASCADE"), primary_key=True
    )
    lang: Mapped[str] = mapped_column(String(8), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean)
    template_used: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class AIEvaluationRun(Base):
    """One ``ai.evaluate`` run (B9, ``app/ai/evaluate.py``) of an instrument, profile and bar:
    what happened (``status``: ok, abstained, skipped, unavailable, contract_error, error), why
    (``reason``), the request size and bar coverage, and a summary of the answer (or of the
    local abstention when ai-service was not called). Read by ``/admin/system/status``."""

    __tablename__ = "ai_evaluation_runs"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id", "profile", "bar_close_ts", name="uq_ai_evaluation_runs_key"
        ),
        CheckConstraint(
            "status IN ('ok', 'abstained', 'skipped', 'unavailable', 'contract_error', 'error')",
            name="ck_ai_evaluation_runs_status",
        ),
        Index("ix_ai_evaluation_runs_finished", "finished_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instruments.id", ondelete="CASCADE")
    )
    profile: Mapped[str] = mapped_column(String(32))
    bar_close_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    request_id: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str | None] = mapped_column(String(64))
    request_bytes: Mapped[int | None] = mapped_column(Integer)
    coverage: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    finished_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class AIVolatilityDaily(Base):
    """The expected move of one New York trading day (contract 0.3.0 ``volatility``): the first
    ``ok`` answer of the day, never changed afterwards (insert, on conflict do nothing).
    ``level`` and ``status`` are stored as received (an unknown value too)."""

    __tablename__ = "ai_volatility_daily"

    instrument_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    status: Mapped[str] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(128))
    expected_move_pct: Mapped[float | None] = mapped_column(Double)
    range_pct: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    range_usd: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    level: Mapped[str | None] = mapped_column(String(32))
    cost_regime: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    news: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    request_id: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
