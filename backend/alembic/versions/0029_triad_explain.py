"""TRIAD explain calls per chart analysis

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-02

Additive: a new table ``triad_explain`` (ai-service/triad/docs/TRIAD_EXPLAIN.md §6), one row per
call of TRIAD's ``POST /explain`` for a chart analysis: the request sent, TRIAD's response or the
error, the candle time and the latency. Deleted with the analysis. No existing table changes.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "triad_explain",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "chart_analysis_id",
            sa.Uuid(),
            sa.ForeignKey("chart_analyses.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column("extraction", JSONB(), nullable=True),
        sa.Column("request", JSONB(), nullable=False),
        sa.Column("response", JSONB(), nullable=True),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error", sa.String(64), nullable=True),
        sa.Column("verdict", sa.String(16), nullable=True),
        sa.Column("candle_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
    )
    op.create_index("ix_triad_explain_created", "triad_explain", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_triad_explain_created", table_name="triad_explain")
    op.drop_table("triad_explain")
