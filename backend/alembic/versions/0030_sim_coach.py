"""Trading coach simulator

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-12

Additive: two new tables (docs/coach-simulator.md). ``sim_candles`` holds the 1m bars of the
historical scenarios (imported on the server, never in the repository); ``sim_sessions`` holds
one replay of a scenario per row (account and decisions in ``state``, the rule score and the
AI report). No existing table changes.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sim_candles",
        sa.Column("symbol", sa.String(16), primary_key=True),
        sa.Column("ts", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("open", sa.Double(), nullable=False),
        sa.Column("high", sa.Double(), nullable=False),
        sa.Column("low", sa.Double(), nullable=False),
        sa.Column("close", sa.Double(), nullable=False),
        sa.Column("volume", sa.Double(), nullable=False, server_default=sa.text("0")),
        sa.Column("spread", sa.Double(), nullable=True),
    )
    op.create_table(
        "sim_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scenario_key", sa.String(48), nullable=False),
        sa.Column("step", sa.String(4), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="active"),
        sa.Column("cursor", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", JSONB(), nullable=False),
        sa.Column("score", JSONB(), nullable=True),
        sa.Column("report", JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'finished', 'abandoned')", name="ck_sim_sessions_status"
        ),
    )
    op.create_index(
        "ix_sim_sessions_user_created",
        "sim_sessions",
        ["user_id", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_sim_sessions_user_created", table_name="sim_sessions")
    op.drop_table("sim_sessions")
    op.drop_table("sim_candles")
