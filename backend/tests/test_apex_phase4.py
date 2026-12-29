"""Phase 4 verification suite for Self-Learning Health Monitor, Champion-vs-Challenger
governance, Backtest Audit, and AI Strategy Builder (``from-text``)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import JSON, Table, Text, event
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_current_user
from app.api.openapi import build as build_openapi
from app.core.config import get_settings
from app.db.session import get_session
from app.main import app
from app.models.apex import ApexModelChallenger, ApexPillarHealth, ApexSetup
from app.models.backtest import Backtest, BacktestStatus, BacktestTrade
from app.models.candle import Timeframe
from app.models.instrument import Instrument, MarketType
from app.models.user import User, UserRole
from app.services.apex_learning import compute_pillar_health_metrics
from app.tasks import celery_app

PHASE4_TABLES: tuple[Table, ...] = (
    User.__table__,
    Instrument.__table__,
    Backtest.__table__,
    BacktestTrade.__table__,
    ApexSetup.__table__,
    ApexPillarHealth.__table__,
    ApexModelChallenger.__table__,
)


@pytest.fixture
async def phase4_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _pragmas(dbapi_conn: Any, _rec: Any) -> None:
        dbapi_conn.create_function("clock_timestamp", 0, lambda: datetime.now(UTC).isoformat())
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=OFF")
        cur.close()

    async with engine.begin() as conn:
        for orig_table in PHASE4_TABLES:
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


def test_cusum_and_bayesian_pillar_health_tiers() -> None:
    # 1. Strong winning streak -> healthy 1.0x
    healthy = compute_pillar_health_metrics(
        [1.2, -0.8, 1.5, 0.9, -0.5, 1.8, 0.7, 1.1, -0.6, 1.4], [18.0] * 10
    )
    assert healthy["status"] == "healthy"
    assert healthy["suggested_weight"] == 1.0
    assert healthy["bayesian_edge_prob"] > 0.85

    # 2. Sustained negative drift -> auto-shadow 0.0x
    broken = compute_pillar_health_metrics([-1.0] * 16 + [0.4, -1.0, -1.0, -1.0], [22.0] * 20)
    assert broken["status"] == "shadow"
    assert broken["suggested_weight"] == 0.0
    assert broken["cusum_score"] >= 4.5
    assert broken["bayesian_edge_prob"] < 0.15

    # 3. Slippage spike (> 45pt) on 14 trades -> dampened 0.5x
    slip_drift = compute_pillar_health_metrics([0.2, -0.2] * 7, [55.0] * 14)
    assert slip_drift["status"] == "dampened"
    assert slip_drift["suggested_weight"] == 0.5


def test_celery_daily_health_task_and_openapi() -> None:
    assert "apex-daily-health-monitor" in celery_app.conf.beat_schedule
    schema = build_openapi(app)
    for route in (
        "/api/v1/admin/apex/health/evaluate",
        "/api/v1/admin/apex/health/{pillar}",
        "/api/v1/admin/apex/challengers",
        "/api/v1/admin/apex/challengers/{challenger_id}/promote",
        "/api/v1/admin/apex/challengers/{challenger_id}/rollback",
        "/api/v1/backtests/{backtest_id}/audit",
        "/api/v1/custom-strategies/from-text",
    ):
        assert route in schema["paths"], f"Missing Phase 4 OpenAPI route: {route}"


@pytest.mark.asyncio
async def test_e2e_phase4_health_challengers_audit_and_ai_builder(
    phase4_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Offline deterministic mode for AI Strategy Builder (no live Gemini call)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    now = datetime.now(UTC)
    admin = _make_user("admin@p4.test", UserRole.admin)
    trader = _make_user("trader@p4.test", UserRole.trader)
    phase4_session.add_all([admin, trader])

    # Seed closed APEX trades: P03 healthy, P12 failing (auto-shadow)
    for i in range(12):
        phase4_session.add(
            ApexSetup(
                setup_id=f"p03_win_{i}",
                symbol="XAUUSD",
                pillar="P03_Round50_AI",
                direction="buy",
                state="closed",
                entry_price=3500.0,
                initial_sl=3480.0,
                current_sl=3500.0,
                sl_dist=20.0,
                realized_r=1.3 if i % 3 != 0 else -0.8,
                slippage_pts=18.0,
                closed_at=now - timedelta(hours=24 - i),
                created_at=now - timedelta(hours=25 - i),
                updated_at=now - timedelta(hours=24 - i),
            )
        )
    for i in range(16):
        phase4_session.add(
            ApexSetup(
                setup_id=f"p12_loss_{i}",
                symbol="XAUUSD",
                pillar="P12_VolSpike_AI",
                direction="sell",
                state="closed",
                entry_price=3550.0,
                initial_sl=3570.0,
                current_sl=3570.0,
                sl_dist=20.0,
                realized_r=-1.0,
                slippage_pts=25.0,
                closed_at=now - timedelta(hours=20 - i),
                created_at=now - timedelta(hours=21 - i),
                updated_at=now - timedelta(hours=20 - i),
            )
        )

    # Seed one completed XAU/USD backtest with 15 trades (small sample + fragile under 40pt stress)
    inst = Instrument(
        id=uuid.uuid4(),
        symbol="XAU/USD",
        source="fxpro",
        market=MarketType.commodity,
        base_asset="XAU",
        quote_asset="USD",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    bt = Backtest(
        id=uuid.uuid4(),
        user_id=trader.id,
        instrument_id=inst.id,
        timeframe=Timeframe.m15,
        strategy_key="ema_crossover",
        params={"fast": 20, "slow": 50},
        params_hash="abc123",
        config={"initial_capital": 10000.0},
        range_start=now - timedelta(days=90),
        range_end=now,
        status=BacktestStatus.completed,
        progress=100,
        metrics={
            "total_return_pct": 12.5,
            "max_drawdown_pct": 18.4,
            "sharpe": 1.15,
            "trades": 15,
            "win_rate_pct": 46.7,
            "profit_factor": 1.18,
        },
        created_at=now,
    )
    phase4_session.add_all([inst, bt])
    for idx in range(1, 16):
        gross = 220.0 if idx <= 3 else (35.0 if idx <= 7 else -75.0)
        fees = 5.0
        phase4_session.add(
            BacktestTrade(
                backtest_id=bt.id,
                number=idx,
                side="buy",
                entry_time=now - timedelta(days=30 - idx),
                entry_price=3500.0,
                exit_time=now - timedelta(days=29 - idx),
                exit_price=3505.0 if gross > 0 else 3495.0,
                quantity=100.0,
                gross_pnl=gross,
                fees=fees,
                net_pnl=gross - fees,
                return_pct=(gross - fees) / 100.0,
                bars_held=12,
                exit_reason="tp" if gross > 0 else "sl",
            )
        )
    await phase4_session.commit()

    active_user: dict[str, User] = {"user": admin}

    async def _override_session() -> AsyncIterator[AsyncSession]:
        yield phase4_session

    async def _override_user() -> User:
        return active_user["user"]

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_current_user] = _override_user

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            # 1) Self-Learning Pillar Health evaluation + Admin manual override
            res_eval = await client.post("/api/v1/admin/apex/health/evaluate")
            assert res_eval.status_code == 200, res_eval.text
            by_p = {r["pillar"]: r for r in res_eval.json()}
            assert by_p["P03_Round50_AI"]["status"] == "healthy"
            assert by_p["P03_Round50_AI"]["suggested_weight"] == 1.0
            assert by_p["P12_VolSpike_AI"]["status"] == "shadow"
            assert by_p["P12_VolSpike_AI"]["suggested_weight"] == 0.0

            res_ov = await client.put(
                "/api/v1/admin/apex/health/P12_VolSpike_AI",
                json={
                    "override_weight": 0.25,
                    "override_status": "dampened",
                    "notes": "Admin test",
                },
            )
            assert res_ov.status_code == 200
            assert res_ov.json()["override_weight"] == 0.25
            assert res_ov.json()["override_status"] == "dampened"

            # 2) Champion vs Challenger: register failing & passing v5.07 (2026-12-31 cutoff)
            res_fail = await client.post(
                "/api/v1/admin/apex/challengers",
                json={
                    "version_id": "v5.07.0-bad",
                    "train_cutoff_utc": "2026-12-31T23:59:59Z",
                    "wf_metrics": {"pf": 1.05, "sharpe": 1.1, "max_dd_pct": 22.0},
                    "stress_metrics": {"pf_40pt": 0.95},
                    "placebo_p": 0.20,
                },
            )
            assert res_fail.status_code == 201
            bad_id = res_fail.json()["id"]
            assert res_fail.json()["status"] == "failed_gates"

            # Promoting a failed challenger MUST be refused (409)
            assert (
                await client.post(f"/api/v1/admin/apex/challengers/{bad_id}/promote")
            ).status_code == 409

            res_pass = await client.post(
                "/api/v1/admin/apex/challengers",
                json={
                    "version_id": "v5.07.0-2027",
                    "train_cutoff_utc": "2026-12-31T23:59:59Z",
                    "wf_metrics": {
                        "pf": 1.39,
                        "sharpe": 3.55,
                        "max_dd_pct": 9.8,
                        "fold_pfs": [1.18, 1.31, 1.42, 1.36],
                    },
                    "stress_metrics": {"pf_40pt": 1.23},
                    "placebo_p": 0.006,
                    "max_parity_err": 4.2e-11,
                    "mqh_artifact_path": (
                        "models_challengers/v5.07.0-2027/apex_v5_models_v5_07_0.mqh"
                    ),
                },
            )
            assert res_pass.status_code == 201
            pass_id = res_pass.json()["id"]
            assert res_pass.json()["status"] == "passed_gates"

            # Promote -> Rollback lifecycle
            res_prom = await client.post(f"/api/v1/admin/apex/challengers/{pass_id}/promote")
            assert res_prom.status_code == 200
            assert res_prom.json()["status"] == "promoted"
            assert res_prom.json()["approved_by"] == str(admin.id)

            res_rb = await client.post(f"/api/v1/admin/apex/challengers/{pass_id}/rollback")
            assert res_rb.status_code == 200
            assert res_rb.json()["status"] == "rolled_back"

            # 3) Backtest Strategy Audit & GOLD APEX Benchmark (as trader)
            active_user["user"] = trader
            res_audit = await client.post(f"/api/v1/backtests/{bt.id}/audit")
            assert res_audit.status_code == 200, res_audit.text
            audit = res_audit.json()
            assert audit["verdict"] == "high_risk"
            assert audit["overfitting_risk_score"] >= 65
            assert audit["statistics"]["sample_size_grade"] == "insufficient"
            assert audit["statistics"]["top3_profit_share_pct"] > 50.0
            assert audit["apex_benchmark"]["profit_factor"] == 1.36
            assert audit["summary_ar"] and audit["summary_en"]

            # 4) AI Strategy Builder from Arabic & English text -> 100% valid Builder JSON
            for prompt in (
                "اشترِ عندما يتقاطع EMA 20 فوق EMA 50 ويكون RSI 14 فوق 55 مع فلتر ADX 25",
                "Buy when close crosses above Bollinger upper band and volume spikes",
                "Donchian 20 breakout with MACD confirmation",
            ):
                res_ai = await client.post(
                    "/api/v1/custom-strategies/from-text",
                    json={"prompt": prompt, "save": False},
                )
                assert res_ai.status_code == 200, res_ai.text
                sb = res_ai.json()
                assert sb["valid"] is True
                assert sb["kind"] == "builder"
                assert sb["definition"]["schema_version"] == 1
                assert sb["history"] > 0
                assert sb["explanation_ar"] and sb["explanation_en"]
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
