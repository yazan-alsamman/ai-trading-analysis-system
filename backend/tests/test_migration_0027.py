"""Migration 0027 on a database with existing data: upgrade -> downgrade -> upgrade. It only
adds the table ``triad_events`` and the view ``triad_setups``; no existing row is read or changed,
and downgrade drops both.

Runs on its own scratch database, created and dropped here."""

import asyncio
import uuid
from pathlib import Path

import asyncpg
import pytest
from alembic.config import Config
from sqlalchemy.engine import make_url

from alembic import command
from tests.conftest import BACKEND_DIR, TEST_DATABASE_URL

SCRATCH_URL = make_url(TEST_DATABASE_URL).set(
    database=f"{make_url(TEST_DATABASE_URL).database}_m0027"
)
MIGRATION = BACKEND_DIR / "alembic" / "versions" / "0027_triad_events.py"


def _run(method: str, query: str, *args, database: str | None = None):
    async def go():
        conn = await asyncpg.connect(
            user=SCRATCH_URL.username,
            password=SCRATCH_URL.password,
            host=SCRATCH_URL.host,
            port=SCRATCH_URL.port,
            database=database or SCRATCH_URL.database,
        )
        try:
            return await getattr(conn, method)(query, *args)
        finally:
            await conn.close()

    return asyncio.run(go())


def _alembic(target: str, *, down: bool = False) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["keep_logging"] = True
    cfg.attributes["database_url"] = SCRATCH_URL.render_as_string(hide_password=False)
    (command.downgrade if down else command.upgrade)(cfg, target)


@pytest.fixture
def scratch():
    drop = f'DROP DATABASE IF EXISTS "{SCRATCH_URL.database}" WITH (FORCE)'
    _run("execute", drop, database="postgres")
    _run("execute", f'CREATE DATABASE "{SCRATCH_URL.database}"', database="postgres")
    try:
        yield
    finally:
        _run("execute", drop, database="postgres")


USER = (
    "INSERT INTO users (id, email, hashed_password, role, is_active) "
    "VALUES ($1, $2, 'x', 'trader', true)"
)
EVENT = (
    "INSERT INTO triad_events (event_id, schema, type, brain, symbol, setup_id, ts, data) "
    "VALUES ($1, 'triad-push/0.1', $2, 'TREND', 'XAUUSD', $3, now(), $4::jsonb)"
)


def _relations() -> set[str]:
    rows = _run(
        "fetch",
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'",
    )
    return {r["table_name"] for r in rows}


def test_upgrade_downgrade_upgrade(scratch) -> None:
    _alembic("0026")
    _run("execute", USER, uuid.uuid4(), "alice@example.com")
    before = _relations()

    _alembic("0027")
    assert _relations() == before | {"triad_events", "triad_setups"}
    _run("execute", EVENT, "s1-signal", "signal", "s1", '{"side": "buy"}')
    _run("execute", EVENT, "s1-trade_closed", "trade_closed", "s1", '{"r": 1.5}')
    row = _run("fetchrow", "SELECT state, events FROM triad_setups WHERE setup_id = 's1'")
    assert (row["state"], row["events"]) == ("closed", 2)
    with pytest.raises(asyncpg.UniqueViolationError):
        _run("execute", EVENT, "s1-signal", "signal", "s1", "{}")
    with pytest.raises(asyncpg.CheckViolationError):  # setup events need a setup_id
        _run("execute", EVENT, "x-signal", "signal", None, "{}")
    with pytest.raises(asyncpg.CheckViolationError):
        _run("execute", EVENT, "x-order", "order", "s2", "{}")

    _alembic("0026", down=True)
    assert _relations() == before
    assert _run("fetchval", "SELECT count(*) FROM users") == 1  # untouched
    _alembic("0027")
    assert _run("fetchval", "SELECT version_num FROM alembic_version") == "0027"


def test_migration_module_is_literal() -> None:
    source = Path(MIGRATION).read_text(encoding="utf-8")
    assert "from app" not in source and "import app" not in source
