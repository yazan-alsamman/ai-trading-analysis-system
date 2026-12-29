"""GOLD APEX v5.06+ live context builder for stateless ``/api/v1/ai/chat``.

Injects strictly grounded, token-efficient GOLD APEX data into the assistant's prompt context:
- Trader DNA profile + account size / leverage (always safe for the user themselves)
- Verified closed track record summary (always public to logged-in users)
- Live open setups (with TreeSHAP drivers, Multi-TP options, timeline updates, and this user's
  exact ``personal_plan``) — ONLY when ``is_user_entitled`` is True
- Latest Near-Miss Radar snapshot — ONLY when entitled
- Live What-If price simulation (explicit ``what_if_price`` or safely detected from the user's
  latest Arabic/English question) — ONLY when entitled
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.apex import ApexPillarHealth, ApexRadarSnapshot, ApexSetup, ApexTraderProfile
from app.models.risk import RiskProfile
from app.models.user import User
from app.services import apex_ai_client, apex_service, risk_service
from app.services.apex_risk import PILLAR_META, canonical_symbol, micro_graduation_ratio

RULES = (
    (Path(__file__).parents[1] / "assistant" / "prompts" / "apex_assistant_v1.md")
    .read_text(encoding="utf-8")
    .strip()
)

# Keywords indicating a hypothetical price / "what-if" question in Arabic or English
_WHAT_IF_CUE_RE = re.compile(
    r"(?i)(what\s+if|if\s+.*?(close|hit|reach|touch|break|drop|rise|go|move)|"
    r"hypothetical|scenario|at\s+\$?\d|"
    r"لو\s+|اذا\s+|إذا\s+|ماذا\s+لو|عند\s+سعر|لو\s+وصل|إذا\s+وصل|اذا\s+وصل|"
    r"أغلق\s+عند|اغلق\s+عند|كسر\s+مستوى|كسر\s+سعر|تتحقق\s+شروط)"
)
_NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_])\$?((?:\d{1,3}(?:,\d{3})+|\d{2,6})(?:\.\d{1,3})?)(?![A-Za-z0-9_%])"
)


@dataclass(frozen=True)
class ApexQuestion:
    """Optional GOLD APEX focus attached to a stateless ``POST /api/v1/ai/chat`` request."""

    setup_id: str | None = None
    symbol: str | None = None
    what_if_price: float | None = None
    include_context: bool = True


def extract_what_if_price(text: str | None, reference_close: float | None) -> float | None:
    """Extract a plausible hypothetical target price from an AR/EN chat message.

    Requires BOTH a hypothetical cue word and a numeric value within ``+/-15%`` of
    ``reference_close`` so account balances (e.g. ``$1,000``), years (``2026``), pip counts, or
    percentages are never confused with a live symbol What-If target.
    """
    if not text or reference_close is None or reference_close <= 0:
        return None
    if not _WHAT_IF_CUE_RE.search(text):
        return None
    low_bound = reference_close * 0.85
    high_bound = reference_close * 1.15
    candidates: list[float] = []
    for match in _NUMBER_RE.finditer(text):
        raw = match.group(1).replace(",", "")
        try:
            val = float(raw)
        except ValueError:
            continue
        if low_bound <= val <= high_bound:
            candidates.append(val)
    if not candidates:
        return None
    # Pick the candidate closest to the live reference price
    return min(candidates, key=lambda v: abs(v - reference_close))


def _compact_shap(shap_why: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(shap_why, dict):
        return None
    pos = [
        {
            "feature": f.get("feature"),
            "label_en": f.get("label_en"),
            "label_ar": f.get("label_ar"),
            "value": f.get("value"),
            "contribution": f.get("contribution"),
        }
        for f in (shap_why.get("top_positive") or [])[:4]
        if isinstance(f, dict)
    ]
    neg = [
        {
            "feature": f.get("feature"),
            "label_en": f.get("label_en"),
            "label_ar": f.get("label_ar"),
            "value": f.get("value"),
            "contribution": f.get("contribution"),
        }
        for f in (shap_why.get("top_negative") or [])[:3]
        if isinstance(f, dict)
    ]
    return {
        "method": shap_why.get("method"),
        "top_positive": pos,
        "top_negative": neg,
    }


def _compact_multi_tp(multi_tp: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(multi_tp, dict):
        return None
    opts = multi_tp.get("options") or {}
    out: dict[str, Any] = {"official_choice": multi_tp.get("official_choice", "balanced")}
    for name in ("conservative", "balanced", "runner"):
        o = opts.get(name)
        if isinstance(o, dict):
            out[name] = {
                "tp1_price": o.get("tp1_price"),
                "tp1_r": o.get("tp1_r"),
                "tp2_price": o.get("tp2_price"),
                "tp2_r": o.get("tp2_r"),
                "partial_close_pct": o.get("partial_close_pct"),
                "move_to_be_at_r": o.get("move_to_be_at_r"),
                "trail_offset_r": o.get("trail_offset_r"),
                "exit_by_ny": o.get("exit_by_ny"),
            }
    return out


async def build_apex_chat_context(
    session: AsyncSession,
    user: User,
    *,
    question: ApexQuestion,
    last_user_message: str | None = None,
) -> tuple[list[str], dict[str, Any] | None]:
    """Build grounded GOLD APEX context lines + compact metadata for ``/api/v1/ai/chat``."""
    settings = get_settings()
    if not settings.apex_enabled or not question.include_context:
        return [], None

    sym = canonical_symbol(question.symbol or settings.apex_active_symbol_list[0])
    entitled = await apex_service.is_user_entitled(session, user)
    # Read-only lookup (never commits inside chat.build_context's savepoint)
    prof = await session.get(ApexTraderProfile, user.id)
    risk_row = await session.get(RiskProfile, user.id)
    bal = (
        float(risk_row.account_size)
        if risk_row is not None and risk_row.account_size
        else risk_service.DEFAULT_ACCOUNT_SIZE
    )
    lev = float(risk_row.leverage) if (risk_row and risk_row.leverage is not None) else 100.0
    curr = (risk_row.quote_currency or "USD") if risk_row else "USD"
    closed_summary = await apex_service._compute_closed_summary(session, symbol=sym)

    payload: dict[str, Any] = {
        "engine": "GOLD_APEX_v5.06",
        "symbol": sym,
        "entitled": entitled,
        "subscription_required": settings.apex_require_subscription,
        "trader_profile": {
            "account_size": bal,
            "currency": curr,
            "leverage": lev,
            "style": prof.style if prof else "intraday_balanced",
            "tp_preference": prof.tp_preference if prof else "balanced",
            "risk_tolerance": prof.risk_tolerance if prof else "medium",
            "risk_pct": float(prof.risk_pct) if prof else 0.50,
            "daily_loss_limit_pct": float(prof.daily_loss_limit_pct) if prof else 3.0,
            "max_sl_pct_accept": float(prof.max_sl_pct_accept) if prof else 1.60,
            "is_micro_account": bal < 3_500.0,
            "micro_graduation_pct": round(micro_graduation_ratio(bal) * 100.0, 1),
        },
        "verified_closed_track_record": closed_summary.model_dump(mode="json"),
    }

    meta: dict[str, Any] = {
        "symbol": sym,
        "entitled": entitled,
        "open_setups_count": 0,
        "near_misses_count": 0,
        "what_if_price": None,
        "triggered_pillars": [],
        "focused_setup_id": question.setup_id,
    }

    if not entitled:
        # Strict entitlement boundary: never expose live entry/SL or radar trigger prices to LLM
        open_items, open_total, _ = await apex_service.list_open_setups(
            session, user, symbol=sym, limit=5, offset=0
        )
        meta["open_setups_count"] = open_total
        payload["live_access"] = (
            "LOCKED: user does not have an active signals_feed subscription. "
            f"There are currently {open_total} active setup(s) on {sym}, but live entry/stop/"
            "radar levels are restricted."
        )
        lines = [
            RULES,
            "GOLD APEX live context (JSON):",
            json.dumps(payload, ensure_ascii=False, default=str),
        ]
        return lines, meta

    # 1) Entitled user: fetch focused setup (if requested) + top live open setups
    setups: list[ApexSetup] = []
    if question.setup_id:
        focused = await session.get(ApexSetup, question.setup_id)
        if focused is not None:
            setups.append(focused)
    open_rows = list(
        await session.scalars(
            select(ApexSetup)
            .where(
                ApexSetup.symbol == sym,
                ApexSetup.state.in_(apex_service.OPEN_STATES),
            )
            .order_by(ApexSetup.updated_at.desc())
            .limit(5)
        )
    )
    seen_ids = {s.setup_id for s in setups}
    for row in open_rows:
        if row.setup_id not in seen_ids:
            setups.append(row)
            seen_ids.add(row.setup_id)

    health_map: dict[str, ApexPillarHealth] = {}
    if setups:
        pillars = sorted({s.pillar for s in setups})
        health_map = {
            h.pillar: h
            for h in await session.scalars(
                select(ApexPillarHealth).where(ApexPillarHealth.pillar.in_(pillars))
            )
        }

    compact_setups: list[dict[str, Any]] = []
    for s in setups[:6]:
        pmeta = PILLAR_META.get(s.pillar)
        h_wt = apex_service._effective_health_weight(health_map.get(s.pillar))
        plan = apex_service._plan_for_setup(s, prof, risk_row, health_weight=h_wt)
        compact_setups.append(
            {
                "setup_id": s.setup_id,
                "symbol": s.symbol,
                "pillar": s.pillar,
                "pillar_title_en": pmeta.title_en if pmeta else s.pillar,
                "pillar_title_ar": pmeta.title_ar if pmeta else s.pillar,
                "direction": s.direction,
                "state": s.state,
                "entry_price": s.entry_price,
                "initial_sl": s.initial_sl,
                "current_sl": s.current_sl,
                "sl_dist": s.sl_dist,
                "sl_taper_applied": s.sl_taper_applied,
                "percentile_score": s.percentile_score,
                "threshold": s.threshold,
                "conviction_mult": s.conviction_mult,
                "realized_r": s.realized_r,
                "exit_reason": s.exit_reason,
                "shap": _compact_shap(s.shap_why),
                "multi_tp": _compact_multi_tp(s.multi_tp),
                "updates": (s.updates or [])[-5:],
                "personal_plan": plan.model_dump(mode="json"),
            }
        )
    payload["active_setups"] = compact_setups
    meta["open_setups_count"] = len(open_rows)

    # 2) Latest Near-Miss Radar snapshot
    radar_row = await session.scalar(
        select(ApexRadarSnapshot)
        .where(ApexRadarSnapshot.symbol == sym)
        .order_by(ApexRadarSnapshot.ts.desc(), ApexRadarSnapshot.id.desc())
        .limit(1)
    )
    radar_data: dict[str, Any] | None = None
    ref_close: float | None = None
    if radar_row is not None:
        radar_data = dict(radar_row.data or {})
        ref_close = float(radar_row.close_price)
        near_misses = (radar_data.get("near_misses") or [])[:6]
        meta["near_misses_count"] = len(near_misses)
        payload["radar"] = {
            "ts": radar_row.ts.isoformat(),
            "close_price": ref_close,
            "near_misses": near_misses,
        }

    # 3) What-If Simulation (explicit price OR safely extracted from user's question)
    target_price = question.what_if_price
    if target_price is None:
        target_price = extract_what_if_price(last_user_message, ref_close)

    if target_price is not None and radar_data is not None:
        wi = await apex_ai_client.simulate_what_if(
            symbol=sym,
            hypothetical_close=target_price,
            hypothetical_high=None,
            hypothetical_low=None,
            radar_data=radar_data,
        )
        payload["what_if"] = wi
        meta["what_if_price"] = target_price
        meta["triggered_pillars"] = [
            str(sc.get("pillar"))
            for sc in (wi.get("scenarios") or [])
            if sc.get("would_trigger") and sc.get("pillar")
        ]

    lines = [
        RULES,
        "GOLD APEX live context (JSON):",
        json.dumps(payload, ensure_ascii=False, default=str),
    ]
    return lines, meta


async def get_chat_suggestions(
    session: AsyncSession,
    user: User,
    *,
    symbol: str = "XAUUSD",
    language: str = "ar",
) -> dict[str, Any]:
    """Return contextual clickable chat prompts based on live APEX setups & Near-Miss Radar."""
    canon = canonical_symbol(symbol)
    entitled = await apex_service.is_user_entitled(session, user)
    suggestions: list[dict[str, Any]] = []

    if entitled:
        open_rows = list(
            await session.scalars(
                select(ApexSetup)
                .where(
                    ApexSetup.symbol == canon,
                    ApexSetup.state.in_(apex_service.OPEN_STATES),
                )
                .order_by(ApexSetup.updated_at.desc())
                .limit(2)
            )
        )
        for s in open_rows:
            pmeta = PILLAR_META.get(s.pillar)
            title = (
                (pmeta.title_ar if language == "ar" else pmeta.title_en)
                if pmeta
                else s.pillar
            )
            if language == "ar":
                suggestions.append(
                    {
                        "label": f"اشرح صفقة {title} وحجم اللوت لحسابي",
                        "prompt": (
                            f"اشرح لي أسباب صفقة {title} المفتوحة حالياً على {canon}، "
                            "وما هو أفضل لوت وخيار هدف مناسب لحسابي؟"
                        ),
                        "apex_setup_id": s.setup_id,
                        "what_if_price": None,
                    }
                )
            else:
                suggestions.append(
                    {
                        "label": f"Explain {title} setup & my lot size",
                        "prompt": (
                            f"Explain the active {title} setup on {canon}, its top SHAP drivers, "
                            "and the optimal lot and Multi-TP choice for my account."
                        ),
                        "apex_setup_id": s.setup_id,
                        "what_if_price": None,
                    }
                )

        radar_row = await session.scalar(
            select(ApexRadarSnapshot)
            .where(ApexRadarSnapshot.symbol == canon)
            .order_by(ApexRadarSnapshot.ts.desc(), ApexRadarSnapshot.id.desc())
            .limit(1)
        )
        if radar_row is not None:
            near_misses = (radar_row.data or {}).get("near_misses") or []
            if near_misses:
                nm = near_misses[0]
                trig = nm.get("trigger_price")
                if trig is not None:
                    trig_f = round(float(trig), 2)
                    if language == "ar":
                        suggestions.append(
                            {
                                "label": f"ماذا لو أغلق {canon} عند {trig_f:.2f}؟",
                                "prompt": (
                                    f"لو أغلق {canon} عند {trig_f:.2f} هل ستتحقق شروط صفقة "
                                    "وما هي الركائز الأقرب للتفعيل؟"
                                ),
                                "apex_setup_id": None,
                                "what_if_price": trig_f,
                            }
                        )
                    else:
                        suggestions.append(
                            {
                                "label": f"What if {canon} closes at {trig_f:.2f}?",
                                "prompt": (
                                    f"What if {canon} closes at {trig_f:.2f}? Which APEX pillars "
                                    "would trigger and what conditions remain?"
                                ),
                                "apex_setup_id": None,
                                "what_if_price": trig_f,
                            }
                        )

    # Always include useful baseline prompts
    if language == "ar":
        suggestions.extend(
            [
                {
                    "label": "أقرب الفرص القادمة على رادار APEX",
                    "prompt": (
                        f"ما هي أقرب الفرص القادمة على رادار GOLD APEX لـ {canon} "
                        "ومتى تتحقق شروطها؟"
                    ),
                    "apex_setup_id": None,
                    "what_if_price": None,
                },
                {
                    "label": "راجع إعدادات المخاطرة وحجم اللوت لحسابي",
                    "prompt": (
                        "راجع ملف المخاطرة الخاص بي وهل حسابي ضمن وضع الحماية 1K "
                        "وما هي حدود الستوب المناسبة لي؟"
                    ),
                    "apex_setup_id": None,
                    "what_if_price": None,
                },
            ]
        )
    else:
        suggestions.extend(
            [
                {
                    "label": "Closest upcoming APEX Radar opportunities",
                    "prompt": (
                        f"What are the closest upcoming GOLD APEX Radar setups on {canon} "
                        "and what conditions remain?"
                    ),
                    "apex_setup_id": None,
                    "what_if_price": None,
                },
                {
                    "label": "Review my personal risk profile & sizing",
                    "prompt": (
                        "Review my personal APEX risk profile, account tier, "
                        "and stop-width tolerance."
                    ),
                    "apex_setup_id": None,
                    "what_if_price": None,
                },
            ]
        )

    return {
        "symbol": canon,
        "language": language,
        "entitled": entitled,
        "suggestions": suggestions[:5],
    }
