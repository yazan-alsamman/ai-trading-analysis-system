"""Backend regression tests for PR #168 / Phase-0 review findings.

Covers:
1. Bug #6: Bidirectional signal <-> MT5 correlation + 15m auto-expiry of unmatched signals
2. Bug #7: Signed adverse slippage computation (buy & sell) preserved before entry overwrite
3. Calibrated CUSUM Monte Carlo: < 5% false-positive Shadow rate on a healthy +0.15R 2R/1R pillar
4. Pure-rule template rendering (no fake AI % when percentile_score is None)
5. Challenger promote/rollback genuinely invokes ``apex_ai_client.reload_models``
"""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import JSON, Table, Text, event, select
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.models.apex import (
    ApexEvent,
    ApexModelChallenger,
    ApexPillarHealth,
    ApexRadarSnapshot,
    ApexSetup,
    ApexTraderProfile,
)
from app.models.expert import Subscription
from app.models.notification import (
    Notification,
    NotificationDelivery,
    NotificationPreference,
    TelegramLink,
    UserDevice,
)
from app.models.risk import RiskProfile
from app.models.user import User, UserRole
from app.notifications import service as notif_service
from app.notifications import templates
from app.schemas.apex import ApexEventIn
from app.services import apex_ai_client, apex_learning, apex_service
from app.services.apex_learning import compute_pillar_health_metrics

