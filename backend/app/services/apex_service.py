"""GOLD APEX v5.06+ Backend Service.

Handles:
- Subscription & role entitlement gating (``APEX_REQUIRE_SUBSCRIPTION``)
- Idempotent ingestion of ``apex-push/1.0`` events from the Windows VPS sidecar
- Automatic lifecycle correlation between ``signal_detected`` and MT5 ``trade_opened``/``updated``
- Per-subscriber personalized Risk Fit, optimal lot, Multi-TP & Personal Telegram Bot dispatch
- WebSocket broadcast on ``apex:live``
- Overview, Open/Closed Setups, Radar, Trader DNA Profile, Risk Preview, and What-If queries
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status
from redis.asyncio import Redis
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.apex import (
    ApexEvent,
    ApexPillarHealth,
    ApexRadarSnapshot,
    ApexSetup,
    ApexTraderProfile,
)
from app.models.expert import Subscription
from app.models.notification import NotificationType, Severity
from app.models.risk import RiskProfile
from app.models.user import User, UserRole
from app.notifications import service as notif_service
from app.notifications.service import NotifyItem
from app.payments.entitlements import entitled_clause
from app.realtime import publisher
from app.realtime.topics import apex_topic
from app.schemas.apex import (
    ApexClosedSummary,
    ApexEventIn,
    ApexOverview,
    ApexPersonalPlan,
    ApexRadarRead,
    ApexRiskPreviewIn,
    ApexRiskPreviewOut,
    ApexSetupRead,
    ApexTraderProfileIn,
    ApexTraderProfileRead,
    ApexWhatIfIn,
    ApexWhatIfOut,
)
from app.services import apex_ai_client, risk_service
from app.services.apex_risk import (
    PILLAR_META,
    SYMBOL_SPECS,
    build_multi_tp_plan_dict,
    canonical_symbol,
    compute_personal_plan,
    micro_graduation_ratio,
)

logger = logging.getLogger(__name__)

OPEN_STATES = ("signalled", "open", "partial_be", "trailing")
CORRELATION_WINDOW = timedelta(minutes=10)
SIGNAL_EXPIRY_WINDOW = timedelta(minutes=15)
# An entry alert older than this is history, not something a user can still act on.
ENTRY_ALERT_MAX_AGE = timedelta(minutes=5)


def _setup_signal_ts(row: ApexSetup) -> datetime:
    ctx = row.context or {}
    raw = ctx.get("signal_ts")
    if isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw)
            return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
        except ValueError:
            pass
    ts = row.created_at
    return ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _is_stale_entry(ts: datetime, now: datetime) -> bool:
    ref = ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts
    return now - ref > ENTRY_ALERT_MAX_AGE


def _link_trade_to_signal(
    setup: ApexSetup,
    *,
    ticket: int | None,
    mt5_setup_id: str,
    entry: float,
    sl: float,
    ts: datetime,
) -> None:
    """Turn a published signal into the open MT5 trade it became, keeping signed slippage."""
    ctx = dict(setup.context or {})
    signal_entry = float(ctx.get("signal_entry_price") or setup.entry_price or 0.0)
    ctx["mt5_ticket"] = ticket
    ctx["mt5_setup_id"] = mt5_setup_id
    if signal_entry > 0:
        ctx.setdefault("signal_entry_price", signal_entry)
    setup.context = ctx
    setup.state = "open"
    if entry > 0:
        setup.entry_price = entry
    if sl > 0:
        setup.current_sl = sl
    setup.opened_at = setup.opened_at or ts
    if entry > 0 and signal_entry > 0:
        spec = SYMBOL_SPECS.get(setup.symbol, SYMBOL_SPECS["XAUUSD"])
        adverse_diff = (
            (entry - signal_entry) if setup.direction == "buy" else (signal_entry - entry)
        )
        setup.slippage_pts = round(adverse_diff / spec.point, 1)


async def _expire_stale_signals(session: AsyncSession, now: datetime | None = None) -> int:
    """Transition unmatched ``signalled`` setups older than ``SIGNAL_EXPIRY_WINDOW`` to expired."""
    ref = now or datetime.now(UTC)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=UTC)
    cutoff = ref - SIGNAL_EXPIRY_WINDOW
    signalled_rows = list(
        await session.scalars(select(ApexSetup).where(ApexSetup.state == "signalled"))
    )
    expired = 0
    for row in signalled_rows:
        ctx = row.context or {}
        if ctx.get("mt5_ticket") is not None:
            continue
        if _setup_signal_ts(row) < cutoff:
            row.state = "expired"
            row.updates = [
                *(row.updates or []),
                {"kind": "signal_expired", "ts": ref.isoformat()},
            ]
            expired += 1
    if expired:
        await session.flush()
    return expired


def _is_postgres(session: AsyncSession) -> bool:
    bind = session.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


# --- Entitlements --------------------------------------------------------------------------------


async def is_user_entitled(session: AsyncSession, user: User) -> bool:
    """Admins & experts always pass; regular users need an active ``signals_feed`` subscription
    whenever ``APEX_REQUIRE_SUBSCRIPTION=True``."""
    settings = get_settings()
    if not settings.apex_require_subscription:
        return True
    if user.role in (UserRole.admin, UserRole.expert):
        return True
    if _is_postgres(session):
        row = await session.scalar(
            select(Subscription.id)
            .where(
                Subscription.user_id == user.id,
                entitled_clause(),
                Subscription.perks["signals_feed"].as_boolean().is_(True),
            )
            .limit(1)
        )
        return row is not None
    # Dialect-neutral fallback (e.g. SQLite unit tests)
    subs = await session.scalars(
        select(Subscription).where(Subscription.user_id == user.id, entitled_clause())
    )
    return any(bool((s.perks or {}).get("signals_feed")) for s in subs)


async def entitled_user_ids(session: AsyncSession) -> list[uuid.UUID]:
    """Active users entitled to receive live personalized APEX Telegram/Push/Inbox alerts."""
    settings = get_settings()
    if not settings.apex_require_subscription:
        rows = await session.scalars(select(User.id).where(User.is_active.is_(True)))
        return list(rows)

    staff = set(
        await session.scalars(
            select(User.id).where(
                User.is_active.is_(True),
                User.role.in_((UserRole.admin, UserRole.expert)),
            )
        )
    )
    if _is_postgres(session):
        sub_rows = await session.scalars(
            select(Subscription.user_id)
            .join(User, User.id == Subscription.user_id)
            .where(
                User.is_active.is_(True),
                entitled_clause(),
                Subscription.perks["signals_feed"].as_boolean().is_(True),
            )
        )
        subs = set(sub_rows)
    else:
        rows = await session.execute(
            select(Subscription.user_id, Subscription.perks)
            .join(User, User.id == Subscription.user_id)
            .where(User.is_active.is_(True), entitled_clause())
        )
        subs = {uid for uid, perks in rows.all() if bool((perks or {}).get("signals_feed"))}
    return sorted(staff | subs)


# --- Trader Profile Helpers ----------------------------------------------------------------------


async def get_or_create_trader_profile(
    session: AsyncSession, user: User
) -> tuple[ApexTraderProfile, RiskProfile]:
    risk_row = await risk_service.get_or_create(session, user)
    prof = await session.get(ApexTraderProfile, user.id)
    if prof is not None:
        return prof, risk_row

    # Initialize defaults from existing RiskProfile if present
    sizing = (risk_row.config or {}).get("sizing") or {}
    guards = (risk_row.config or {}).get("guards") or {}
    init_risk = (
        float(sizing["risk_pct"])
        if sizing.get("mode") == "risk" and sizing.get("risk_pct")
        else 0.50
    )
    init_risk = max(0.10, min(5.0, init_risk))
    init_daily = float(guards.get("max_daily_loss_pct") or 3.0)

    if _is_postgres(session):
        stmt = (
            pg_insert(ApexTraderProfile)
            .values(
                user_id=user.id,
                risk_pct=init_risk,
                daily_loss_limit_pct=init_daily,
            )
            .on_conflict_do_nothing(index_elements=["user_id"])
        )
        await session.execute(stmt)
        await session.commit()
        prof = await session.get(ApexTraderProfile, user.id, populate_existing=True)
    else:
        prof = ApexTraderProfile(
            user_id=user.id,
            risk_pct=init_risk,
            daily_loss_limit_pct=init_daily,
        )
        session.add(prof)
        await session.commit()
        await session.refresh(prof)
    assert prof is not None
    return prof, risk_row


def serialize_trader_profile(
    prof: ApexTraderProfile, risk_row: RiskProfile
) -> ApexTraderProfileRead:
    bal = float(risk_row.account_size or risk_service.DEFAULT_ACCOUNT_SIZE)
    lev = float(risk_row.leverage if risk_row.leverage is not None else 100.0)
    return ApexTraderProfileRead(
        style=prof.style,  # type: ignore[arg-type]
        tp_preference=prof.tp_preference,  # type: ignore[arg-type]
        risk_tolerance=prof.risk_tolerance,  # type: ignore[arg-type]
        risk_pct=float(prof.risk_pct),
        daily_loss_limit_pct=float(prof.daily_loss_limit_pct),
        max_net_dir_risk_pct=float(prof.max_net_dir_risk_pct),
        max_sl_pct_accept=float(prof.max_sl_pct_accept),
        notify_mode=prof.notify_mode,  # type: ignore[arg-type]
        notify_open_updates=bool(prof.notify_open_updates),
        min_fit_score=int(prof.min_fit_score),
        preferred_pillars=list(prof.preferred_pillars or []),
        onboarding_completed=bool(prof.onboarding_completed),
        account_size=bal,
        quote_currency=risk_row.quote_currency or "USD",
        leverage=lev,
        is_micro_account=bal < 3_500.0,
        micro_graduation_pct=round(micro_graduation_ratio(bal) * 100.0, 1),
        updated_at=prof.updated_at,
    )


async def update_trader_profile(
    session: AsyncSession, user: User, data: ApexTraderProfileIn
) -> ApexTraderProfileRead:
    prof, risk_row = await get_or_create_trader_profile(session, user)
    prof.style = data.style
    prof.tp_preference = data.tp_preference
    prof.risk_tolerance = data.risk_tolerance
    prof.risk_pct = data.risk_pct
    prof.daily_loss_limit_pct = data.daily_loss_limit_pct
    prof.max_net_dir_risk_pct = data.max_net_dir_risk_pct
    prof.max_sl_pct_accept = data.max_sl_pct_accept
    prof.notify_mode = data.notify_mode
    prof.notify_open_updates = data.notify_open_updates
    prof.min_fit_score = data.min_fit_score
    prof.preferred_pillars = list(data.preferred_pillars)
    prof.onboarding_completed = data.onboarding_completed

    if data.account_size is not None:
        if data.account_size != risk_row.account_size:
            risk_row.balance_set_at = datetime.now(UTC)
        risk_row.account_size = data.account_size
    if data.leverage is not None:
        risk_row.leverage = data.leverage

    await session.commit()
    await session.refresh(prof)
    await session.refresh(risk_row)
    return serialize_trader_profile(prof, risk_row)


def _effective_health_weight(health: ApexPillarHealth | None) -> float:
    if health is None:
        return 1.0
    if health.override_status == "shadow":
        return 0.0
    if health.override_weight is not None:
        return max(0.0, float(health.override_weight))
    if health.status == "shadow":
        return 0.0
    return max(0.0, float(health.suggested_weight))


def _plan_for_setup(
    setup: ApexSetup,
    prof: ApexTraderProfile | None,
    risk_row: RiskProfile | None,
    health_weight: float = 1.0,
) -> ApexPersonalPlan:
    bal = (
        float(risk_row.account_size) if risk_row is not None else risk_service.DEFAULT_ACCOUNT_SIZE
    )
    lev = float(risk_row.leverage) if (risk_row and risk_row.leverage is not None) else 100.0
    return compute_personal_plan(
        account_size=bal,
        leverage=lev,
        style=prof.style if prof else "intraday_balanced",
        tp_preference=prof.tp_preference if prof else "balanced",
        risk_tolerance=prof.risk_tolerance if prof else "medium",
        risk_pct=float(prof.risk_pct) if prof else 0.50,
        daily_loss_limit_pct=float(prof.daily_loss_limit_pct) if prof else 3.0,
        max_net_dir_risk_pct=float(prof.max_net_dir_risk_pct) if prof else 4.5,
        max_sl_pct_accept=float(prof.max_sl_pct_accept) if prof else 1.60,
        symbol=setup.symbol,
        pillar=setup.pillar,
        direction=setup.direction,
        entry_price=float(setup.entry_price),
        sl_price=float(setup.initial_sl),
        sl_dist=float(setup.sl_dist),
        conviction_mult=float(setup.conviction_mult or 1.0),
        pillar_health_weight=health_weight,
        preferred_pillars=list(prof.preferred_pillars or []) if prof else None,
    )


def _setup_to_read(
    setup: ApexSetup,
    *,
    entitled: bool,
    personal_plan: ApexPersonalPlan | None = None,
) -> ApexSetupRead:
    meta = PILLAR_META.get(setup.pillar)
    is_open = setup.state in OPEN_STATES
    locked = is_open and not entitled

    if locked:
        return ApexSetupRead(
            setup_id=setup.setup_id,
            symbol=setup.symbol,
            pillar=setup.pillar,
            pillar_title_en=meta.title_en if meta else setup.pillar,
            pillar_title_ar=meta.title_ar if meta else setup.pillar,
            magic=setup.magic,
            direction=setup.direction,
            state=setup.state,
            locked=True,
            percentile_score=setup.percentile_score,
            conviction_mult=float(setup.conviction_mult or 1.0),
            sl_taper_applied=bool(setup.sl_taper_applied),
            opened_at=setup.opened_at,
            closed_at=setup.closed_at,
            created_at=setup.created_at,
            updated_at=setup.updated_at,
            personal_plan=None,
        )

    return ApexSetupRead(
        setup_id=setup.setup_id,
        symbol=setup.symbol,
        pillar=setup.pillar,
        pillar_title_en=meta.title_en if meta else setup.pillar,
        pillar_title_ar=meta.title_ar if meta else setup.pillar,
        magic=setup.magic,
        direction=setup.direction,
        state=setup.state,
        locked=False,
        entry_price=setup.entry_price,
        initial_sl=setup.initial_sl,
        current_sl=setup.current_sl,
        sl_dist=setup.sl_dist,
        tp_price=setup.tp_price,
        partial_tp1_price=setup.partial_tp1_price,
        multi_tp=setup.multi_tp,
        percentile_score=setup.percentile_score,
        threshold=setup.threshold,
        conviction_mult=float(setup.conviction_mult or 1.0),
        sl_taper_applied=bool(setup.sl_taper_applied),
        shap_why=setup.shap_why,
        explanation_ar=setup.explanation_ar,
        explanation_en=setup.explanation_en,
        context=dict(setup.context or {}),
        updates=list(setup.updates or []),
        realized_r=setup.realized_r,
        net_pnl_usd=setup.net_pnl_usd,
        slippage_pts=setup.slippage_pts,
        exit_price=setup.exit_price,
        exit_reason=setup.exit_reason,
        opened_at=setup.opened_at,
        closed_at=setup.closed_at,
        created_at=setup.created_at,
        updated_at=setup.updated_at,
        personal_plan=personal_plan,
    )


# --- Ingestion & Fanout --------------------------------------------------------------------------


@dataclass(frozen=True)
class IngestOutcome:
    accepted: int
    duplicates: int
    setups_upserted: int
    notifications_queued: int


async def _find_setup_for_event(
    session: AsyncSession,
    *,
    setup_id: str,
    symbol: str,
    pillar: str | None,
    direction: str | None,
    ts: datetime,
    ticket: int | None,
    correlate_recent_signal: bool = False,
) -> ApexSetup | None:
    direct = await session.get(ApexSetup, setup_id)
    if direct is not None:
        return direct

    # Look up by linked MT5 setup_id / ticket stored inside context
    recent_rows = list(
        await session.scalars(
            select(ApexSetup)
            .where(ApexSetup.symbol == symbol)
            .order_by(ApexSetup.updated_at.desc())
            .limit(40)
        )
    )
    for row in recent_rows:
        ctx = row.context or {}
        if ctx.get("mt5_setup_id") == setup_id:
            return row
        if ticket and ticket in (_as_int(ctx.get("mt5_ticket")), _as_int(ctx.get("ea_ticket"))):
            return row

    if correlate_recent_signal and pillar and direction:
        ev_ts = ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)
        for row in recent_rows:
            ctx = row.context or {}
            row_ts = _setup_signal_ts(row)
            if (
                row.state in ("signalled", "expired")
                and row.pillar == pillar
                and row.direction == direction
                and ctx.get("mt5_ticket") is None
                # A signal that names its own EA ticket belongs to that trade only
                and not (ticket and _as_int(ctx.get("ea_ticket")))
                and abs(ev_ts - row_ts) <= CORRELATION_WINDOW
            ):
                return row
    return None


async def ingest_events(
    session: AsyncSession,
    redis: Redis | None,
    events: list[ApexEventIn],
) -> IngestOutcome:
    """Idempotently store ``apex-push/1.0`` events, update setups/radar, and dispatch personalized
    notifications + WebSocket live frames."""
    if not events:
        return IngestOutcome(0, 0, 0, 0)
    ingest_now = datetime.now(UTC)

    # Deduplicate within the incoming batch (first occurrence wins)
    unique_events: list[ApexEventIn] = []
    seen_in_batch: set[str] = set()
    for ev in events:
        if ev.event_id not in seen_in_batch:
            seen_in_batch.add(ev.event_id)
            unique_events.append(ev)

    # 1. Idempotent insert into apex_events
    raw_rows = [
        {
            "event_id": ev.event_id,
            "schema": ev.schema_,
            "engine_version": ev.engine_version,
            "type": ev.type,
            "symbol": canonical_symbol(ev.symbol),
            "pillar": ev.pillar,
            "setup_id": ev.setup_id,
            "ts": ev.ts,
            "data": ev.data,
        }
        for ev in unique_events
    ]
    if _is_postgres(session):
        table = ApexEvent.__table__
        stmt = (
            pg_insert(table)
            .values(raw_rows)
            .on_conflict_do_nothing(index_elements=[table.c.event_id])
            .returning(table.c.event_id)
        )
        inserted_ids = set((await session.execute(stmt)).scalars().all())
    else:
        existing_ids = set(
            await session.scalars(
                select(ApexEvent.event_id).where(
                    ApexEvent.event_id.in_([ev.event_id for ev in unique_events])
                )
            )
        )
        inserted_ids = set()
        for r in raw_rows:
            if r["event_id"] not in existing_ids:
                session.add(ApexEvent(**r))
                inserted_ids.add(r["event_id"])
        await session.flush()

    accepted_events = [ev for ev in unique_events if ev.event_id in inserted_ids]
    duplicates = len(events) - len(accepted_events)
    if not accepted_events:
        await session.commit()
        return IngestOutcome(0, duplicates, 0, 0)

    # 2. Materialize state changes & collect notification triggers
    setups_upserted = 0
    notify_triggers: list[tuple[ApexEventIn, ApexSetup, str, dict[str, Any]]] = []
    ws_frames: list[dict[str, Any]] = []
    settings = get_settings()
    explain_langs = tuple(
        lang.strip()
        for lang in settings.apex_explain_langs.split(",")
        if lang.strip() in ("ar", "en")
    ) or ("ar", "en")

    for ev in accepted_events:
        sym = canonical_symbol(ev.symbol)
        d = ev.data or {}
        assert ev.ts is not None

        if ev.type == "radar_snapshot":
            close_px = float(d.get("close_price") or d.get("bid") or 0.0)
            session.add(
                ApexRadarSnapshot(
                    symbol=sym,
                    ts=ev.ts,
                    close_price=close_px,
                    data=d,
                )
            )
            ws_frames.append(
                {
                    "type": "apex_radar",
                    "symbol": sym,
                    "ts": ev.ts.isoformat(),
                    "close_price": close_px,
                    "near_misses_count": len(d.get("near_misses") or []),
                }
            )
            continue

        if ev.type == "heartbeat":
            ws_frames.append(
                {
                    "type": "apex_heartbeat",
                    "symbol": sym,
                    "ts": ev.ts.isoformat(),
                    "engine_version": ev.engine_version,
                    "open_positions_count": d.get("open_positions_count", 0),
                }
            )
            continue

        setup_id = ev.setup_id or ev.event_id
        pillar = ev.pillar or str(d.get("pillar") or "UNKNOWN")

        if ev.type == "signal_detected":
            entry = float(d.get("entry_price") or 0.0)
            sl = float(d.get("sl_price") or d.get("sl") or 0.0)
            sl_dist = float(d.get("sl_dist") or abs(entry - sl))
            direction = str(d.get("direction") or "buy")
            multi_tp = d.get("multi_tp") or build_multi_tp_plan_dict(
                symbol=sym,
                pillar=pillar,
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                sl_dist=sl_dist,
            )
            shap_why = d.get("shap")
            pct_score = d.get("percentile_score")
            thresh = d.get("threshold")
            expls = await apex_ai_client.explain_setup(
                symbol=sym,
                pillar=pillar,
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                sl_dist=sl_dist,
                percentile_score=float(pct_score) if pct_score is not None else None,
                threshold=float(thresh) if thresh is not None else None,
                shap_why=shap_why,
                multi_tp=multi_tp,
                langs=explain_langs,
            )
            # The trade itself can arrive just before its signal: then complete that same setup
            ea_ticket = _as_int((d.get("context") or {}).get("ea_ticket"))
            setup = await _find_setup_for_event(
                session,
                setup_id=setup_id,
                symbol=sym,
                pillar=pillar,
                direction=direction,
                ts=ev.ts,
                ticket=ea_ticket or None,
            )
            already_open = setup is not None and setup.setup_id != setup_id
            if setup is None:
                setup = ApexSetup(
                    setup_id=setup_id,
                    symbol=sym,
                    pillar=pillar,
                    magic=d.get("magic"),
                    direction=direction,
                    state="signalled",
                    entry_price=entry,
                    initial_sl=sl,
                    current_sl=sl,
                    sl_dist=sl_dist,
                    tp_price=d.get("tp_price"),
                    partial_tp1_price=d.get("partial_tp1_price"),
                    multi_tp=multi_tp,
                    percentile_score=pct_score,
                    threshold=thresh,
                    conviction_mult=float(d.get("conviction_mult") or 1.0),
                    sl_taper_applied=bool(d.get("sl_taper_applied")),
                    shap_why=shap_why,
                    explanation_ar=expls.get("ar"),
                    explanation_en=expls.get("en"),
                    context={
                        **dict(d.get("context") or {}),
                        "signal_ts": ev.ts.isoformat(),
                        "signal_entry_price": entry,
                        "score_kind": d.get(
                            "score_kind",
                            "rule" if pct_score is None else "ai_percentile",
                        ),
                    },
                    updates=[
                        {
                            "kind": "signal_detected",
                            "ts": ev.ts.isoformat(),
                            "entry_price": entry,
                            "sl": sl,
                        }
                    ],
                )
                session.add(setup)
            else:
                setup.multi_tp = multi_tp
                setup.shap_why = shap_why or setup.shap_why
                setup.explanation_ar = expls.get("ar") or setup.explanation_ar
                setup.explanation_en = expls.get("en") or setup.explanation_en
                if already_open:
                    setup.percentile_score = pct_score
                    setup.threshold = thresh
                    setup.conviction_mult = float(d.get("conviction_mult") or 1.0)
                    setup.sl_taper_applied = bool(d.get("sl_taper_applied"))
                    setup.tp_price = setup.tp_price or d.get("tp_price")
                    setup.partial_tp1_price = d.get("partial_tp1_price")
                    setup.context = {**dict(d.get("context") or {}), **(setup.context or {})}
            setups_upserted += 1
            if setup.state == "signalled" and _is_stale_entry(ev.ts, ingest_now):
                setup.state = "expired"
                setup.updates = [
                    *(setup.updates or []),
                    {"kind": "signal_expired", "ts": ingest_now.isoformat()},
                ]
            if not already_open and not _is_stale_entry(ev.ts, ingest_now):
                notify_triggers.append((ev, setup, "signal_detected", {}))
            ws_frames.append(
                {
                    "type": "apex_setup",
                    "event_kind": "signal_detected",
                    "setup_id": setup.setup_id,
                    "symbol": sym,
                    "pillar": pillar,
                    "direction": direction,
                    "state": setup.state,
                }
            )
            continue

        if ev.type == "trade_opened":
            entry = float(d.get("entry_price") or 0.0)
            sl = float(d.get("sl") or d.get("sl_price") or 0.0)
            sl_dist = float(d.get("sl_dist") or abs(entry - sl))
            direction = str(d.get("direction") or "buy")
            ticket = d.get("ticket")
            setup = await _find_setup_for_event(
                session,
                setup_id=setup_id,
                symbol=sym,
                pillar=pillar,
                direction=direction,
                ts=ev.ts,
                ticket=ticket,
                correlate_recent_signal=True,
            )
            correlated_existing = setup is not None and setup.state in ("signalled", "expired")
            if setup is None:
                multi_tp = build_multi_tp_plan_dict(
                    symbol=sym,
                    pillar=pillar,
                    direction=direction,
                    entry_price=entry,
                    sl_price=sl,
                    sl_dist=sl_dist,
                )
                expls = await apex_ai_client.explain_setup(
                    symbol=sym,
                    pillar=pillar,
                    direction=direction,
                    entry_price=entry,
                    sl_price=sl,
                    sl_dist=sl_dist,
                    percentile_score=None,
                    threshold=None,
                    shap_why=None,
                    multi_tp=multi_tp,
                    langs=explain_langs,
                )
                setup = ApexSetup(
                    setup_id=setup_id,
                    symbol=sym,
                    pillar=pillar,
                    magic=d.get("magic"),
                    direction=direction,
                    state="open",
                    entry_price=entry,
                    initial_sl=sl,
                    current_sl=sl,
                    sl_dist=sl_dist,
                    tp_price=d.get("tp") or None,
                    multi_tp=multi_tp,
                    explanation_ar=expls.get("ar"),
                    explanation_en=expls.get("en"),
                    context={"mt5_ticket": ticket, "mt5_setup_id": setup_id},
                    updates=[
                        {
                            "kind": "trade_opened",
                            "ts": ev.ts.isoformat(),
                            "ticket": ticket,
                            "entry_price": entry,
                            "sl": sl,
                        }
                    ],
                    opened_at=ev.ts,
                )
                session.add(setup)
            else:
                _link_trade_to_signal(
                    setup, ticket=ticket, mt5_setup_id=setup_id, entry=entry, sl=sl, ts=ev.ts
                )
                setup.updates = [
                    *(setup.updates or []),
                    {
                        "kind": "trade_opened",
                        "ts": ev.ts.isoformat(),
                        "ticket": ticket,
                        "entry_price": entry,
                        "sl": sl,
                    },
                ]
            setups_upserted += 1
            # Avoid duplicate Telegram burst if we already sent signal_detected seconds ago
            if not correlated_existing and not _is_stale_entry(ev.ts, ingest_now):
                notify_triggers.append((ev, setup, "trade_opened", {}))
            ws_frames.append(
                {
                    "type": "apex_setup",
                    "event_kind": "trade_opened",
                    "setup_id": setup.setup_id,
                    "symbol": sym,
                    "pillar": setup.pillar,
                    "direction": setup.direction,
                    "state": setup.state,
                }
            )
            continue

        if ev.type == "trade_updated":
            update_kind = str(d.get("update_kind") or "sl_trailed")
            ticket = d.get("ticket")
            setup = await _find_setup_for_event(
                session,
                setup_id=setup_id,
                symbol=sym,
                pillar=pillar,
                direction=d.get("direction"),
                ts=ev.ts,
                ticket=ticket,
                correlate_recent_signal=update_kind == "be_pyramid_added",
            )
            if setup is None:
                entry = float(d.get("entry_price") or d.get("current_price") or 0.0)
                sl = float(d.get("sl") or d.get("new_sl") or 0.0)
                setup = ApexSetup(
                    setup_id=setup_id,
                    symbol=sym,
                    pillar=pillar,
                    magic=d.get("magic"),
                    direction=str(d.get("direction") or "buy"),
                    state="open",
                    entry_price=entry,
                    initial_sl=sl,
                    current_sl=sl,
                    sl_dist=float(d.get("sl_dist") or abs(entry - sl) or 1.0),
                    context={"mt5_ticket": ticket, "mt5_setup_id": setup_id},
                    updates=[],
                    opened_at=ev.ts,
                )
                session.add(setup)

            elif update_kind == "be_pyramid_added" and setup.state in ("signalled", "expired"):
                _link_trade_to_signal(
                    setup,
                    ticket=ticket,
                    mt5_setup_id=setup_id,
                    entry=float(d.get("entry_price") or 0.0),
                    sl=float(d.get("sl") or 0.0),
                    ts=ev.ts,
                )

            if update_kind == "tp1_partial_closed":
                setup.state = "partial_be"
            elif update_kind == "sl_trailed":
                setup.state = "trailing"
            if d.get("new_sl") is not None:
                setup.current_sl = float(d["new_sl"])

            setup.updates = [
                *(setup.updates or []),
                {"kind": update_kind, "ts": ev.ts.isoformat(), **d},
            ]
            setups_upserted += 1
            notify_triggers.append((ev, setup, update_kind, d))
            ws_frames.append(
                {
                    "type": "apex_setup",
                    "event_kind": update_kind,
                    "setup_id": setup.setup_id,
                    "symbol": sym,
                    "pillar": setup.pillar,
                    "direction": setup.direction,
                    "state": setup.state,
                    "current_sl": setup.current_sl,
                }
            )
            continue

        if ev.type == "trade_closed":
            ticket = d.get("ticket")
            setup = await _find_setup_for_event(
                session,
                setup_id=setup_id,
                symbol=sym,
                pillar=pillar,
                direction=d.get("direction"),
                ts=ev.ts,
                ticket=ticket,
                correlate_recent_signal=False,
            )
            if setup is None:
                entry = float(d.get("entry_price") or d.get("exit_price") or 0.0)
                sl_dist = float(d.get("sl_dist") or max(entry * 0.005, 1.0))
                setup = ApexSetup(
                    setup_id=setup_id,
                    symbol=sym,
                    pillar=pillar,
                    magic=d.get("magic"),
                    direction=str(d.get("direction") or "buy"),
                    state="closed",
                    entry_price=entry,
                    initial_sl=entry - sl_dist,
                    current_sl=entry - sl_dist,
                    sl_dist=sl_dist,
                    context={"mt5_ticket": ticket, "mt5_setup_id": setup_id},
                    updates=[],
                )
                session.add(setup)

            setup.state = "closed"
            setup.exit_price = float(d.get("exit_price") or setup.entry_price)
            setup.realized_r = (
                float(d["realized_r"]) if d.get("realized_r") is not None else setup.realized_r
            )
            setup.net_pnl_usd = (
                float(d["net_pnl_usd"]) if d.get("net_pnl_usd") is not None else setup.net_pnl_usd
            )
            setup.exit_reason = str(d.get("exit_reason") or "closed")
            setup.closed_at = ev.ts
            setup.updates = [
                *(setup.updates or []),
                {
                    "kind": "trade_closed",
                    "ts": ev.ts.isoformat(),
                    "exit_price": setup.exit_price,
                    "realized_r": setup.realized_r,
                    "exit_reason": setup.exit_reason,
                },
            ]
            setups_upserted += 1
            notify_triggers.append((ev, setup, "trade_closed", d))
            ws_frames.append(
                {
                    "type": "apex_setup",
                    "event_kind": "trade_closed",
                    "setup_id": setup.setup_id,
                    "symbol": sym,
                    "pillar": setup.pillar,
                    "direction": setup.direction,
                    "state": "closed",
                    "realized_r": setup.realized_r,
                }
            )

    await session.flush()

    # 3. Personalized Notification Fanout (Personal Telegram Bot + Push + Inbox + user:{id} WS)
    prepared = notif_service.Prepared()
    if notify_triggers:
        user_ids = await entitled_user_ids(session)
        if user_ids:
            risk_rows = await risk_service.profiles_for(session, user_ids)
            trader_rows = {
                r.user_id: r
                for r in await session.scalars(
                    select(ApexTraderProfile).where(ApexTraderProfile.user_id.in_(user_ids))
                )
            }
            pillars_needed = sorted({s.pillar for _, s, _, _ in notify_triggers})
            health_rows = {
                h.pillar: h
                for h in await session.scalars(
                    select(ApexPillarHealth).where(ApexPillarHealth.pillar.in_(pillars_needed))
                )
            }

            items: list[NotifyItem] = []
            for ev, setup, event_kind, extra in notify_triggers:
                is_entry_alert = event_kind in ("signal_detected", "trade_opened")
                meta = PILLAR_META.get(setup.pillar)
                sym_spec = SYMBOL_SPECS.get(setup.symbol, SYMBOL_SPECS["XAUUSD"])
                h_weight = _effective_health_weight(health_rows.get(setup.pillar))

                for uid in user_ids:
                    t_prof = trader_rows.get(uid)
                    r_prof = risk_rows.get(uid)

                    if not is_entry_alert and t_prof is not None and not t_prof.notify_open_updates:
                        continue

                    plan = _plan_for_setup(setup, t_prof, r_prof, health_weight=h_weight)
                    if (
                        is_entry_alert
                        and t_prof is not None
                        and t_prof.notify_mode == "matched_only"
                    ):
                        if plan.fit_grade == "skip" or plan.fit_score < t_prof.min_fit_score:
                            continue

                    payload: dict[str, Any] = {
                        "event_kind": event_kind,
                        "setup_id": setup.setup_id,
                        "symbol": setup.symbol,
                        "pillar": setup.pillar,
                        "pillar_label": meta.title_en if meta else setup.pillar,
                        "direction": setup.direction,
                        "price_digits": sym_spec.digits,
                        "entry_price": setup.entry_price,
                        "sl_price": setup.initial_sl,
                        "sl_dist": setup.sl_dist,
                        "sl_taper_applied": setup.sl_taper_applied,
                        "percentile_score": setup.percentile_score,
                        "multi_tp": setup.multi_tp,
                        "explanation_ar": setup.explanation_ar,
                        "explanation_en": setup.explanation_en,
                        "personal_plan": plan.model_dump(mode="json"),
                    }
                    if not is_entry_alert:
                        payload.update(
                            {
                                "closed_pct": extra.get("closed_pct"),
                                "new_sl": extra.get("new_sl", setup.current_sl),
                                "be_protected": extra.get("be_protected"),
                                "current_price": extra.get("current_price"),
                                "locked_r": extra.get("locked_r"),
                                "exit_price": setup.exit_price,
                                "realized_r": setup.realized_r,
                                "exit_reason": setup.exit_reason,
                            }
                        )

                    sev = (
                        Severity.success
                        if event_kind == "trade_closed" and (setup.realized_r or 0.0) > 0
                        else Severity.warning
                        if is_entry_alert and plan.fit_grade == "skip"
                        else Severity.info
                    )
                    items.append(
                        NotifyItem(
                            user_id=uid,
                            type=NotificationType.apex_signal,
                            data=payload,
                            dedup_key=f"apex:{ev.event_id}",
                            severity=sev,
                        )
                    )

            if items:
                try:
                    prepared = await notif_service.prepare(session, redis, items)
                except Exception:  # noqa: BLE001 - never fail VPS event persistence on notif error
                    logger.exception("apex: prepare notifications failed for %d items", len(items))

    await _expire_stale_signals(session)
    await session.commit()

    # 4. Post-commit dispatch: Personal Telegram / Push / user:{id} WS + apex:live WS broadcast
    if prepared.notifications or prepared.send_ids:
        await notif_service.after_commit(redis, prepared)

    if ws_frames and redis is not None:
        for frame in ws_frames:
            try:
                await publisher.publish(apex_topic(), frame, redis)
            except Exception:  # noqa: BLE001
                logger.debug("apex: failed publishing frame to %s", apex_topic())

    return IngestOutcome(
        accepted=len(accepted_events),
        duplicates=duplicates,
        setups_upserted=setups_upserted,
        notifications_queued=len(prepared.notifications),
    )


# --- Queries -------------------------------------------------------------------------------------


async def _compute_closed_summary(
    session: AsyncSession,
    *,
    symbol: str | None = None,
    pillar: str | None = None,
    since: datetime | None = None,
) -> ApexClosedSummary:
    filters = [ApexSetup.state == "closed"]
    if symbol:
        filters.append(ApexSetup.symbol == canonical_symbol(symbol))
    if pillar:
        filters.append(ApexSetup.pillar == pillar)
    if since is not None:
        filters.append(ApexSetup.closed_at >= since)

    rows = list(
        await session.execute(
            select(ApexSetup.realized_r, ApexSetup.net_pnl_usd).where(and_(*filters))
        )
    )
    trades = len(rows)
    if trades == 0:
        return ApexClosedSummary(
            trades=0,
            wins=0,
            losses=0,
            win_rate_pct=0.0,
            profit_factor=None,
            total_r=0.0,
            mean_r=None,
            net_pnl_usd=0.0,
        )

    r_vals = [float(r) for r, _ in rows if r is not None]
    pnl_vals = [float(p) for _, p in rows if p is not None]
    wins = sum(1 for r in r_vals if r > 0)
    losses = sum(1 for r in r_vals if r <= 0)
    gross_pos = sum(r for r in r_vals if r > 0)
    gross_neg = abs(sum(r for r in r_vals if r < 0))
    if gross_neg > 1e-9:
        pf: float | None = round(gross_pos / gross_neg, 3)
    elif gross_pos > 0:
        pf = round(gross_pos, 3)
    else:
        pf = None
    total_r = round(sum(r_vals), 4)
    mean_r = round(total_r / len(r_vals), 4) if r_vals else None
    win_rate = round((wins / max(len(r_vals), 1)) * 100.0, 2)
    return ApexClosedSummary(
        trades=trades,
        wins=wins,
        losses=losses,
        win_rate_pct=win_rate,
        profit_factor=pf,
        total_r=total_r,
        mean_r=mean_r,
        net_pnl_usd=round(sum(pnl_vals), 2),
    )


async def get_overview(session: AsyncSession, user: User) -> ApexOverview:
    settings = get_settings()
    entitled = await is_user_entitled(session, user)
    now = datetime.now(UTC)
    if await _expire_stale_signals(session, now):
        await session.commit()

    last_hb = await session.scalar(
        select(ApexEvent.ts)
        .where(ApexEvent.type == "heartbeat")
        .order_by(ApexEvent.ts.desc())
        .limit(1)
    )
    if last_hb is not None and last_hb.tzinfo is None:
        last_hb = last_hb.replace(tzinfo=UTC)
    hb_age = max(0, int((now - last_hb).total_seconds())) if last_hb is not None else None
    hb_stale = hb_age is None or hb_age > settings.apex_heartbeat_stale_seconds

    last_event_at = await session.scalar(select(func.max(ApexEvent.received_at)))
    open_count = (
        await session.scalar(
            select(func.count()).select_from(ApexSetup).where(ApexSetup.state.in_(OPEN_STATES))
        )
        or 0
    )
    closed_summary = await _compute_closed_summary(session)
    prof = await session.get(ApexTraderProfile, user.id)

    return ApexOverview(
        enabled=settings.apex_enabled,
        active_symbols=settings.apex_active_symbol_list,
        entitled=entitled,
        subscription_required=settings.apex_require_subscription,
        heartbeat_stale=hb_stale,
        last_heartbeat_at=last_hb,
        heartbeat_age_seconds=hb_age,
        last_event_at=last_event_at,
        open_setups_count=int(open_count),
        closed_summary=closed_summary,
        onboarding_completed=bool(prof.onboarding_completed) if prof else False,
    )


async def list_open_setups(
    session: AsyncSession,
    user: User,
    *,
    symbol: str | None = None,
    pillar: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ApexSetupRead], int, bool]:
    if await _expire_stale_signals(session):
        await session.commit()
    entitled = await is_user_entitled(session, user)
    filters = [ApexSetup.state.in_(OPEN_STATES)]
    if symbol:
        filters.append(ApexSetup.symbol == canonical_symbol(symbol))
    if pillar:
        filters.append(ApexSetup.pillar == pillar)
    where = and_(*filters)

    total = int(await session.scalar(select(func.count()).select_from(ApexSetup).where(where)) or 0)
    rows = list(
        await session.scalars(
            select(ApexSetup)
            .where(where)
            .order_by(ApexSetup.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )

    prof = None
    risk_row = None
    health_map: dict[str, ApexPillarHealth] = {}
    if entitled and rows:
        prof, risk_row = await get_or_create_trader_profile(session, user)
        pillars = sorted({r.pillar for r in rows})
        health_map = {
            h.pillar: h
            for h in await session.scalars(
                select(ApexPillarHealth).where(ApexPillarHealth.pillar.in_(pillars))
            )
        }

    items = [
        _setup_to_read(
            r,
            entitled=entitled,
            personal_plan=(
                _plan_for_setup(
                    r, prof, risk_row, _effective_health_weight(health_map.get(r.pillar))
                )
                if entitled
                else None
            ),
        )
        for r in rows
    ]
    return items, total, entitled


async def list_closed_setups(
    session: AsyncSession,
    user: User,
    *,
    symbol: str | None = None,
    pillar: str | None = None,
    since: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ApexSetupRead], int, ApexClosedSummary]:
    filters = [ApexSetup.state == "closed"]
    if symbol:
        filters.append(ApexSetup.symbol == canonical_symbol(symbol))
    if pillar:
        filters.append(ApexSetup.pillar == pillar)
    if since is not None:
        filters.append(ApexSetup.closed_at >= since)
    where = and_(*filters)

    summary = await _compute_closed_summary(session, symbol=symbol, pillar=pillar, since=since)
    rows = list(
        await session.scalars(
            select(ApexSetup)
            .where(where)
            .order_by(ApexSetup.closed_at.desc(), ApexSetup.setup_id)
            .limit(limit)
            .offset(offset)
        )
    )
    # Verified closed history is always unlocked so free users can audit the real track record
    items = [_setup_to_read(r, entitled=True, personal_plan=None) for r in rows]
    return items, summary.trades, summary


async def get_setup_detail(session: AsyncSession, user: User, setup_id: str) -> ApexSetupRead:
    setup = await session.get(ApexSetup, setup_id)
    if setup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "APEX setup not found")
    entitled = await is_user_entitled(session, user)
    plan = None
    if entitled and setup.state in OPEN_STATES:
        prof, risk_row = await get_or_create_trader_profile(session, user)
        health = await session.get(ApexPillarHealth, setup.pillar)
        plan = _plan_for_setup(setup, prof, risk_row, _effective_health_weight(health))
    return _setup_to_read(setup, entitled=entitled, personal_plan=plan)


_RADAR_LEAK_RE = re.compile(
    r"(?:درجة ذكاء|ذكاء\s*\d+|ميزة|إجماع|نماذج|بوابة\s*VG|VG28|CHOP|iScore"
    r"|AI\s*>=|consensus\s*>=|\d+-feat|P\d{2}_[A-Za-z0-9_]+)",
    re.IGNORECASE,
)


def _clean_radar_text(
    raw: Any,
    *,
    lang: str,
    pillar: str,
    direction: str,
    trig: float | None,
) -> str:
    text = str(raw or "").strip()
    if text and not _RADAR_LEAK_RE.search(text):
        return text
    lvl = f"${trig:,.2f}" if trig is not None else ""
    up = direction != "sell"
    ar = lang == "ar"
    if "Round100" in pillar:
        return (
            f"مستوى نفسي رئيسي (مضاعفات 100$){f' عند {lvl}' if lvl else ''}؛ "
            "منطقة تمركز سيولة وأوامر كبرى."
            if ar
            else f"Major psychological $100 level{f' at {lvl}' if lvl else ''}; "
            "key institutional liquidity zone."
        )
    if "Round50" in pillar:
        return (
            f"اقتراب من المستوى النفسي الدائري{f' ({lvl})' if lvl else ''}؛ "
            + (
                "تجاوزه بثبات يعكس زخماً صاعداً وسيولة شرائية."
                if up
                else "كسره بثبات يعكس ضغطاً بيعياً وزخماً هابطاً."
            )
            if ar
            else f"Approaching psychological $50 level{f' ({lvl})' if lvl else ''}; "
            + (
                "sustained move above reflects bullish momentum."
                if up
                else "sustained break below reflects selling pressure."
            )
        )
    if "VWAP" in pillar:
        return (
            f"تفاعل السعر مع متوسط السعر المرجّح بالحجم VWAP{f' ({lvl})' if lvl else ''}؛ "
            "مرجع يومي لتوازن السيولة."
            if ar
            else f"Price interacting with intraday VWAP{f' ({lvl})' if lvl else ''}; "
            "key session liquidity balance level."
        )
    if "Asia" in pillar:
        return (
            f"{'قمة' if up else 'قاع'} نطاق الجلسة الآسيوية{f' ({lvl})' if lvl else ''}؛ "
            "تجاوزه خلال سيولة لندن أو نيويورك يعكس توسّعاً سعرياً."
            if ar
            else f"{'Upper' if up else 'Lower'} boundary of the Asian session range"
            f"{f' ({lvl})' if lvl else ''}; breakout during active sessions signals expansion."
        )
    return (
        f"منطقة سعرية محورية{f' عند {lvl}' if lvl else ''} يراقبها السوق حالياً."
        if ar
        else f"Key technical price zone{f' at {lvl}' if lvl else ''} monitored by the market."
    )


def sanitize_radar_data(raw_data: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize trigger_level/trigger_price and strip legacy internal AI/gate phrases."""
    data = dict(raw_data or {})
    cleaned_nm: list[dict[str, Any]] = []
    for item in data.get("near_misses") or []:
        if not isinstance(item, dict):
            continue
        nm = dict(item)
        trig_raw = nm.get("trigger_price")
        if trig_raw is None:
            trig_raw = nm.get("trigger_level")
        trig: float | None = None
        if trig_raw is not None:
            try:
                trig = float(trig_raw)
            except (TypeError, ValueError):
                trig = None
        if trig is not None:
            nm["trigger_price"] = trig
            nm["trigger_level"] = trig
        pillar = str(nm.get("pillar") or "")
        direction = str(nm.get("direction") or "buy")
        nm["condition_ar"] = _clean_radar_text(
            nm.get("condition_ar"), lang="ar", pillar=pillar, direction=direction, trig=trig
        )
        nm["condition_en"] = _clean_radar_text(
            nm.get("condition_en"), lang="en", pillar=pillar, direction=direction, trig=trig
        )
        nm.pop("blocking_gate", None)
        cleaned_nm.append(nm)
    if "near_misses" in data or cleaned_nm:
        data["near_misses"] = cleaned_nm
    return data


