"""GOLD APEX v5.06+ live platform tables & apex_signal notification type

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-29

Additive and fully isolated from legacy ``ai_*`` and ``triad_*`` tables:
- Adds ``apex_signal`` to the PostgreSQL ``notification_type`` enum
- Creates ``apex_events``, ``apex_setups``, ``apex_radar_snapshots``,
  ``apex_trader_profiles``, ``apex_pillar_health``, and ``apex_model_challengers``
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ALTER TYPE ... ADD VALUE cannot run inside a transaction block on PostgreSQL
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'apex_signal'")

    op.create_table(
        "apex_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=200), nullable=False),
        sa.Column("schema", sa.String(length=32), nullable=False),
        sa.Column("engine_version", sa.String(length=32), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("symbol", sa.String(length=24), nullable=False),
        sa.Column("pillar", sa.String(length=64), nullable=True),
        sa.Column("setup_id", sa.String(length=200), nullable=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index("ix_apex_events_event_id", "apex_events", ["event_id"], unique=True)
    op.create_index(
        "ix_apex_events_type_ts", "apex_events", ["type", sa.text("ts DESC")], unique=False
    )
    op.create_index(
        "ix_apex_events_symbol_ts", "apex_events", ["symbol", sa.text("ts DESC")], unique=False
    )
    op.create_index(
        "ix_apex_events_setup_ts",
        "apex_events",
        ["setup_id", "ts"],
        unique=False,
        postgresql_where=sa.text("setup_id IS NOT NULL"),
    )

    op.create_table(
        "apex_setups",
        sa.Column("setup_id", sa.String(length=200), nullable=False),
        sa.Column("symbol", sa.String(length=24), nullable=False),
        sa.Column("pillar", sa.String(length=64), nullable=False),
        sa.Column("magic", sa.Integer(), nullable=True),
        sa.Column("direction", sa.String(length=8), nullable=False),
        sa.Column("state", sa.String(length=24), nullable=False),
        sa.Column("entry_price", sa.Double(), nullable=False),
        sa.Column("initial_sl", sa.Double(), nullable=False),
        sa.Column("current_sl", sa.Double(), nullable=False),
        sa.Column("sl_dist", sa.Double(), nullable=False),
        sa.Column("tp_price", sa.Double(), nullable=True),
        sa.Column("partial_tp1_price", sa.Double(), nullable=True),
        sa.Column("multi_tp", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("percentile_score", sa.Double(), nullable=True),
        sa.Column("threshold", sa.Double(), nullable=True),
        sa.Column("conviction_mult", sa.Double(), server_default=sa.text("1.0"), nullable=False),
        sa.Column(
            "sl_taper_applied", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("shap_why", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("explanation_ar", sa.Text(), nullable=True),
        sa.Column("explanation_en", sa.Text(), nullable=True),
        sa.Column(
            "context",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "updates",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("realized_r", sa.Double(), nullable=True),
        sa.Column("net_pnl_usd", sa.Double(), nullable=True),
        sa.Column("slippage_pts", sa.Double(), nullable=True),
        sa.Column("exit_price", sa.Double(), nullable=True),
        sa.Column("exit_reason", sa.String(length=32), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("setup_id"),
    )
    op.create_index(
        "ix_apex_setups_state_updated",
        "apex_setups",
        ["state", sa.text("updated_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_apex_setups_symbol_pillar_state",
        "apex_setups",
        ["symbol", "pillar", "state"],
        unique=False,
    )
    op.create_index(
        "ix_apex_setups_closed_at", "apex_setups", [sa.text("closed_at DESC")], unique=False
    )

    op.create_table(
        "apex_radar_snapshots",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("symbol", sa.String(length=24), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("close_price", sa.Double(), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_apex_radar_symbol_ts",
        "apex_radar_snapshots",
        ["symbol", sa.text("ts DESC")],
        unique=False,
    )

    op.create_table(
        "apex_trader_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "style",
            sa.String(length=32),
            server_default="intraday_balanced",
            nullable=False,
        ),
        sa.Column(
            "tp_preference", sa.String(length=24), server_default="balanced", nullable=False
        ),
        sa.Column("risk_tolerance", sa.String(length=16), server_default="medium", nullable=False),
        sa.Column("risk_pct", sa.Double(), server_default=sa.text("0.5"), nullable=False),
        sa.Column(
            "daily_loss_limit_pct", sa.Double(), server_default=sa.text("3.0"), nullable=False
        ),
        sa.Column(
            "max_net_dir_risk_pct", sa.Double(), server_default=sa.text("4.5"), nullable=False
        ),
        sa.Column("max_sl_pct_accept", sa.Double(), server_default=sa.text("1.6"), nullable=False),
        sa.Column("notify_mode", sa.String(length=24), server_default="all", nullable=False),
        sa.Column(
            "notify_open_updates", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("min_fit_score", sa.Integer(), server_default=sa.text("65"), nullable=False),
        sa.Column(
            "preferred_pillars",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "onboarding_completed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "apex_pillar_health",
        sa.Column("pillar", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=24), server_default="XAUUSD", nullable=False),
        sa.Column("window_trades", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("live_pf", sa.Double(), nullable=True),
        sa.Column("live_avg_r", sa.Double(), nullable=True),
        sa.Column("cusum_score", sa.Double(), server_default=sa.text("0.0"), nullable=False),
        sa.Column(
            "bayesian_edge_prob", sa.Double(), server_default=sa.text("0.5"), nullable=False
        ),
        sa.Column("avg_slippage_pts", sa.Double(), server_default=sa.text("0.0"), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="healthy", nullable=False),
        sa.Column("suggested_weight", sa.Double(), server_default=sa.text("1.0"), nullable=False),
        sa.Column("override_weight", sa.Double(), nullable=True),
        sa.Column("override_status", sa.String(length=24), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("pillar"),
    )

    op.create_table(
        "apex_model_challengers",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("version_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="training", nullable=False),
        sa.Column("train_cutoff_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "wf_metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "stress_metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("placebo_p", sa.Double(), nullable=True),
        sa.Column("mqh_artifact_path", sa.String(length=500), nullable=True),
        sa.Column("models_dir_path", sa.String(length=500), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id"),
    )
    op.create_index(
        "ix_apex_challengers_version_id", "apex_model_challengers", ["version_id"], unique=True
    )
    op.create_index(
        "ix_apex_challengers_created",
        "apex_model_challengers",
        [sa.text("created_at DESC")],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_apex_challengers_created", table_name="apex_model_challengers")
    op.drop_index("ix_apex_challengers_version_id", table_name="apex_model_challengers")
    op.drop_table("apex_model_challengers")
    op.drop_table("apex_pillar_health")
    op.drop_table("apex_trader_profiles")
    op.drop_index("ix_apex_radar_symbol_ts", table_name="apex_radar_snapshots")
    op.drop_table("apex_radar_snapshots")
    op.drop_index("ix_apex_setups_closed_at", table_name="apex_setups")
    op.drop_index("ix_apex_setups_symbol_pillar_state", table_name="apex_setups")
    op.drop_index("ix_apex_setups_state_updated", table_name="apex_setups")
    op.drop_table("apex_setups")
    op.drop_index("ix_apex_events_setup_ts", table_name="apex_events")
    op.drop_index("ix_apex_events_symbol_ts", table_name="apex_events")
    op.drop_index("ix_apex_events_type_ts", table_name="apex_events")
    op.drop_index("ix_apex_events_event_id", table_name="apex_events")
    op.drop_table("apex_events")