REVIEW_TABLES: tuple[Table, ...] = (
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


class _DummyRedis:
    async def publish(self, channel: str, payload: str) -> int:
        return 1


@pytest.fixture
async def review_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _pragmas(dbapi_conn: Any, _rec: Any) -> None:
        dbapi_conn.create_function("clock_timestamp", 0, lambda: datetime.now(UTC).isoformat())
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=OFF")
        cur.close()

    async with engine.begin() as conn:
        for orig_table in REVIEW_TABLES:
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


@pytest.mark.asyncio
async def test_signed_slippage_and_bidirectional_correlation_and_expiry(
    review_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug #6 & #7: real signed slippage (buy & sell), reverse-order correlation, and 15m expiry."""
    monkeypatch.setenv("AI_SERVICE_URL", "")
    get_settings.cache_clear()

    async def _noop_prepare(*_a: Any, **_kw: Any) -> notif_service.Prepared:
        return notif_service.Prepared(notifications=[])

    async def _noop_after(*_a: Any, **_kw: Any) -> None:
        return None

    monkeypatch.setattr(notif_service, "prepare", _noop_prepare)
    monkeypatch.setattr(notif_service, "after_commit", _noop_after)

    now = datetime.now(UTC)
    redis = _DummyRedis()

    # 1) BUY signal at 3550.00 -> MT5 fills at 3550.35 -> +35.0pt adverse slippage (NOT 0.0!)
    buy_sig = ApexEventIn(
        event_id="rev_buy_sig",
        type="signal_detected",
        symbol="XAUUSD",
        pillar="P03_Round50_AI",
        setup_id="apx_buy_slip",
        ts_utc=int(now.timestamp()),
        data={
            "direction": "buy",
            "entry_price": 3550.00,
            "sl_price": 3530.00,
            "sl_dist": 20.00,
            "percentile_score": 0.85,
            "threshold": 0.60,
        },
    )
    buy_open = ApexEventIn(
        event_id="rev_buy_open",
        type="trade_opened",
        symbol="XAUUSD",
        pillar="P03_Round50_AI",
        setup_id="mt5_80001",
        ts_utc=int((now + timedelta(seconds=10)).timestamp()),
        data={
            "ticket": 80001,
            "direction": "buy",
            "entry_price": 3550.35,
            "sl": 3530.00,
            "sl_dist": 20.35,
        },
    )
    await apex_service.ingest_events(review_session, redis, [buy_sig, buy_open])
    row_buy = await review_session.get(ApexSetup, "apx_buy_slip")
    assert row_buy is not None
    assert row_buy.state == "open"
    assert row_buy.entry_price == pytest.approx(3550.35)
    assert row_buy.slippage_pts == pytest.approx(35.0, abs=0.01)

    # 2) SELL signal at 3550.00 -> MT5 fills at 3549.60 (40pt worse for a sell!) -> +40.0pt
    #    Also test reverse-order timestamp (trade_opened 30s earlier than signal_ts!)
    sell_sig = ApexEventIn(
        event_id="rev_sell_sig",
        type="signal_detected",
        symbol="XAUUSD",
        pillar="P05_StructLvl",
        setup_id="apx_sell_slip",
        ts_utc=int((now + timedelta(minutes=1)).timestamp()),
        data={
            "direction": "sell",
            "entry_price": 3550.00,
            "sl_price": 3570.00,
            "sl_dist": 20.00,
            "percentile_score": 0.88,
            "threshold": 0.80,
        },
    )
    sell_open = ApexEventIn(
        event_id="rev_sell_open",
        type="trade_opened",
        symbol="XAUUSD",
        pillar="P05_StructLvl",
        setup_id="mt5_80002",
        ts_utc=int((now + timedelta(seconds=30)).timestamp()),  # 30s before signal_ts!
        data={
            "ticket": 80002,
            "direction": "sell",
            "entry_price": 3549.60,
            "sl": 3570.00,
            "sl_dist": 20.40,
        },
    )
    await apex_service.ingest_events(review_session, redis, [sell_sig, sell_open])
    row_sell = await review_session.get(ApexSetup, "apx_sell_slip")
    assert row_sell is not None
    assert row_sell.state == "open"
    assert row_sell.slippage_pts == pytest.approx(40.0, abs=0.01)
    # Must NOT have created a duplicate mt5_80002 row!
    assert await review_session.get(ApexSetup, "mt5_80002") is None

    # 3) Stale unmatched signalled setup (> 15m old) MUST auto-expire and leave open list
    old_ts = now - timedelta(minutes=25)
    stale = ApexSetup(
        setup_id="apx_stale_001",
        symbol="XAUUSD",
        pillar="P17_Turtle20d",
        direction="buy",
        state="signalled",
        entry_price=3600.0,
        initial_sl=3580.0,
        current_sl=3580.0,
        sl_dist=20.0,
        created_at=old_ts,
        updated_at=old_ts,
    )
    admin = User(
        id=uuid.uuid4(),
        email="admin@expiry.test",
        full_name="admin",
        hashed_password="x",
        role=UserRole.admin,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    review_session.add_all([stale, admin])
    await review_session.commit()

    open_items, _total, entitled = await apex_service.list_open_setups(review_session, admin)
    assert entitled is True
    open_ids = {s.setup_id for s in open_items}
    assert "apx_stale_001" not in open_ids
    await review_session.refresh(stale)
    assert stale.state == "expired"


def test_cusum_healthy_2r_1r_pillar_false_positive_below_5_percent() -> None:
    """Monte Carlo verification: healthy +0.15R (2R/1R) pillar triggers Shadow < 5% of the time."""
    rng = random.Random(2026)
    p_win = (0.15 + 1.0) / 3.0  # E[R] = p*2 - (1-p)*1 = +0.15R
    n_trials = 500
    shadow_hits = 0
    for _ in range(n_trials):
        draws = [2.0 if rng.random() < p_win else -1.0 for _ in range(60)]
        res = compute_pillar_health_metrics(draws, [20.0] * 60)
        if res["status"] == "shadow":
            shadow_hits += 1
    fp_rate = shadow_hits / n_trials
    assert fp_rate < 0.05, f"Healthy pillar false-positive Shadow rate too high: {fp_rate:.1%}"

    # Meanwhile, a genuinely broken pillar (-0.75R expectancy over 25 trades) MUST trigger Shadow
    broken = compute_pillar_health_metrics([-1.0] * 22 + [1.0] * 3, [20.0] * 25)
    assert broken["status"] == "shadow"
    assert broken["suggested_weight"] == 0.0


def test_pure_rule_telegram_and_fallback_hide_fake_ai_score() -> None:
    """Pure-rule pillars (percentile_score=None) display Pure Rule instead of 'AI n/a%'."""
    data = {
        "event_kind": "signal_detected",
        "setup_id": "apx_rule_p17",
        "symbol": "XAUUSD",
        "pillar": "P17_Turtle20d",
        "pillar_label": "20-Day Sovereign Turtle",
        "direction": "buy",
        "price_digits": 2,
        "entry_price": 3650.0,
        "sl_price": 3625.0,
        "sl_dist": 25.0,
        "percentile_score": None,
        "personal_plan": {
            "fit_score": 88,
            "fit_grade": "excellent",
            "recommended_lots": 0.05,
            "effective_risk_usd": 125.0,
            "effective_risk_pct": 0.50,
            "sl_pct_price": 0.68,
            "recommended_tp_choice": "balanced",
        },
    }
    _, body_en = templates.inbox("apex_signal", data, "en")
    _, body_ar = templates.inbox("apex_signal", data, "ar")
    assert "Pure Rule" in body_en and "n/a%" not in body_en
    assert "قاعدة نقية" in body_ar and "n/a%" not in body_ar


@pytest.mark.asyncio
async def test_promote_and_rollback_invoke_runtime_model_reload(
    review_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Promoting/rolling back a challenger must actually call ai-service /v1/apex/models/reload."""
    reload_calls: list[str | None] = []

    async def _fake_reload(models_dir: str | None = None) -> dict[str, Any]:
        reload_calls.append(models_dir)
        return {"status": "ok", "version": "v5.07.0" if models_dir else "5.06.0"}

    monkeypatch.setattr(apex_ai_client, "reload_models", _fake_reload)

    now = datetime.now(UTC)
    admin = User(
        id=uuid.uuid4(),
        email="admin@reload.test",
        full_name="admin",
        hashed_password="x",
        role=UserRole.admin,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    review_session.add(admin)
    await review_session.commit()

    ch = await apex_learning.register_challenger(
        review_session,
        version_id="v5.07.0-live",
        train_cutoff_utc=datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC),
        wf_metrics={"pf": 1.38, "sharpe": 2.9, "max_dd_pct": 9.0, "fold_pfs": [1.2, 1.3]},
        stress_metrics={"pf_40pt": 1.24},
        placebo_p=0.01,
        max_parity_err=1e-12,
        models_dir_path="/models/v5.07.0-live",
    )
    promoted = await apex_learning.promote_challenger(review_session, admin, ch.id)
    assert reload_calls == ["/models/v5.07.0-live"]
    assert promoted.wf_metrics.get("runtime_reloaded") is True
    assert promoted.wf_metrics.get("active_runtime_version") == "v5.07.0"

    rolled = await apex_learning.rollback_challenger(review_session, admin, ch.id)
    assert reload_calls == ["/models/v5.07.0-live", None]
    assert rolled.wf_metrics.get("rolled_back_to_version") == "5.06.0"


def _ev(eid: str, kind: str, setup_id: str, ts: datetime, **data: Any) -> ApexEventIn:
    return ApexEventIn(
        event_id=eid,
        type=kind,
        symbol="XAUUSD",
        pillar="P03_Round50_AI",
        setup_id=setup_id,
        ts_utc=int(ts.timestamp()),
        data={"direction": "buy", "entry_price": 4400.0, "sl": 4390.0, "sl_dist": 10.0, **data},
    )


@pytest.fixture
async def alerts(review_session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """One entitled user; returns the event kinds that produced a user alert."""
    monkeypatch.setenv("AI_SERVICE_URL", "")
    get_settings.cache_clear()
    review_session.add(
        User(
            id=uuid.uuid4(),
            email="alerts@apex.test",
            full_name="alerts",
            hashed_password="x",
            role=UserRole.admin,
            is_active=True,
        )
    )
    await review_session.flush()
    sent: list[str] = []

    async def _prepare(_s: Any, _r: Any, items: Any) -> notif_service.Prepared:
        sent.extend(i.data["event_kind"] for i in items)
        return notif_service.Prepared(notifications=[])

    monkeypatch.setattr(notif_service, "prepare", _prepare)
    return sent


@pytest.mark.asyncio
async def test_old_entry_events_are_stored_but_not_alerted(
    review_session: AsyncSession, alerts: list[str]
) -> None:
    now = datetime.now(UTC)
    s, r = review_session, _DummyRedis()
    await apex_service.ingest_events(
        s,
        r,
        [
            _ev("stale_sig_1", "signal_detected", "old", now - timedelta(minutes=6)),
            _ev("fresh_sig_1", "signal_detected", "new", now - timedelta(minutes=1)),
        ],
    )
    old, new = await s.get(ApexSetup, "old"), await s.get(ApexSetup, "new")
    assert old is not None and old.state == "expired"
    assert new is not None and new.state == "signalled"
    assert alerts == ["signal_detected"]

    # An old open is recorded silently, but its close is still reported
    await apex_service.ingest_events(
        s,
        r,
        [_ev("stale_open_1", "trade_opened", "mt5_1", now - timedelta(hours=2), ticket=1)],
    )
    assert alerts == ["signal_detected"]
    await apex_service.ingest_events(
        s, r, [_ev("late_close_1", "trade_closed", "mt5_1", now, ticket=1, realized_r=1.0)]
    )
    assert alerts == ["signal_detected", "trade_closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("trade_kind", ["trade_opened", "trade_updated"])
@pytest.mark.parametrize("signal_first", [True, False])
async def test_ea_ticket_links_signal_and_trade_into_one_setup(
    review_session: AsyncSession, alerts: list[str], trade_kind: str, signal_first: bool
) -> None:
    """Plain and pyramid trades end as ONE open setup, whichever event arrives first."""
    now = datetime.now(UTC)
    s, r = review_session, _DummyRedis()
    signal = _ev(
        "tick_signal", "signal_detected", "triad2_7", now, percentile_score=0.9,
        context={"ea_ticket": 7},
    )  # fmt: skip
    trade = _ev(
        "tick_trade", trade_kind, "mt5_7", now, ticket=7, entry_price=4400.2,
        update_kind="be_pyramid_added" if trade_kind == "trade_updated" else "opened",
    )  # fmt: skip
    for ev in (signal, trade) if signal_first else (trade, signal):
        await apex_service.ingest_events(s, r, [ev])
    await apex_service._expire_stale_signals(s, now + timedelta(minutes=20))

    rows = list(await s.scalars(select(ApexSetup)))
    assert len(rows) == 1
    assert rows[0].state == "open"
    assert rows[0].context["mt5_ticket"] == 7
    assert rows[0].percentile_score == pytest.approx(0.9)
    assert rows[0].entry_price == pytest.approx(4400.2)
    if signal_first:
        assert rows[0].slippage_pts == pytest.approx(20.0, abs=0.01)
    assert len([a for a in alerts if a in ("signal_detected", "trade_opened")]) <= 1


@pytest.mark.asyncio
async def test_signal_with_its_own_ticket_is_not_taken_by_another_trade(
    review_session: AsyncSession, alerts: list[str]
) -> None:
    now = datetime.now(UTC)
    s, r = review_session, _DummyRedis()
    await apex_service.ingest_events(
        s,
        r,
        [
            _ev("own_signal_7", "signal_detected", "sig7", now, context={"ea_ticket": 7}),
            _ev("other_open_8", "trade_opened", "mt5_8", now, ticket=8),
        ],
    )
    sig, other = await s.get(ApexSetup, "sig7"), await s.get(ApexSetup, "mt5_8")
    assert sig is not None and sig.state == "signalled"
    assert other is not None and other.state == "open"
