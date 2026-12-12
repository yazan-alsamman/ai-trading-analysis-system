"""Trading coach simulator (migration 0030, docs/coach-simulator.md).

- ``sim_candles``: the 1m bars of the historical scenarios, per symbol. Kept apart from
  ``candles_1m`` so years-old bars never reach the live features (signals, stats, backtests).
  Imported on the server only (``python -m app.cli sim-import``): broker data never enters the
  public repository.
- ``sim_sessions``: one replay of a scenario by a user. The account, orders, positions, closed
  trades and the decision log live in ``state`` (JSONB, ``app/sim/engine.py``); ``cursor`` is
  the end of what the user has seen: bars starting at or after it are never sent.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SimCandle(Base):
    __tablename__ = "sim_candles"

    symbol: Mapped[str] = mapped_column(String(16), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    open: Mapped[float] = mapped_column(Double)
    high: Mapped[float] = mapped_column(Double)
    low: Mapped[float] = mapped_column(Double)
    close: Mapped[float] = mapped_column(Double)
    volume: Mapped[float] = mapped_column(Double, default=0.0, server_default=text("0"))
    spread: Mapped[float | None] = mapped_column(Double, nullable=True)  # USD, MT5 minimum


class SimSession(Base):
    __tablename__ = "sim_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'finished', 'abandoned')", name="ck_sim_sessions_status"
        ),
        Index("ix_sim_sessions_user_created", "user_id", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    scenario_key: Mapped[str] = mapped_column(String(48))
    step: Mapped[str] = mapped_column(String(4))  # the replay step: 1m, 5m, 15m or 1h
    status: Mapped[str] = mapped_column(String(10), default="active", server_default="active")
    cursor: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[dict] = mapped_column(JSONB)
    score: Mapped[dict | None] = mapped_column(JSONB)
    report: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
