"""Phase 2 verification suite for the GOLD APEX v5.06+ Backend vertical.

Runs completely standalone (in-memory SQLite + Fake Redis + ASGI client) with zero Docker
dependency, while also remaining 100% compatible with the PostgreSQL CI suite.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import JSON, Table, Text, event
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles

from app.api.deps import get_current_user, get_principal
from app.api.openapi import build as build_openapi
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models.apex import (
    ApexEvent,
    ApexModelChallenger,
    ApexPillarHealth,
    ApexRadarSnapshot,
    ApexSetup,
    ApexTraderProfile,
)
from app.models.api_key import ADMIN_ONLY_SCOPES, SCOPE_DESCRIPTIONS, ApiKey, Scope
from app.models.expert import PlanInterval, Subscription, SubscriptionStatus
from app.models.notification import (
    Notification,
    NotificationDelivery,
    NotificationPreference,
    NotificationType,
    TelegramLink,
    UserDevice,
)
from app.models.risk import RiskProfile
from app.models.user import User, UserRole
from app.notifications import preferences as prefs_mod
from app.notifications import service as notif_service
from app.notifications import templates
from app.notifications.service import NotifyItem
from app.realtime import protocol
from app.realtime.topics import apex_topic


# Enable SQLite compilation for PostgreSQL JSONB / ARRAY columns during offline unit tests
@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type: Any, _compiler: Any, **_kw: Any) -> str:
    return "JSON"


@compiles(ARRAY, "sqlite")
def _compile_array_sqlite(_type: Any, _compiler: Any, **_kw: Any) -> str:
    return "JSON"


class _FakePipeline:
    def __init__(self, redis: _FakeRedis) -> None:
        self._redis = redis
        self._ops: list[tuple[str, tuple[Any, ...]]] = []

    def incr(self, key: str) -> _FakePipeline:
        self._ops.append(("incr", (key,)))
        return self

    def expire(self, key: str, ttl: int) -> _FakePipeline:
        self._ops.append(("expire", (key, ttl)))
        return self

    def publish(self, channel: str, payload: str) -> _FakePipeline:
        self._ops.append(("publish", (channel, payload)))
        return self

    async def execute(self) -> list[Any]:
        out: list[Any] = []
        for op, args in self._ops:
            if op == "incr":
                k = args[0]
                self._redis.counters[k] = self._redis.counters.get(k, 0) + 1
                out.append(self._redis.counters[k])
            elif op == "expire":
                out.append(True)
            elif op == "publish":
                self._redis.published.append((args[0], args[1]))
                out.append(1)
        return out


class _FakeRedis:
    def __init__(self) -> None:
        self.counters: dict[str, int] = {}
        self.published: list[tuple[str, str]] = []

    def pipeline(self, transaction: bool = False) -> _FakePipeline:
        return _FakePipeline(self)

    async def publish(self, channel: str, payload: str) -> int:
        self.published.append((channel, payload))
        return 1


TEST_TABLES: tuple[Table, ...] = (
    User.__table__,
    RiskProfile.__table__,
    Subscription.__table__,
    Notification.__table__,
    NotificationDelivery.__table__,
    NotificationPreference.__table__,
    TelegramLink.__table__,
    UserDevice.__table__,
    ApexEvent.__table__,
    ApexSetup.__table__,
    ApexRadarSnapshot.__table__,
    ApexTraderProfile.__table__,
    ApexPillarHealth.__table__,
    ApexModelChallenger.__table__,
)


@pytest.fixture
async def sqlite_session() -> AsyncIterator[AsyncSession]:
    """Isolated async SQLite session containing User, Risk, Subscription, Notification & APEX."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn: Any, _rec: Any) -> None:
        dbapi_conn.create_function("clock_timestamp", 0, lambda: datetime.now(UTC).isoformat())
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=OFF")
        cursor.close()

    # Create tables cleanly without PG-specific server_defaults like gen_random_uuid() / ::jsonb
    async with engine.begin() as conn:
        for orig_table in TEST_TABLES:
            # Build a lightweight SQLite copy with portable defaults
            cols_sql = []
            for col in orig_table.columns:
                col_type = col.type
                if isinstance(col_type, (JSONB, ARRAY, JSON)):
                    sql_t = "TEXT"
                elif isinstance(col_type, Text):
                    sql_t = "TEXT"
                else:
                    sql_t = col_type.compile(dialect=engine.dialect)
                pk = " PRIMARY KEY" if col.primary_key and len(orig_table.primary_key) == 1 else ""
                auto = " AUTOINCREMENT" if pk and sql_t.upper() == "INTEGER" else ""
                if pk and col.autoincrement is True and "INT" in sql_t.upper():
                    sql_t = "INTEGER"
                    auto = " AUTOINCREMENT"
                cols_sql.append(f'"{col.name}" {sql_t}{pk}{auto}')
            if len(orig_table.primary_key) > 1:
                pks = ", ".join(f'"{c.name}"' for c in orig_table.primary_key)
                cols_sql.append(f"PRIMARY KEY ({pks})")
            await conn.exec_driver_sql(
                f'CREATE TABLE "{orig_table.name}" ({", ".join(cols_sql)})'
            )

    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


