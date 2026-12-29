"""GOLD APEX v5.06+ platform tables (migration 0032).

Isolated from legacy ``ai_*`` and ``triad_*`` tables so both verticals can coexist safely:
- ``apex_events``: immutable idempotent ingestion log pushed from Windows VPS sidecar
- ``apex_setups``: materialized lifecycle state per signal/trade (signalled -> open -> partial_be
  -> trailing -> closed) with TreeSHAP, Multi-TP options, AR/EN explanations, and update timeline
- ``apex_radar_snapshots``: periodic market context + Near-Misses + What-If grid for Chat & UI
- ``apex_trader_profiles``: Trader DNA preferences (style, TP preference, risk tolerance,
  Telegram notification mode, min Fit Score) layered on top of ``risk_profiles``
- ``apex_pillar_health``: Self-Learning daily monitor state (CUSUM, Bayesian Edge, Slippage Drift,
  safe dampening / admin override)
- ``apex_model_challengers``: Champion vs Challenger retraining artifacts & approval audit trail
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class ApexEvent(Base):
    """Idempotent raw event pushed by ``apex-live-service`` (``apex-push/1.0``)."""

    __tablename__ = "apex_events"
    __table_args__ = (
        Index("ix_apex_events_type_ts", "type", text("ts DESC")),
        Index("ix_apex_events_symbol_ts", "symbol", text("ts DESC")),
        Index(
            "ix_apex_events_setup_ts",
            "setup_id",
            "ts",
            postgresql_where=text("setup_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    schema: Mapped[str] = mapped_column(String(32))
    engine_version: Mapped[str] = mapped_column(String(32))
    type: Mapped[str] = mapped_column(String(32))
    symbol: Mapped[str] = mapped_column(String(24))
    pillar: Mapped[str | None] = mapped_column(String(64))
    setup_id: Mapped[str | None] = mapped_column(String(200))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )


class ApexSetup(Base):
    """Materialized live & historical GOLD APEX setup / trade lifecycle."""

    __tablename__ = "apex_setups"
    __table_args__ = (
        Index("ix_apex_setups_state_updated", "state", text("updated_at DESC")),
        Index("ix_apex_setups_symbol_pillar_state", "symbol", "pillar", "state"),
        Index("ix_apex_setups_closed_at", text("closed_at DESC")),
    )

    setup_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(24))
    pillar: Mapped[str] = mapped_column(String(64))
    magic: Mapped[int | None] = mapped_column(Integer)
    direction: Mapped[str] = mapped_column(String(8))  # "buy" | "sell"
    # signalled | open | partial_be | trailing | closed
    state: Mapped[str] = mapped_column(String(24), default="signalled")
    entry_price: Mapped[float] = mapped_column(Double)
    initial_sl: Mapped[float] = mapped_column(Double)
    current_sl: Mapped[float] = mapped_column(Double)
    sl_dist: Mapped[float] = mapped_column(Double)
    tp_price: Mapped[float | None] = mapped_column(Double)
    partial_tp1_price: Mapped[float | None] = mapped_column(Double)
    multi_tp: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    percentile_score: Mapped[float | None] = mapped_column(Double)
    threshold: Mapped[float | None] = mapped_column(Double)
    conviction_mult: Mapped[float] = mapped_column(Double, default=1.0, server_default=text("1.0"))
    sl_taper_applied: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    shap_why: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    explanation_ar: Mapped[str | None] = mapped_column(Text)
    explanation_en: Mapped[str | None] = mapped_column(Text)
    context: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    updates: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    realized_r: Mapped[float | None] = mapped_column(Double)
    net_pnl_usd: Mapped[float | None] = mapped_column(Double)
    slippage_pts: Mapped[float | None] = mapped_column(Double)
    exit_price: Mapped[float | None] = mapped_column(Double)
    exit_reason: Mapped[str | None] = mapped_column(String(32))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class ApexRadarSnapshot(Base):
    """Latest Near-Miss Radar & What-If grid pushed periodically per active symbol."""

    __tablename__ = "apex_radar_snapshots"
    __table_args__ = (Index("ix_apex_radar_symbol_ts", "symbol", text("ts DESC")),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(24))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    close_price: Mapped[float] = mapped_column(Double)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )


class ApexTraderProfile(Base):
    """Trader DNA preferences used for Fit Score (0-100), optimal lot sizing, Multi-TP & alerts."""

    __tablename__ = "apex_trader_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # scalp | intraday_balanced | selective_trend
    style: Mapped[str] = mapped_column(
        String(32), default="intraday_balanced", server_default="intraday_balanced"
    )
    # conservative | balanced | runner
    tp_preference: Mapped[str] = mapped_column(
        String(24), default="balanced", server_default="balanced"
    )
    # low | medium | high
    risk_tolerance: Mapped[str] = mapped_column(
        String(16), default="medium", server_default="medium"
    )
    risk_pct: Mapped[float] = mapped_column(Double, default=0.50, server_default=text("0.5"))
    daily_loss_limit_pct: Mapped[float] = mapped_column(
        Double, default=3.0, server_default=text("3.0")
    )
    max_net_dir_risk_pct: Mapped[float] = mapped_column(
        Double, default=4.5, server_default=text("4.5")
    )
    max_sl_pct_accept: Mapped[float] = mapped_column(
        Double, default=1.60, server_default=text("1.6")
    )
    # all | matched_only
    notify_mode: Mapped[str] = mapped_column(String(24), default="all", server_default="all")
    notify_open_updates: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true")
    )
    min_fit_score: Mapped[int] = mapped_column(Integer, default=65, server_default=text("65"))
    preferred_pillars: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    onboarding_completed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class ApexPillarHealth(Base):
    """Self-Learning Pillar Health Monitor state (CUSUM + Bayesian Edge + Slippage Drift)."""

    __tablename__ = "apex_pillar_health"

    pillar: Mapped[str] = mapped_column(String(64), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(24), default="XAUUSD", server_default="XAUUSD")
    window_trades: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    live_pf: Mapped[float | None] = mapped_column(Double)
    live_avg_r: Mapped[float | None] = mapped_column(Double)
    cusum_score: Mapped[float] = mapped_column(Double, default=0.0, server_default=text("0.0"))
    bayesian_edge_prob: Mapped[float] = mapped_column(
        Double, default=0.5, server_default=text("0.5")
    )
    avg_slippage_pts: Mapped[float] = mapped_column(Double, default=0.0, server_default=text("0.0"))
    # healthy | watch | dampened | shadow
    status: Mapped[str] = mapped_column(String(24), default="healthy", server_default="healthy")
    suggested_weight: Mapped[float] = mapped_column(Double, default=1.0, server_default=text("1.0"))
    override_weight: Mapped[float | None] = mapped_column(Double)
    override_status: Mapped[str | None] = mapped_column(String(24))
    notes: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class ApexModelChallenger(Base):
    """Human-in-the-Loop Champion vs Challenger retraining run & promotion audit trail."""

    __tablename__ = "apex_model_challengers"
    __table_args__ = (Index("ix_apex_challengers_created", text("created_at DESC")),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    version_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # training | passed_gates | failed_gates | promoted | rolled_back
    status: Mapped[str] = mapped_column(String(24), default="training", server_default="training")
    train_cutoff_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    wf_metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    stress_metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    placebo_p: Mapped[float | None] = mapped_column(Double)
    mqh_artifact_path: Mapped[str | None] = mapped_column(String(500))
    models_dir_path: Mapped[str | None] = mapped_column(String(500))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    promoted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
