"""TRIAD: paper results and near misses (triad-push/0.1 as agreed on 2026-12-02)

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-02

Additive: ``triad_events`` also accepts ``paper_closed`` (LEVELS' virtual tracker result) and
``candidate_scored`` (a brain's best rejected candidate of a minute, with its SHAP ``why``).
The type check is widened, never narrowed, and no row is changed. The view ``triad_setups``
counts a setup as closed on either result and says which one it shows (``result_source``:
``demo_account`` from MT5, else ``paper``). Downgrade removes the rows of the two new types,
then restores the 0027 check and view.
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

OLD_TYPES = (
    "signal",
    "signal_skipped",
    "trade_opened",
    "trade_closed",
    "heartbeat",
    "model_retrained",
    "alert",
)
NEW_TYPES = (*OLD_TYPES, "paper_closed", "candidate_scored")
OLD_SETUP_TYPES = ("signal", "signal_skipped", "trade_opened", "trade_closed")
NEW_SETUP_TYPES = (*OLD_SETUP_TYPES, "paper_closed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _latest(type_: str) -> str:
    return f"(array_agg(e.data ORDER BY e.ts DESC, e.id DESC) FILTER (WHERE e.type = '{type_}'))[1]"


def _ts(type_: str) -> str:
    return f"max(e.ts) FILTER (WHERE e.type = '{type_}')"


# 0027's view, plus: a paper result closes a setup too (LEVELS' observation books never reach
# MT5); the MT5 result wins when both exist (V12 has both). New columns go last.
SETUPS_VIEW = f"""
CREATE VIEW triad_setups AS
SELECT
    e.setup_id,
    (array_agg(e.brain ORDER BY e.ts, e.id))[1] AS brain,
    (array_agg(e.symbol ORDER BY e.ts, e.id))[1] AS symbol,
    (array_agg(e.magic ORDER BY e.ts, e.id))[1] AS magic,
    CASE
        WHEN bool_or(e.type IN ('trade_closed', 'paper_closed')) THEN 'closed'
        WHEN bool_or(e.type = 'trade_opened') THEN 'open'
        WHEN bool_or(e.type = 'signal_skipped') THEN 'skipped'
        ELSE 'signalled'
    END AS state,
    {_ts("signal")} AS signal_ts,
    {_latest("signal")} AS signal,
    {_latest("signal_skipped")} AS skipped,
    {_ts("trade_opened")} AS opened_ts,
    {_latest("trade_opened")} AS opened,
    COALESCE({_ts("trade_closed")}, {_ts("paper_closed")}) AS closed_ts,
    COALESCE({_latest("trade_closed")}, {_latest("paper_closed")}) AS closed,
    min(e.ts) AS first_ts,
    max(e.ts) AS last_ts,
    count(*) AS events,
    CASE
        WHEN bool_or(e.type = 'trade_closed') THEN 'demo_account'
        WHEN bool_or(e.type = 'paper_closed') THEN 'paper'
    END AS result_source,
    {_latest("paper_closed")} AS paper
FROM triad_events e
WHERE e.setup_id IS NOT NULL
GROUP BY e.setup_id
"""

OLD_SETUPS_VIEW = f"""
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
    {_ts("signal")} AS signal_ts,
    {_latest("signal")} AS signal,
    {_latest("signal_skipped")} AS skipped,
    {_ts("trade_opened")} AS opened_ts,
    {_latest("trade_opened")} AS opened,
    {_ts("trade_closed")} AS closed_ts,
    {_latest("trade_closed")} AS closed,
    min(e.ts) AS first_ts,
    max(e.ts) AS last_ts,
    count(*) AS events
FROM triad_events e
WHERE e.setup_id IS NOT NULL
GROUP BY e.setup_id
"""


def _checks(types: tuple[str, ...], setup_types: tuple[str, ...]) -> None:
    op.drop_constraint("ck_triad_events_type", "triad_events", type_="check")
    op.drop_constraint("ck_triad_events_setup_id", "triad_events", type_="check")
    op.create_check_constraint("ck_triad_events_type", "triad_events", _in("type", types))
    op.create_check_constraint(
        "ck_triad_events_setup_id",
        "triad_events",
        f"setup_id IS NOT NULL OR NOT ({_in('type', setup_types)})",
    )


def upgrade() -> None:
    _checks(NEW_TYPES, NEW_SETUP_TYPES)
    op.execute("DROP VIEW IF EXISTS triad_setups")
    op.execute(SETUPS_VIEW)
    # near misses are looked up by brain and minute (WHY_SHAP.md §6)
    op.create_index("ix_triad_events_brain_ts", "triad_events", ["brain", "ts"])


def downgrade() -> None:
    op.drop_index("ix_triad_events_brain_ts", table_name="triad_events")
    op.execute("DROP VIEW IF EXISTS triad_setups")
    op.execute("DELETE FROM triad_events WHERE type IN ('paper_closed', 'candidate_scored')")
    _checks(OLD_TYPES, OLD_SETUP_TYPES)
    op.execute(OLD_SETUPS_VIEW)