def _make_user(email: str, role: UserRole) -> User:
    now = datetime.now(UTC)
    return User(
        id=uuid.uuid4(),
        email=email,
        full_name=email.split("@")[0],
        hashed_password="hashed",
        role=role,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def _sample_signal_event(
    event_id: str = "ev_sig_001",
    setup_id: str = "apx_xauusd_p03_001",
    pillar: str = "P03_Round50_AI",
    entry: float = 3550.25,
    sl: float = 3528.25,
    ts: datetime | None = None,
) -> dict[str, Any]:
    when = ts or datetime.now(UTC)
    sl_dist = round(abs(entry - sl), 2)
    return {
        "schema": "apex-push/1.0",
        "engine_version": "5.06.0",
        "event_id": event_id,
        "type": "signal_detected",
        "symbol": "XAUUSD",
        "pillar": pillar,
        "setup_id": setup_id,
        "ts_utc": int(when.timestamp()),
        "ts_iso": when.isoformat(),
        "data": {
            "setup_id": setup_id,
            "symbol": "XAUUSD",
            "pillar": pillar,
            "magic": 5103,
            "direction": "buy",
            "entry_price": entry,
            "sl_price": sl,
            "sl_dist": sl_dist,
            "sl_pct_price": round((sl_dist / entry) * 100.0, 3),
            "sl_taper_applied": False,
            "percentile_score": 0.91,
            "threshold": 0.72,
            "conviction_mult": 1.30,
            "shap": {
                "method": "treeshap",
                "base_value": 0.0,
                "raw_score": 0.85,
                "top_positive": [
                    {
                        "feature": "ret_15m",
                        "label_en": "15m Momentum",
                        "label_ar": "زخم 15 دقيقة",
                        "value": 0.0042,
                        "contribution": 0.34,
                    }
                ],
                "top_negative": [],
            },
            "context": {"datr": 38.5, "ny_hour": 9},
        },
    }


# --- 1. Metadata, Migration, Scope & OpenAPI -----------------------------------------------------


def test_alembic_0032_and_metadata_integrity() -> None:
    expected_tables = {
        "apex_events",
        "apex_setups",
        "apex_radar_snapshots",
        "apex_trader_profiles",
        "apex_pillar_health",
        "apex_model_challengers",
    }
    assert expected_tables <= set(Base.metadata.tables.keys())
    assert Scope.apex_write.value == "apex:write"
    assert Scope.apex_write.value in ADMIN_ONLY_SCOPES
    assert Scope.apex_write in SCOPE_DESCRIPTIONS
    assert NotificationType.apex_signal.value == "apex_signal"
    assert prefs_mod.DEFAULT_MATRIX[NotificationType.apex_signal]["telegram"] is True

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["0032"]
    rev = script.get_revision("0032")
    assert rev is not None and rev.down_revision == "0031"


def test_openapi_schema_builds_with_apex_routes() -> None:
    schema = build_openapi(app)
    paths = schema["paths"]
    for expected in (
        "/api/v1/apex/events",
        "/api/v1/apex/overview",
        "/api/v1/apex/setups/open",
        "/api/v1/apex/setups/closed",
        "/api/v1/apex/setups/{setup_id}",
        "/api/v1/apex/radar",
        "/api/v1/apex/trader-profile",
        "/api/v1/apex/risk-preview",
        "/api/v1/apex/what-if",
        "/api/v1/admin/apex/events",
        "/api/v1/admin/apex/health",
    ):
        assert expected in paths, f"Missing route in OpenAPI: {expected}"


def test_websocket_apex_protocol_validation() -> None:
    msg = protocol.client_message_adapter.validate_json('{"op":"subscribe","topic":"apex"}')
    assert msg.topic == "apex"
    assert apex_topic() == "apex:live"
    with pytest.raises(ValidationError):
        protocol.client_message_adapter.validate_json(
            '{"op":"subscribe","topic":"apex","timeframe":"1m"}'
        )


# --- 2. Bilingual AR/EN Telegram Rendering & Deep Links ------------------------------------------


def test_bilingual_apex_telegram_templates_and_escaping() -> None:
    sample_data = {
        "event_kind": "signal_detected",
        "setup_id": "apx_xauusd_p03_001",
        "symbol": "XAUUSD",
        "pillar": "P03_Round50_AI",
        "pillar_label": "Round $50 Level <AI>",
        "direction": "buy",
        "price_digits": 2,
        "entry_price": 3550.25,
        "sl_price": 3528.25,
        "sl_dist": 22.0,
        "sl_taper_applied": True,
        "percentile_score": 0.91,
        "explanation_ar": "زخم صاعد قوي عند 3550.25.",
        "explanation_en": "Strong bullish impulse at 3550.25.",
        "personal_plan": {
            "fit_score": 92,
            "fit_grade": "excellent",
            "recommended_lots": 0.08,
            "effective_risk_usd": 176.0,
            "effective_risk_pct": 0.70,
            "sl_pct_price": 0.62,
            "recommended_tp_choice": "balanced",
            "warnings_ar": ["ملاحظة تجريبية <test>"],
            "warnings_en": ["Sample warning <test>"],
        },
        "multi_tp": {
            "official_choice": "balanced",
            "options": {
                "conservative": {
                    "label_en": "Conservative",
                    "label_ar": "محافظ",
                    "tp1_price": 3572.25,
                    "tp1_r": 1.0,
                },
                "balanced": {
                    "label_en": "Balanced v5.06",
                    "label_ar": "متوازن v5.06",
                    "tp1_price": 3576.65,
                    "tp1_r": 1.2,
                    "tp2_price": 3605.25,
                    "tp2_r": 2.5,
                },
                "runner": {
                    "label_en": "Runner",
                    "label_ar": "طويل النفس",
                    "tp1_price": 3583.25,
                    "tp1_r": 1.5,
                    "tp2_price": 3616.25,
                    "tp2_r": 3.0,
                },
            },
        },
    }

    for lang in ("ar", "en"):
        title, body = templates.inbox("apex_signal", sample_data, lang)
        tg_html = templates.telegram(title, body)
        assert "XAUUSD" in title
        assert "0.08" in body
        assert "92/100" in body
        # Ensure dynamic <AI> and <test> are safely HTML-escaped
        assert "&lt;AI&gt;" in tg_html
        assert "&lt;test&gt;" in tg_html

    # Lifecycle updates: TP1 partial, trailing stop, pyramid, trade closed
    for kind, extra in (
        (
            "tp1_partial_closed",
            {"closed_pct": 30, "new_sl": 3550.25, "be_protected": True, "current_price": 3577.0},
        ),
        ("sl_trailed", {"new_sl": 3568.0, "locked_r": 0.81, "current_price": 3592.0}),
        ("be_pyramid_added", {"entry_price": 3578.0, "sl_price": 3556.0}),
        (
            "trade_closed",
            {
                "exit_price": 3605.25,
                "entry_price": 3550.25,
                "realized_r": 2.50,
                "exit_reason": "tp",
            },
        ),
    ):
        title_ar, body_ar = templates.inbox(
            "apex_signal", {**sample_data, "event_kind": kind, **extra}, "ar"
        )
        title_en, body_en = templates.inbox(
            "apex_signal", {**sample_data, "event_kind": kind, **extra}, "en"
        )
        assert title_ar and body_ar
        assert title_en and body_en

    dl = templates.deep_link("apex_signal", sample_data, "notif-123")
    assert dl["screen"] == "apex_signal"
    assert dl["setup_id"] == "apx_xauusd_p03_001"


# --- 3. Full E2E Ingestion, Correlation, Entitlements, Risk Preview & What-If --------------------


@pytest.mark.asyncio
async def test_e2e_apex_ingest_correlation_entitlements_and_personal_alerts(
    sqlite_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_redis = _FakeRedis()
    dispatched_items: list[NotifyItem] = []

    async def _fake_prepare(
        session: AsyncSession, redis: Any, items: list[NotifyItem], now: Any = None
    ) -> notif_service.Prepared:
        dispatched_items.extend(items)
        return notif_service.Prepared(
            notifications=[
                {"id": uuid.uuid4(), "user_id": i.user_id, "type": i.type} for i in items
            ]
        )

    async def _fake_after_commit(redis: Any, prepared: notif_service.Prepared) -> None:
        return None

    monkeypatch.setattr(notif_service, "prepare", _fake_prepare)
    monkeypatch.setattr(notif_service, "after_commit", _fake_after_commit)
    # Force deterministic local explanation fallback (no external HTTP calls in unit tests)
    monkeypatch.setenv("AI_SERVICE_URL", "")
    monkeypatch.setenv("APEX_REQUIRE_SUBSCRIPTION", "true")
    monkeypatch.setenv("APEX_ENABLED", "true")
    get_settings.cache_clear()

    # Seed users: admin, entitled subscriber (matched_only), entitled subscriber (all), free user
    admin = _make_user("admin@apex.test", UserRole.admin)
    sub_all = _make_user("sub_all@apex.test", UserRole.trader)
    sub_strict = _make_user("sub_strict@apex.test", UserRole.trader)
    free_user = _make_user("free@apex.test", UserRole.trader)
    sqlite_session.add_all([admin, sub_all, sub_strict, free_user])

    now = datetime.now(UTC)
    for uid, bal in (
        (admin.id, 50_000.0),
        (sub_all.id, 25_000.0),
        (sub_strict.id, 1_000.0),
        (free_user.id, 10_000.0),
    ):
        sqlite_session.add(
            RiskProfile(
                user_id=uid,
                account_size=bal,
                quote_currency="USD",
                leverage=100.0,
                config={},
                updated_at=now,
            )
        )

    # Active signals_feed subscriptions for sub_all & sub_strict ONLY (free_user has none)
    expert_id = admin.id
    for uid in (sub_all.id, sub_strict.id):
        sqlite_session.add(
            Subscription(
                id=uuid.uuid4(),
                user_id=uid,
                expert_id=expert_id,
                plan_id=uuid.uuid4(),
                status=SubscriptionStatus.active,
                price=Decimal("49.00"),
                currency="USD",
                interval=PlanInterval.month,
                perks={"signals_feed": True, "chat": True, "premium_posts": True},
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=29),
                created_at=now,
            )
        )

    # sub_strict uses matched_only with min_fit_score=95 + notify_open_updates=False
    sqlite_session.add(
        ApexTraderProfile(
            user_id=sub_strict.id,
            style="scalp",
            tp_preference="conservative",
            risk_tolerance="low",
            risk_pct=0.5,
            notify_mode="matched_only",
            notify_open_updates=False,
            min_fit_score=95,
            preferred_pillars=[],
            onboarding_completed=True,
            updated_at=now,
        )
    )
    sqlite_session.add(
        ApexTraderProfile(
            user_id=sub_all.id,
            style="intraday_balanced",
            tp_preference="balanced",
            risk_tolerance="medium",
            risk_pct=0.5,
            notify_mode="all",
            notify_open_updates=True,
            min_fit_score=65,
            preferred_pillars=["P03_Round50_AI"],
            onboarding_completed=True,
            updated_at=now,
        )
    )
    await sqlite_session.commit()

    # Override FastAPI deps cleanly for ASGI requests
    active_user_holder: dict[str, User] = {"user": admin}
    admin_key_row = ApiKey(
        id=uuid.uuid4(),
        user_id=admin.id,
        name="vps-apex",
        prefix="apx12345",
        key_hash="x" * 64,
        scopes=[Scope.apex_write.value],
        created_at=now,
    )

    async def _override_session() -> AsyncIterator[AsyncSession]:
        yield sqlite_session

    async def _override_current_user() -> User:
        return active_user_holder["user"]

    from app.api.deps import Principal

    writer_principal_holder: dict[str, Principal] = {
        "principal": Principal(user=admin, api_key=admin_key_row)
    }

    async def _override_principal() -> Principal:
        return writer_principal_holder["principal"]

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_current_user] = _override_current_user
    app.dependency_overrides[get_principal] = _override_principal
    monkeypatch.setattr("app.api.v1.apex.get_redis", lambda: fake_redis)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            # A. Enforce apex:write admin-only API key rule (JWT without api_key must fail 403)
            writer_principal_holder["principal"] = Principal(user=admin, api_key=None)
            resp_no_key = await client.post(
                "/api/v1/apex/events", json={"events": [_sample_signal_event()]}
            )
            assert resp_no_key.status_code == 403

            # Restore valid admin API key with apex:write
            writer_principal_holder["principal"] = Principal(user=admin, api_key=admin_key_row)

            # B. Push signal_detected + heartbeat + radar_snapshot
            radar_ev = {
                "schema": "apex-push/1.0",
                "engine_version": "5.06.0",
                "event_id": "ev_rad_001",
                "type": "radar_snapshot",
                "symbol": "XAUUSD",
                "ts_utc": int(now.timestamp()),
                "data": {
                    "symbol": "XAUUSD",
                    "close_price": 3550.25,
                    "near_misses": [
                        {
                            "pillar": "P05_StructLvl",
                            "direction": "buy",
                            "trigger_price": 3562.0,
                            "distance_usd": 11.75,
                            "condition_ar": "كسر قمة اليوم السابق",
                            "condition_en": "Break PDH",
                        }
                    ],
                    "what_if_grid": [],
                },
            }
            hb_ev = {
                "schema": "apex-push/1.0",
                "engine_version": "5.06.0",
                "event_id": "ev_hb_001",
                "type": "heartbeat",
                "symbol": "XAUUSD",
                "ts_utc": int(now.timestamp()),
                "data": {"active_symbols": ["XAUUSD"], "open_positions_count": 0},
            }
            sig_ev = _sample_signal_event(ts=now)

            resp = await client.post(
                "/api/v1/apex/events", json={"events": [sig_ev, radar_ev, hb_ev]}
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["accepted"] == 3
            assert body["duplicates"] == 0
            assert body["setups_upserted"] == 1
            # admin + sub_all notified; free_user excluded (not entitled);
            # sub_strict excluded (1K account + scalp style -> fit_score < 95 in matched_only mode)
            notified_uids = {i.user_id for i in dispatched_items}
            assert admin.id in notified_uids
            assert sub_all.id in notified_uids
            assert free_user.id not in notified_uids
            assert sub_strict.id not in notified_uids
            assert any(ch == "ws:apex:live" for ch, _ in fake_redis.published)

            # C. Idempotency: resending exact batch produces 0 accepted, 3 duplicates
            resp_dup = await client.post(
                "/api/v1/apex/events", json={"events": [sig_ev, radar_ev, hb_ev]}
            )
            assert resp_dup.status_code == 200
            assert resp_dup.json()["accepted"] == 0
            assert resp_dup.json()["duplicates"] == 3

            # D. Subscription Gate Check: free user gets locked preview on open setups & 403 radar
            active_user_holder["user"] = free_user
            ov_free = (await client.get("/api/v1/apex/overview")).json()
            assert ov_free["entitled"] is False
            assert ov_free["heartbeat_stale"] is False
            assert ov_free["open_setups_count"] == 1

            open_free = (await client.get("/api/v1/apex/setups/open")).json()
            assert open_free["entitled"] is False
            assert open_free["items"][0]["locked"] is True
            assert open_free["items"][0]["entry_price"] is None
            assert open_free["items"][0]["personal_plan"] is None

            rad_free = await client.get("/api/v1/apex/radar?symbol=XAUUSD")
            assert rad_free.status_code == 403
            wi_free = await client.post(
                "/api/v1/apex/what-if", json={"symbol": "XAUUSD", "hypothetical_close": 3565.0}
            )
            assert wi_free.status_code == 403

            # E. Entitled subscriber gets full live setup + personal_plan + Radar + What-If!
            active_user_holder["user"] = sub_all
            open_sub = (await client.get("/api/v1/apex/setups/open")).json()
            assert open_sub["entitled"] is True
            item = open_sub["items"][0]
            assert item["locked"] is False
            assert item["entry_price"] == 3550.25
            assert item["personal_plan"]["recommended_lots"] > 0
            assert item["personal_plan"]["fit_score"] >= 85
            assert item["multi_tp"]["official_choice"] == "balanced"
            assert item["explanation_ar"] and item["explanation_en"]

            rad_sub = await client.get("/api/v1/apex/radar?symbol=XAUUSD")
            assert rad_sub.status_code == 200
            assert rad_sub.json()["close_price"] == 3550.25

            wi_sub = await client.post(
                "/api/v1/apex/what-if", json={"symbol": "XAUUSD", "hypothetical_close": 3565.0}
            )
            assert wi_sub.status_code == 200
            assert wi_sub.json()["scenarios"][0]["would_trigger"] is True

            # F. Correlated MT5 lifecycle: trade_opened -> tp1_partial -> sl_trailed -> trade_closed
            dispatched_items.clear()
            lifecycle_events = [
                {
                    "schema": "apex-push/1.0",
                    "engine_version": "5.06.0",
                    "event_id": "ev_open_99001",
                    "type": "trade_opened",
                    "symbol": "XAUUSD",
                    "pillar": "P03_Round50_AI",
                    "setup_id": "mt5_99001",
                    "ts_utc": int((now + timedelta(seconds=15)).timestamp()),
                    "data": {
                        "ticket": 99001,
                        "magic": 5103,
                        "direction": "buy",
                        "volume": 0.10,
                        "entry_price": 3550.30,
                        "sl": 3528.25,
                        "sl_dist": 22.05,
                    },
                },
                {
                    "schema": "apex-push/1.0",
                    "engine_version": "5.06.0",
                    "event_id": "ev_tp1_99001",
                    "type": "trade_updated",
                    "symbol": "XAUUSD",
                    "pillar": "P03_Round50_AI",
                    "setup_id": "mt5_99001",
                    "ts_utc": int((now + timedelta(minutes=2)).timestamp()),
                    "data": {
                        "ticket": 99001,
                        "update_kind": "tp1_partial_closed",
                        "closed_pct": 30.0,
                        "new_sl": 3550.30,
                        "be_protected": True,
                        "current_price": 3577.50,
                    },
                },
                {
                    "schema": "apex-push/1.0",
                    "engine_version": "5.06.0",
                    "event_id": "ev_close_99001",
                    "type": "trade_closed",
                    "symbol": "XAUUSD",
                    "pillar": "P03_Round50_AI",
                    "setup_id": "mt5_99001",
                    "ts_utc": int((now + timedelta(minutes=4)).timestamp()),
                    "data": {
                        "ticket": 99001,
                        "exit_price": 3605.30,
                        "realized_r": 2.50,
                        "net_pnl_usd": 540.0,
                        "exit_reason": "tp",
                    },
                },
            ]
            resp_lc = await client.post("/api/v1/apex/events", json={"events": lifecycle_events})
            assert resp_lc.status_code == 200
            assert resp_lc.json()["accepted"] == 3

            # Correlated into SAME setup_id (apx_xauusd_p03_001), now closed with 4 timeline steps
            detail = (await client.get("/api/v1/apex/setups/apx_xauusd_p03_001")).json()
            assert detail["state"] == "closed"
            assert detail["realized_r"] == 2.5
            assert detail["current_sl"] == 3550.30
            assert len(detail["updates"]) == 4

            # Closed track record is unlocked even for free_user!
            active_user_holder["user"] = free_user
            closed_free = (await client.get("/api/v1/apex/setups/closed")).json()
            assert closed_free["total"] == 1
            assert closed_free["summary"]["wins"] == 1
            assert closed_free["summary"]["total_r"] == 2.5
            assert closed_free["items"][0]["locked"] is False

            # G. Trader DNA Onboarding + $1K Micro Account Risk Preview Guard
            put_prof = await client.put(
                "/api/v1/apex/trader-profile",
                json={
                    "style": "intraday_balanced",
                    "tp_preference": "balanced",
                    "risk_tolerance": "medium",
                    "risk_pct": 0.5,
                    "notify_mode": "matched_only",
                    "min_fit_score": 70,
                    "account_size": 1000.0,
                    "leverage": 100.0,
                    "onboarding_completed": True,
                },
            )
            assert put_prof.status_code == 200
            prof_body = put_prof.json()
            assert prof_body["account_size"] == 1000.0
            assert prof_body["is_micro_account"] is True
            assert prof_body["onboarding_completed"] is True

            # Wide $85 SL on $1K account must trigger $1K safety skip!
            prev_1k = await client.post(
                "/api/v1/apex/risk-preview",
                json={
                    "symbol": "XAUUSD",
                    "pillar": "P03_Round50_AI",
                    "direction": "buy",
                    "entry_price": 3550.0,
                    "sl_price": 3465.0,
                },
            )
            assert prev_1k.status_code == 200
            p1k = prev_1k.json()["personal_plan"]
            assert p1k["is_micro_account"] is True
            assert p1k["fit_grade"] == "skip"
            assert p1k["recommended_lots"] == 0.0
            assert len(p1k["warnings_ar"]) >= 1

            # H. Toggling APEX_REQUIRE_SUBSCRIPTION=false unlocks Radar for free users too
            monkeypatch.setenv("APEX_REQUIRE_SUBSCRIPTION", "false")
            get_settings.cache_clear()
            rad_unlocked = await client.get("/api/v1/apex/radar?symbol=XAUUSD")
            assert rad_unlocked.status_code == 200
            ov_unlocked = (await client.get("/api/v1/apex/overview")).json()
            assert ov_unlocked["entitled"] is True
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