async def get_latest_radar(
    session: AsyncSession, user: User, *, symbol: str = "XAUUSD"
) -> ApexRadarRead:
    if not await is_user_entitled(session, user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Active signals subscription required to access live GOLD APEX Radar",
        )
    canon = canonical_symbol(symbol)
    row = await session.scalar(
        select(ApexRadarSnapshot)
        .where(ApexRadarSnapshot.symbol == canon)
        .order_by(ApexRadarSnapshot.ts.desc(), ApexRadarSnapshot.id.desc())
        .limit(1)
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No radar snapshot available for {canon}")
    return ApexRadarRead(
        symbol=row.symbol,
        ts=row.ts,
        close_price=float(row.close_price),
        data=sanitize_radar_data(row.data),
    )


async def preview_risk(
    session: AsyncSession, user: User, data: ApexRiskPreviewIn
) -> ApexRiskPreviewOut:
    prof, risk_row = await get_or_create_trader_profile(session, user)
    health = await session.get(ApexPillarHealth, data.pillar)
    bal = float(data.account_size if data.account_size is not None else risk_row.account_size)
    lev = float(
        data.leverage
        if data.leverage is not None
        else (risk_row.leverage if risk_row.leverage is not None else 100.0)
    )
    r_pct = float(data.risk_pct if data.risk_pct is not None else prof.risk_pct)
    plan = compute_personal_plan(
        account_size=bal,
        leverage=lev,
        style=prof.style,
        tp_preference=prof.tp_preference,
        risk_tolerance=prof.risk_tolerance,
        risk_pct=r_pct,
        daily_loss_limit_pct=float(prof.daily_loss_limit_pct),
        max_net_dir_risk_pct=float(prof.max_net_dir_risk_pct),
        max_sl_pct_accept=float(prof.max_sl_pct_accept),
        symbol=data.symbol,
        pillar=data.pillar,
        direction=data.direction,
        entry_price=data.entry_price,
        sl_price=data.sl_price,
        conviction_mult=data.conviction_mult,
        pillar_health_weight=_effective_health_weight(health),
        preferred_pillars=list(prof.preferred_pillars or []),
    )
    multi_tp = build_multi_tp_plan_dict(
        symbol=data.symbol,
        pillar=data.pillar,
        direction=data.direction,
        entry_price=data.entry_price,
        sl_price=data.sl_price,
    )
    return ApexRiskPreviewOut(personal_plan=plan, multi_tp=multi_tp)


async def run_what_if(session: AsyncSession, user: User, data: ApexWhatIfIn) -> ApexWhatIfOut:
    if not await is_user_entitled(session, user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Active signals subscription required to run GOLD APEX What-If simulations",
        )
    canon = canonical_symbol(data.symbol)
    row = await session.scalar(
        select(ApexRadarSnapshot)
        .where(ApexRadarSnapshot.symbol == canon)
        .order_by(ApexRadarSnapshot.ts.desc(), ApexRadarSnapshot.id.desc())
        .limit(1)
    )
    radar_data = sanitize_radar_data(row.data) if row is not None else None
    result = await apex_ai_client.simulate_what_if(
        symbol=canon,
        hypothetical_close=data.hypothetical_close,
        hypothetical_high=data.hypothetical_high,
        hypothetical_low=data.hypothetical_low,
        radar_data=radar_data,
    )
    return ApexWhatIfOut(**result)


async def list_events(
    session: AsyncSession,
    *,
    type_: str | None = None,
    symbol: str | None = None,
    setup_id: str | None = None,
    since: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ApexEvent], int]:
    filters = []
    if type_:
        filters.append(ApexEvent.type == type_)
    if symbol:
        filters.append(ApexEvent.symbol == canonical_symbol(symbol))
    if setup_id:
        filters.append(ApexEvent.setup_id == setup_id)
    if since is not None:
        filters.append(ApexEvent.ts >= since)
    where = and_(*filters) if filters else or_(ApexEvent.id.is_not(None))
    total = int(await session.scalar(select(func.count()).select_from(ApexEvent).where(where)) or 0)
    rows = list(
        await session.scalars(
            select(ApexEvent)
            .where(where)
            .order_by(ApexEvent.ts.desc(), ApexEvent.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total


async def list_pillar_health(session: AsyncSession) -> list[ApexPillarHealth]:
    rows = list(await session.scalars(select(ApexPillarHealth).order_by(ApexPillarHealth.pillar)))
    return rows
