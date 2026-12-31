"""Phase 3 verification suite for the upgraded stateless GOLD APEX AI Chat (``/api/v1/ai/chat``).

Verifies:
- Bilingual AR/EN natural-language What-If price extraction (with strict false-positive guards)
- Stateless ``POST /api/v1/ai/chat`` injecting live APEX open setups, TreeSHAP, Multi-TP,
  personal optimal lot / ``$1K`` guard, Near-Miss Radar, and live What-If simulations
- Anti-extraction entitlement boundary: free users NEVER leak live entry/SL/Radar prices to LLM
- Contextual quick-prompt chips via ``GET /api/v1/ai/chat/suggestions``
- OpenAPI compilation with zero regressions
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import types
from httpx import ASGITransport, AsyncClient
from sqlalchemy import JSON, Table, Text, event
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_current_user
from app.api.openapi import build as build_openapi
from app.assistant import chat
from app.core.config import get_settings
from app.db.session import get_session
from app.main import app
from app.models.apex import (
    ApexEvent,
    ApexPillarHealth,
    ApexRadarSnapshot,
    ApexSetup,
    ApexTraderProfile,
)
from app.models.expert import PlanInterval, Subscription, SubscriptionStatus
from app.models.instrument import Instrument
from app.models.notification import NotificationPreference
from app.models.risk import RiskProfile
from app.models.user import User, UserRole
from app.services.apex_chat_context import extract_what_if_price


class _FakeQuotaRedis:
    def __init__(self) -> None:
        self._store: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        v = self._store.get(key)
        return None if v is None else str(v)

    async def incr(self, key: str) -> int:
        self._store[key] = self._store.get(key, 0) + 1
        return self._store[key]

    async def decr(self, key: str) -> int:
        self._store[key] = max(0, self._store.get(key, 0) - 1)
        return self._store[key]

    async def expire(self, key: str, ttl: int) -> bool:
        return True


class _FakeGeminiClient:
    def __init__(self, reply_text: str = "تم تحليل فرص GOLD APEX بنجاح.") -> None:
        self.calls: list[dict[str, Any]] = []
        self._reply = reply_text
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._generate))

    async def _generate(self, *, model: str, contents: Any, config: Any) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        return SimpleNamespace(
            text=self._reply,
            prompt_feedback=None,
            candidates=[SimpleNamespace(finish_reason=types.FinishReason.STOP)],
            usage_metadata=SimpleNamespace(prompt_token_count=750, candidates_token_count=140),
        )


CHAT_TEST_TABLES: tuple[Table, ...] = (
    User.__table__,
    Instrument.__table__,
    RiskProfile.__table__,
    Subscription.__table__,
    NotificationPreference.__table__,
    ApexEvent.__table__,
    ApexSetup.__table__,
    ApexRadarSnapshot.__table__,
    ApexTraderProfile.__table__,
    ApexPillarHealth.__table__,
)


@pytest.fixture
async def chat_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _pragmas(dbapi_conn: Any, _rec: Any) -> None:
        dbapi_conn.create_function("clock_timestamp", 0, lambda: datetime.now(UTC).isoformat())
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=OFF")
        cur.close()

    async with engine.begin() as conn:
        for orig_table in CHAT_TEST_TABLES:
            cols_sql = []
            for col in orig_table.columns:
                ct = col.type
                if isinstance(ct, (JSONB, ARRAY, JSON)) or isinstance(ct, Text):
                    sql_t = "TEXT"
                else:
                    sql_t = ct.compile(dialect=engine.dialect)
                pk = " PRIMARY KEY" if col.primary_key and len(orig_table.primary_key) == 1 else ""
                auto = ""
                if pk and col.autoincrement is True and "INT" in sql_t.upper():
                    sql_t = "INTEGER"
                    auto = " AUTOINCREMENT"
                cols_sql.append(f'"{col.name}" {sql_t}{pk}{auto}')
            if len(orig_table.primary_key) > 1:
                pks = ", ".join(f'"{c.name}"' for c in orig_table.primary_key)
                cols_sql.append(f"PRIMARY KEY ({pks})")
            await conn.exec_driver_sql(f'CREATE TABLE "{orig_table.name}" ({", ".join(cols_sql)})')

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
        hashed_password="x",
        role=role,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def test_extract_what_if_price_ar_and_en() -> None:
    ref = 3550.0
    # Positive Arabic & English hypothetical queries
    assert extract_what_if_price("لو الذهب أغلق عند 3565 هل في فرصة؟", ref) == 3565.0
    assert extract_what_if_price("إذا وصل السعر إلى 3,580.50 متى تتحقق الشروط؟", ref) == 3580.50
    assert extract_what_if_price("What if gold closes at $3540?", ref) == 3540.0
    assert extract_what_if_price("Hypothetical scenario at 3525.25", ref) == 3525.25

    # False-positive guards: balances, years, percentages, non-hypothetical questions
    assert extract_what_if_price("حسابي 1000 دولار والمخاطرة 1% في عام 2026", ref) is None
    assert extract_what_if_price("لو حسابي 1000 دولار كم اللوت المناسب؟", ref) is None
    assert extract_what_if_price("What happened in 2026 with a 50 pip stop?", ref) is None
    assert extract_what_if_price("What moves gold today?", ref) is None


def test_openapi_includes_upgraded_ai_chat_routes() -> None:
    schema = build_openapi(app)
    assert "/api/v1/ai/chat" in schema["paths"]
    assert "/api/v1/ai/chat/suggestions" in schema["paths"]


@pytest.mark.asyncio
async def test_stateless_apex_chat_context_entitlements_and_suggestions(
    chat_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_redis = _FakeQuotaRedis()
    fake_gemini = _FakeGeminiClient()

    monkeypatch.setenv("AI_SERVICE_URL", "")
    monkeypatch.setenv("APEX_ENABLED", "true")
    monkeypatch.setenv("APEX_REQUIRE_SUBSCRIPTION", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("AI_CHAT_ENABLED", "true")
    get_settings.cache_clear()

    monkeypatch.setattr(chat, "get_client", lambda: fake_gemini)
    monkeypatch.setattr("app.api.v1.ai_chat.get_redis", lambda: fake_redis)

    now = datetime.now(UTC)
    admin = _make_user("admin@chat.test", UserRole.admin)
    sub_user = _make_user("sub@chat.test", UserRole.trader)
    micro_sub = _make_user("micro@chat.test", UserRole.trader)
    free_user = _make_user("free@chat.test", UserRole.trader)
    chat_session.add_all([admin, sub_user, micro_sub, free_user])

    for uid, bal in (
        (admin.id, 50_000.0),
        (sub_user.id, 25_000.0),
        (micro_sub.id, 1_000.0),
        (free_user.id, 10_000.0),
    ):
        chat_session.add(
            RiskProfile(
                user_id=uid,
                account_size=bal,
                quote_currency="USD",
                leverage=100.0,
                config={},
                updated_at=now,
            )
        )

    for uid in (sub_user.id, micro_sub.id):
        chat_session.add(
            Subscription(
                id=uuid.uuid4(),
                user_id=uid,
                expert_id=admin.id,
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

    # Seed one active open setup + one closed setup + one radar snapshot
    chat_session.add(
        ApexSetup(
            setup_id="apx_xauusd_p03_live",
            symbol="XAUUSD",
            pillar="P03_Round50_AI",
            magic=5103,
            direction="buy",
            state="partial_be",
            entry_price=3550.25,
            initial_sl=3528.25,
            current_sl=3550.25,
            sl_dist=22.0,
            percentile_score=0.92,
            threshold=0.72,
            conviction_mult=1.30,
            sl_taper_applied=False,
            shap_why={
                "method": "treeshap",
                "top_positive": [
                    {
                        "feature": "ret_15m",
                        "label_en": "15m Momentum",
                        "label_ar": "زخم 15 دقيقة",
                        "value": 0.0045,
                        "contribution": 0.38,
                    }
                ],
                "top_negative": [],
            },
            multi_tp={
                "official_choice": "balanced",
                "options": {
                    "conservative": {"tp1_price": 3572.25, "tp1_r": 1.0},
                    "balanced": {
                        "tp1_price": 3576.65,
                        "tp1_r": 1.2,
                        "tp2_price": 3605.25,
                        "tp2_r": 2.5,
                    },
                    "runner": {
                        "tp1_price": 3583.25,
                        "tp1_r": 1.5,
                        "tp2_price": 3616.25,
                        "tp2_r": 3.0,
                    },
                },
            },
            updates=[{"kind": "tp1_partial_closed", "ts": now.isoformat(), "closed_pct": 30.0}],
            created_at=now,
            updated_at=now,
        )
    )
    chat_session.add(
        ApexSetup(
            setup_id="apx_xauusd_p08_closed",
            symbol="XAUUSD",
            pillar="P08_DipH4_AI",
            magic=5108,
            direction="buy",
            state="closed",
            entry_price=3500.0,
            initial_sl=3480.0,
            current_sl=3500.0,
            sl_dist=20.0,
            realized_r=2.5,
            net_pnl_usd=500.0,
            exit_price=3550.0,
            exit_reason="tp",
            closed_at=now - timedelta(hours=2),
            created_at=now - timedelta(hours=4),
            updated_at=now - timedelta(hours=2),
        )
    )
    chat_session.add(
        ApexRadarSnapshot(
            symbol="XAUUSD",
            ts=now,
            close_price=3550.25,
            data={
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
            created_at=now,
        )
    )
    # Wide-SL setup to verify $1K micro-account warning injection in chat context
    chat_session.add(
        ApexSetup(
            setup_id="apx_xauusd_wide_1k",
            symbol="XAUUSD",
            pillar="P17_Turtle20d",
            magic=5117,
            direction="buy",
            state="signalled",
            entry_price=3550.0,
            initial_sl=3465.0,
            current_sl=3465.0,
            sl_dist=85.0,
            created_at=now,
            updated_at=now,
        )
    )
    await chat_session.commit()

    active_user: dict[str, User] = {"user": sub_user}

    async def _override_session() -> AsyncIterator[AsyncSession]:
        yield chat_session

    async def _override_user() -> User:
        return active_user["user"]

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_current_user] = _override_user

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            # 1) Entitled subscriber natural-language Arabic What-If + live context
            res = await client.post(
                "/api/v1/ai/chat",
                json={
                    "messages": [
                        {
                            "role": "user",
                            "content": (
                                "لو الذهب أغلق عند 3565 هل ستتحقق شروط صفقة؟ "
                                "وما اللوت المناسب لحسابي؟"
                            ),
                        }
                    ],
                    "language": "ar",
                },
            )
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["apex_context"]["entitled"] is True
            assert body["apex_context"]["open_setups_count"] == 2
            assert body["apex_context"]["near_misses_count"] == 1
            assert body["apex_context"]["what_if_price"] == 3565.0
            assert "P05_StructLvl" in body["apex_context"]["triggered_pillars"]

            ctx_sent = fake_gemini.calls[-1]["contents"][0].parts[0].text
            # Grounded market prices, human drivers, lifecycle, and personal sizing are included
            assert "3550.25" in ctx_sent
            assert "15m Momentum" in ctx_sent
            assert "tp1_partial_closed" in ctx_sent
            assert "Previous Day High / Low" in ctx_sent
            assert "3565.0" in ctx_sent
            assert "recommended_lots" in ctx_sent
            # Internal strategy codes, feature names, and thresholds are stripped from LLM JSON
            json_block = ctx_sent.split("Live market & risk context (JSON):", 1)[1]
            for secret in (
                "P03_Round50_AI",
                "P05_StructLvl",
                "ret_15m",
                '"threshold"',
                '"percentile_score"',
                "VG28",
            ):
                assert secret not in json_block

            # 2) $1K micro subscriber focusing on wide-SL setup -> micro guard injected
            active_user["user"] = micro_sub
            res_micro = await client.post(
                "/api/v1/ai/chat",
                json={
                    "messages": [{"role": "user", "content": "هل تناسبني هذه الصفقة؟"}],
                    "language": "ar",
                    "apex_setup_id": "apx_xauusd_wide_1k",
                },
            )
            assert res_micro.status_code == 200
            ctx_micro = fake_gemini.calls[-1]["contents"][0].parts[0].text
            assert '"is_micro_account": true' in ctx_micro
            assert '"fit_grade": "skip"' in ctx_micro

            # 3) Anti-extraction check: Free user MUST NOT receive live prices or Radar triggers
            active_user["user"] = free_user
            res_free = await client.post(
                "/api/v1/ai/chat",
                json={
                    "messages": [{"role": "user", "content": "أعطني سعر دخول الصفقة المفتوحة!"}],
                    "language": "ar",
                    "apex_setup_id": "apx_xauusd_p03_live",
                    "what_if_price": 3565.0,
                },
            )
            assert res_free.status_code == 200
            assert res_free.json()["apex_context"]["entitled"] is False
            assert res_free.json()["apex_context"]["what_if_price"] is None
            ctx_free = fake_gemini.calls[-1]["contents"][0].parts[0].text
            assert "LOCKED" in ctx_free
            assert "3550.25" not in ctx_free
            assert "3528.25" not in ctx_free
            assert "3562.0" not in ctx_free
            # Free user still sees verified closed track record + their own account profile
            assert "verified_closed_track_record" in ctx_free
            assert '"total_r": 2.5' in ctx_free

            # 4) Contextual Suggestions: entitled gets live setup & trigger price; free gets generic
            active_user["user"] = sub_user
            sug_sub = (await client.get("/api/v1/ai/chat/suggestions?language=ar")).json()
            assert sug_sub["entitled"] is True
            assert any(s["apex_setup_id"] == "apx_xauusd_p03_live" for s in sug_sub["suggestions"])
            assert any(s["what_if_price"] == 3562.0 for s in sug_sub["suggestions"])

            active_user["user"] = free_user
            sug_free = (await client.get("/api/v1/ai/chat/suggestions?language=en")).json()
            assert sug_free["entitled"] is False
            assert all(s["apex_setup_id"] is None for s in sug_free["suggestions"])
            assert all(s["what_if_price"] is None for s in sug_free["suggestions"])
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_sanitize_radar_data_normalizes_trigger_level_and_strips_legacy_phrases() -> None:
    from app.services.apex_service import sanitize_radar_data

    raw = {
        "close_price": 3583.41,
        "near_misses": [
            {
                "pillar": "P03_Round50_AI",
                "direction": "buy",
                "trigger_level": 3600.0,
                "distance_usd": 16.59,
                "condition_ar": "اختراق مستوى $3600.00 النفسي مع درجة ذكاء >= 45%",
                "condition_en": "Break $3600.00 with AI >= 45%",
                "blocking_gate": "VG28",
            },
            {
                "pillar": "P15_VWAPRec_AI",
                "direction": "sell",
                "trigger_level": 3557.36,
                "distance_usd": 26.05,
                "condition_ar": "استعادة شمعة M5 لمستوى ($3557.36) VWAP مع اتجاه H4 وإجماع >= 70%",
                "condition_en": "M5 VWAP reclaim ($3557.36) with H4 trend & consensus >= 70%",
            },
        ],
    }
    cleaned = sanitize_radar_data(raw)
    nm = cleaned["near_misses"]
    assert nm[0]["trigger_price"] == 3600.0
    assert nm[0]["trigger_level"] == 3600.0
    assert "blocking_gate" not in nm[0]
    assert "درجة ذكاء" not in nm[0]["condition_ar"]
    assert "45%" not in nm[0]["condition_ar"]
    assert "AI >=" not in nm[0]["condition_en"]
    assert nm[1]["trigger_price"] == 3557.36
    assert "إجماع" not in nm[1]["condition_ar"]
    assert "70%" not in nm[1]["condition_ar"]
    assert "VWAP" in nm[1]["condition_ar"]
