"""Add cost_regime JSONB column to ai_volatility_daily (Y41, PR #91)

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-15

Additive and safe on existing data (ai-service/docs/phase7/COST_REGIME_PROPOSAL.md):
adds nullable JSONB ``cost_regime`` to ``ai_volatility_daily`` to store the 20-day
trading cost / ATR(1h) regime alongside the daily expected move. Existing rows stay
valid with ``cost_regime IS NULL``.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_volatility_daily",
        sa.Column("cost_regime", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ai_volatility_daily", "cost_regime")
