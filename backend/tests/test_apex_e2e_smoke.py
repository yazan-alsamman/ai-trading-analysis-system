"""End-to-end cross-phase smoke test for the GOLD APEX v5.06 Platform Vertical.

Links Phases 2, 3, and 4 in a single realistic lifecycle:
1. VPS push batch (`heartbeat`, `radar_snapshot`, `signal_detected`) + duplicate idempotency.
2. Personal Risk Fit differentiation (`$1K Auto-Grad` vs `$100K Standard`) + free-user lock.
3. Bilingual AR/EN personal Telegram rendering via `notifications.templates.telegram`.
4. Near-Miss Radar + What-If simulation + contextual AI Chat suggestions.
5. Full trade lifecycle (`trade_opened` -> `trade_updated` -> `trade_closed`) + closed track record.
6. Admin Self-Learning Pillar Health evaluation (`CUSUM + Bayesian Edge + Slippage`).
7. Arabic AI Strategy Builder (`POST /api/v1/custom-strategies/from-text`).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Principal, get_current_user, get_principal
from app.core.config import get_settings
from app.db.session import get_session
from app.main import app
from app.models.api_key import ApiKey, Scope
from app.models.expert import PlanInterval, Subscription, SubscriptionStatus
from app.models.notification import NotificationType
from app.models.risk import RiskProfile
from app.models.user import User, UserRole
from app.notifications import service as notif_service
from app.notifications import templates
from app.notifications.service import NotifyItem
from tests.test_apex_phase2 import _FakeRedis, sqlite_session  # noqa: F401


@pytest.mark.asyncio
async def test_apex_cross_phase_e2e_smoke(
    sqlite_session: AsyncSession,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_SERVICE_URL", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("APEX_ENABLED", "true")
    monkeypatch.setenv("APEX_REQUIRE_SUBSCRIPTION", "true")
    monkeypatch.setenv("APEX_ACTIVE_SYMBOLS", "XAUUSD")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()

    fake_redis = _FakeRedis()
    dispatched: list[NotifyItem] = []

    async def _fake_prepare(
        session: AsyncSession, redis: Any, items: list[NotifyItem], now: Any = None
    ) -> notif_service.Prepared:
        dispatched.extend(items)
        return notif_service.Prepared(
            notifications=[
                {"id": uuid.uuid4(), "user_id": i.user_id, "type": i.type} for i in items
            ]
        )

    async def _fake_after_commit(redis: Any, prepared: notif_service.Prepared) -> None:
        return None

    monkeypatch.setattr("app.api.v1.apex.get_redis", lambda: fake_redis)
    monkeypatch.setattr(notif_service, "prepare", _fake_prepare)
    monkeypatch.setattr(notif_service, "after_commit", _fake_after_commit)

    now = datetime.now(UTC)

    def _mk_user(email: str, role: UserRole) -> User:
        return User(
            id=uuid.uuid4(),
            email=email,
            hashed_password="x",
            role=role,
            is_active=True,
            created_at=now,
        )

    admin = _mk_user("e2e-admin@apex.test", UserRole.admin)
    micro_sub = _mk_user("e2e-micro@apex.test", UserRole.trader)
    std_sub = _mk_user("e2e-std@apex.test", UserRole.trader)
    free_user = _mk_user("e2e-free@apex.test", UserRole.trader)
    sqlite_session.add_all([admin, micro_sub, std_sub, free_user])
    await sqlite_session.flush()

    for u in (micro_sub, std_sub):
        sqlite_session.add(
            Subscription(
                id=uuid.uuid4(),
                user_id=u.id,
                expert_id=admin.id,
                plan_id=uuid.uuid4(),
                status=SubscriptionStatus.active,
                price=Decimal("49.00"),
                currency="USD",
                interval=PlanInterval.month,
                perks={"signals_feed": True},
                current_period_start=now - timedelta(days=2),
                current_period_end=now + timedelta(days=28),
                created_at=now,
            )
        )
    sqlite_session.add_all(
        [
            RiskProfile(
                user_id=micro_sub.id,
                account_size=1000.0,
                quote_currency="USD",
                leverage=100.0,
                config={},
                updated_at=now,
            ),
            RiskProfile(
                user_id=std_sub.id,
                account_size=100000.0,
                quote_currency="USD",
                leverage=100.0,
                config={},
                updated_at=now,
            ),
        ]
    )
    await sqlite_session.commit()

    admin_key_row = ApiKey(
        id=uuid.uuid4(),
        user_id=admin.id,
        name="vps-e2e-apex",
        prefix="apxe2e01",
        key_hash="x" * 64,
        scopes=[Scope.apex_write.value],
        created_at=now,
    )
    active_user: dict[str, User] = {"user": admin}

    async def _override_session():
        yield sqlite_session

    async def _override_user() -> User:
        return active_user["user"]

    async def _override_principal() -> Principal:
        return Principal(user=admin, api_key=admin_key_row)

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_current_user] = _override_user
    app.dependency_overrides[get_principal] = _override_principal

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1) Save Trader DNA for $1K micro subscriber
            active_user["user"] = micro_sub
            r_prof = await client.put(
                "/api/v1/apex/trader-profile",
                json={
                    "style": "intraday_balanced",
                    "tp_preference": "conservative",
                    "risk_tolerance": "medium",
                    "risk_pct": 1.0,
                    "daily_loss_limit_pct": 5.0,
                    "max_net_dir_risk_pct": 6.0,
                    "max_sl_pct_accept": 1.5,
                    "notify_mode": "all",
                    "notify_open_updates": True,
                    "min_fit_score": 60,
                    "preferred_pillars": [],
                    "onboarding_completed": True,
                    "account_size": 1000.0,
                    "leverage": 100.0,
                },
            )
            assert r_prof.status_code == 200, r_prof.text
            assert r_prof.json()["is_micro_account"] is True

            # 2) Push heartbeat + radar + live signal from Windows VPS sidecar
            active_user["user"] = admin
            setup_id = "e2e_xau_p03_001"
            batch = {
                "events": [
                    {
                        "event_id": "e2e_hb_1",
                        "schema": "apex-push/1.0",
                        "engine_version": "5.06.0",
                        "type": "heartbeat",
                        "symbol": "XAUUSD",
                        "ts": now.isoformat(),
                        "data": {"active_symbols": ["XAUUSD"], "open_positions_count": 0},
                    },
                    {
                        "event_id": "e2e_rad_1",
                        "schema": "apex-push/1.0",
                        "engine_version": "5.06.0",
                        "type": "radar_snapshot",
                        "symbol": "XAUUSD",
                        "ts": now.isoformat(),
                        "data": {
                            "close_price": 3592.40,
                            "near_misses": [
                                {
                                    "pillar": "P03_Round50_AI",
                                    "direction": "buy",
                                    "trigger_price": 3600.0,
                                    "distance_usd": 7.60,
                                    "condition_ar": "يحتاج إغلاق فوق 3600",
                                    "condition_en": "Needs close above 3600",
                                }
                            ],
                        },
                    },
                    {
                        "event_id": "e2e_sig_1",
                        "schema": "apex-push/1.0",
                        "engine_version": "5.06.0",
                        "type": "signal_detected",
                        "symbol": "XAUUSD",
                        "pillar": "P03_Round50_AI",
                        "setup_id": setup_id,
                        "ts": now.isoformat(),
                        "data": {
                            "direction": "buy",
                            "entry_price": 3600.50,
                            "sl": 3575.50,
                            "sl_dist": 25.0,
                            "tp_price": 3663.00,
                            "percentile_score": 0.89,
                            "threshold": 0.72,
                            "shap_why": {
                                "method": "treeshap",
                                "top_positive": [
                                    {
                                        "feature": "d1_trend_z",
                                        "label_en": "Daily trend momentum",
                                        "label_ar": "زخم الاتجاه اليومي",
                                        "contribution": 0.42,
                                    }
                                ],
                                "top_negative": [],
                            },
                        },
                    },
                ]
            }
            r_push = await client.post("/api/v1/apex/events", json=batch)
            assert r_push.status_code == 200, r_push.text
            assert r_push.json()["accepted"] == 3
            assert r_push.json()["setups_upserted"] == 1
            # Entitled subscribers receive personalized Telegram notifications, free user does NOT
            notified_uids = {item.user_id for item in dispatched}
            assert micro_sub.id in notified_uids
            assert std_sub.id in notified_uids
            assert free_user.id not in notified_uids

            # 3) Idempotent duplicate rejection
            r_dup = await client.post("/api/v1/apex/events", json=batch)
            assert r_dup.status_code == 200
            assert r_dup.json()["accepted"] == 0
            assert r_dup.json()["duplicates"] == 3

            # 4) Entitlement + Personal Risk Fit across micro / standard / free tiers
            active_user["user"] = micro_sub
            open_micro = (await client.get("/api/v1/apex/setups/open")).json()
            active_user["user"] = std_sub
            open_std = (await client.get("/api/v1/apex/setups/open")).json()
            active_user["user"] = free_user
            open_free = (await client.get("/api/v1/apex/setups/open")).json()

            assert open_micro["entitled"] is True
            assert open_free["entitled"] is False
            assert open_free["items"][0]["locked"] is True
            assert open_free["items"][0]["entry_price"] is None

            lot_micro = open_micro["items"][0]["personal_plan"]["recommended_lots"]
            lot_std = open_std["items"][0]["personal_plan"]["recommended_lots"]
            assert lot_micro > 0
            assert lot_std > lot_micro

            # 5) Bilingual personal Telegram template check (exact dispatched payload!)
            micro_notif = next(i for i in dispatched if i.user_id == micro_sub.id)
            title_ar, body_ar = templates.inbox(
                NotificationType.apex_signal.value, micro_notif.data, "ar"
            )
            tg_ar = templates.telegram(title_ar, body_ar)
            assert "XAUUSD" in tg_ar
            assert "3,600.50" in tg_ar or "3600.50" in tg_ar

            # 6) Radar + What-If + AI Chat Suggestions for subscriber
            active_user["user"] = std_sub
            r_rad = await client.get("/api/v1/apex/radar?symbol=XAUUSD")
            assert r_rad.status_code == 200
            assert r_rad.json()["close_price"] == pytest.approx(3592.40)

            r_wi = await client.post(
                "/api/v1/apex/what-if",
                json={"symbol": "XAUUSD", "hypothetical_close": 3602.0},
            )
            assert r_wi.status_code == 200
            assert r_wi.json()["hypothetical_close"] == pytest.approx(3602.0)

            r_sug = await client.get("/api/v1/ai/chat/suggestions?symbol=XAUUSD&language=ar")
            assert r_sug.status_code == 200
            assert len(r_sug.json()["suggestions"]) >= 1

            # 7) Full lifecycle: open -> partial/BE update -> closed
            active_user["user"] = admin
            r_lc = await client.post(
                "/api/v1/apex/events",
                json={
                    "events": [
                        {
                            "event_id": "e2e_open_1",
                            "schema": "apex-push/1.0",
                            "type": "trade_opened",
                            "symbol": "XAUUSD",
                            "pillar": "P03_Round50_AI",
                            "setup_id": setup_id,
                            "ts": (now + timedelta(seconds=10)).isoformat(),
                            "data": {
                                "ticket": 778899,
                                "direction": "buy",
                                "entry_price": 3600.60,
                                "sl": 3575.50,
                                "sl_dist": 25.10,
                            },
                        },
                        {
                            "event_id": "e2e_upd_1",
                            "schema": "apex-push/1.0",
                            "type": "trade_updated",
                            "symbol": "XAUUSD",
                            "pillar": "P03_Round50_AI",
                            "setup_id": setup_id,
                            "ts": (now + timedelta(seconds=30)).isoformat(),
                            "data": {
                                "ticket": 778899,
                                "update_kind": "tp1_partial_closed",
                                "new_sl": 3600.60,
                            },
                        },
                        {
                            "event_id": "e2e_close_1",
                            "schema": "apex-push/1.0",
                            "type": "trade_closed",
                            "symbol": "XAUUSD",
                            "pillar": "P03_Round50_AI",
                            "setup_id": setup_id,
                            "ts": (now + timedelta(seconds=60)).isoformat(),
                            "data": {
                                "ticket": 778899,
                                "exit_price": 3650.60,
                                "exit_reason": "tp",
                                "realized_r": 2.0,
                                "net_pnl_usd": 500.0,
                                "slippage_pts": 8.0,
                            },
                        },
                    ]
                },
            )
            assert r_lc.status_code == 200, r_lc.text
            assert r_lc.json()["accepted"] == 3

            # Closed track record stays unlocked for free_user!
            active_user["user"] = free_user
            r_closed = await client.get("/api/v1/apex/setups/closed")
            assert r_closed.status_code == 200
            assert r_closed.json()["summary"]["trades"] == 1
            assert r_closed.json()["summary"]["wins"] == 1
            assert r_closed.json()["summary"]["total_r"] == pytest.approx(2.0)

            # 8) Admin Self-Learning Pillar Health evaluation
            active_user["user"] = admin
            r_health = await client.post("/api/v1/admin/apex/health/evaluate")
            assert r_health.status_code == 200, r_health.text
            assert any(row["pillar"] == "P03_Round50_AI" for row in r_health.json())

            # 9) AI Strategy Builder from Arabic prompt (preview)
            active_user["user"] = std_sub
            r_str = await client.post(
                "/api/v1/custom-strategies/from-text",
                json={"prompt": "شراء عند تقاطع RSI تحت 30 وبيع فوق 70", "save": False},
            )
            assert r_str.status_code == 200, r_str.text
            assert r_str.json()["valid"] is True
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
