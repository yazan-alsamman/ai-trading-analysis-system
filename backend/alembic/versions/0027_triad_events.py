"""TRIAD engine events and the current state of each TRIAD setup

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-01

Additive and safe on existing data: a new table ``triad_events`` (what the TRIAD gold engine on
the VPS pushes, docs/triad.md) and a view ``triad_setups`` over it (the latest state of each
``setup_id``). No existing table is read or changed. Downgrade drops the view and the table.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

NOW = sa.text("clock_timestamp()")

TYPES = (
    "signal",
    "signal_skipped",
    "trade_opened",
    "trade_closed",
    "heartbeat",
    "model_retrained",
    "alert",
)
SETUP_TYPES = ("signal", "signal_skipped", "trade_opened", "trade_closed")
BRAINS = ("LEVELS", "TREND", "SWARM")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


# One row per setup_id: the latest event of each setup type (by ts, then by arrival), so events
# that arrive out of seq order still give the right state. state: closed > open > skipped >
# signalled.
SETUPS_VIEW = """
CREATE VIEW triad_setups AS
SELECT
    e.setup_id,
    (array_agg(e.brain ORDER BY e.ts, e.id))[1] AS brain,
    (array_agg(e.symbol ORDER BY e.ts, e.id))[1] AS symbol,
    (array_agg(e.magic ORDER BY e.ts, e.id))[1] AS magic,
    CASE
        WHEN bool_or(e.type = 'trade_closed') THEN 'closed'
        WHEN bool_or(e.type = 'trade_opened') THEN 'open'
        WHEN bool_or(e.type = 'signal_skipped') THEN 'skipped'
        ELSE 'signalled'
    END AS state,
    max(e.ts) FILTER (WHERE e.type = 'signal') AS signal_ts,
    (array_agg(e.data ORDER BY e.ts DESC, e.id DESC)
        FILTER (WHERE e.type = 'signal'))[1] AS signal,
    (array_agg(e.data ORDER BY e.ts DESC, e.id DESC)
        FILTER (WHERE e.type = 'signal_skipped'))[1] AS skipped,
    max(e.ts) FILTER (WHERE e.type = 'trade_opened') AS opened_ts,
    (array_agg(e.data ORDER BY e.ts DESC, e.id DESC)
        FILTER (WHERE e.type = 'trade_opened'))[1] AS opened,
    max(e.ts) FILTER (WHERE e.type = 'trade_closed') AS closed_ts,
    (array_agg(e.data ORDER BY e.ts DESC, e.id DESC)
        FILTER (WHERE e.type = 'trade_closed'))[1] AS closed,
    min(e.ts) AS first_ts,
    max(e.ts) AS last_ts,
    count(*) AS events
FROM triad_events e
WHERE e.setup_id IS NOT NULL
GROUP BY e.setup_id
"""


def upgrade() -> None:
    op.create_table(
        "triad_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("event_id", sa.String(200), nullable=False),
        sa.Column("schema", sa.String(32), nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("brain", sa.String(16), nullable=False),
        sa.Column("engine_version", sa.String(64), nullable=True),
        sa.Column("magic", sa.BigInteger(), nullable=True),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("setup_id", sa.String(200), nullable=True),
        sa.Column("seq", sa.Integer(), nullable=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data", JSONB(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.UniqueConstraint("event_id", name="uq_triad_events_event_id"),
        sa.CheckConstraint(_in("type", TYPES), name="ck_triad_events_type"),
        sa.CheckConstraint(_in("brain", BRAINS), name="ck_triad_events_brain"),
        sa.CheckConstraint(
            f"setup_id IS NOT NULL OR NOT ({_in('type', SETUP_TYPES)})",
            name="ck_triad_events_setup_id",
        ),
    )
    op.create_index("ix_triad_events_setup_id", "triad_events", ["setup_id"])
    op.create_index("ix_triad_events_brain_type_ts", "triad_events", ["brain", "type", "ts"])
    op.create_index("ix_triad_events_ts", "triad_events", ["ts"])
    op.execute(SETUPS_VIEW)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS triad_setups")
    op.drop_index("ix_triad_events_ts", table_name="triad_events")
    op.drop_index("ix_triad_events_brain_type_ts", table_name="triad_events")
    op.drop_index("ix_triad_events_setup_id", table_name="triad_events")
    op.drop_table("triad_events")
