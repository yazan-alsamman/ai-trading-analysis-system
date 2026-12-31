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


_INTERNAL_JARGON_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:P\d{2}[A-Za-z0-9_]*|VG28|CHOP|iScore|RP25|LightGBM|Huber|TreeSHAP)\b"
    r"|\b(?:22|36|44)f\b"
    r"|(?:مع\s+)?(?:ذكاء|نموذج|درجة\s+ذكاء|إجماع(?:\s+\d+\s+نماذج)?)\s*(?:44\s*ميزة\s*)?(?:بنسبة\s*)?(?:>=|>|≥)?\s*\d+%?"
    r"|(?:وبوابة|بوابة|وفلتر)\s*(?:VG28|CHOP|التذبذب)"
    r"|(?:44|36|22)\s*ميزة"
    r"|\+\s*(?:AI|Dual-AI|44f\s+AI|44f\s+Huber\s+AI|44f\s+CONS|3-Head\s+Consensus)\s*(?:>=|>)\s*\d+%"
    r"|\+\s*(?:VG28|CHOP)"
    r")"
)

# Clean, objective market-structure zone titles (zero internal pillar codes or model jargon)
_MARKET_ZONE_TITLES: dict[str, tuple[str, str]] = {
    "P01_GlobalMacro": ("Global Macro Momentum Zone", "منطقة زخم السوق العالمي"),
    "P02_InstBO_L": ("Bullish Liquidity Breakout", "منطقة اختراق سيولة صاعد"),
    "P03_Round50_AI": ("$50 Psychological Round Level", "المستوى النفسي الدائري (مضاعفات 50$)"),
    "P04_MACD_MetaAI": ("Short-Term Momentum Zone", "منطقة استمرار الزخم قصير المدى"),
    "P05_StructLvl": ("Previous Day High / Low", "قمة أو قاع اليوم السابق"),
    "P06_Ext10d_Trail": ("10-Day Structural Extreme", "قمة أو قاع نطاق 10 أيام"),
    "P07_AsiaSGE_AI": ("Asian Session Liquidity Flow", "منطقة سيولة الجلسة الآسيوية"),
    "P08_DipH4_AI": ("Trend Pullback Zone", "منطقة تصحيح ضمن الاتجاه العام"),
    "P09_Swarm_AI": ("Multi-Factor Momentum Alignment", "منطقة توافق الزخم السعري"),
    "P10_Round100_AI": ("$100 Major Psychological Level", "المستوى النفسي الرئيسي (مضاعفات 100$)"),
    "P11_NarrowAsia_AI": ("Asian Session Range Boundary", "حدود نطاق الجلسة الآسيوية"),
    "P12_VolSpike_AI": ("Volatility Expansion Breakout", "منطقة توسّع التقلب السعري"),
    "P14_H1Keltner_AI": ("Hourly Volatility Channel Breakout", "حدود قناة التذبذب الساعية"),
    "P15_VWAPRec_AI": ("Intraday VWAP Fair-Value Level", "متوسط السعر المرجّح بالحجم (VWAP)"),
    "P16_Turtle5d_AI": ("5-Day Range Breakout Level", "قمة أو قاع نطاق 5 أيام"),
    "P17_Turtle20d": ("20-Day Multi-Week Range Level", "قمة أو قاع نطاق 20 يوماً"),
    "P19_H1Squeeze": ("Post-Compression Breakout Zone", "منطقة انفجار سعري بعد انضغاط التقلب"),
    "USDJPY_NarrowAsia": ("Asian Session Range Boundary", "حدود نطاق الجلسة الآسيوية"),
    "FX_USDJPY_NarrowAsia": ("Asian Session Range Boundary", "حدود نطاق الجلسة الآسيوية"),
    "GERMANY40_Turtle20d": ("20-Day Range Breakout Level", "قمة أو قاع نطاق 20 يوماً"),
    "WTI_Turtle20d": ("20-Day Range Breakout Level", "قمة أو قاع نطاق 20 يوماً"),
    "JAPAN225_Turtle20d": ("20-Day Range Breakout Level", "قمة أو قاع نطاق 20 يوماً"),
}


def _zone_titles(pillar: str | None) -> tuple[str, str]:
    key = str(pillar or "")
    if key in _MARKET_ZONE_TITLES:
        return _MARKET_ZONE_TITLES[key]
    pmeta = PILLAR_META.get(key)
    if pmeta is not None:
        return (
            re.sub(r"\s*\b(?:Meta-)?AI\b", "", pmeta.title_en).strip(),
            re.sub(r"\s*(?:ميتا\s*)?(?:بالذكاء|AI)", "", pmeta.title_ar).strip(),
        )
    return ("Key Price Zone", "منطقة سعرية محورية")


def _clean_market_note(text: str | None, fallback: str) -> str:
    if not text:
        return fallback
    cleaned = _INTERNAL_JARGON_RE.sub("", str(text))
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" +،,.-؛:")
    return cleaned or fallback


def _compact_market_factors(shap_why: dict[str, Any] | None) -> dict[str, Any] | None:
    """Expose human-readable market factors without raw internal feature names or weights."""
    if not isinstance(shap_why, dict):
        return None
    supporting = [
        {
            "label_en": f.get("label_en"),
            "label_ar": f.get("label_ar"),
        }
        for f in (shap_why.get("top_positive") or [])[:4]
        if isinstance(f, dict) and (f.get("label_en") or f.get("label_ar"))
    ]
    caution = [
        {
            "label_en": f.get("label_en"),
            "label_ar": f.get("label_ar"),
        }
        for f in (shap_why.get("top_negative") or [])[:3]
        if isinstance(f, dict) and (f.get("label_en") or f.get("label_ar"))
    ]
    return {
        "supporting": supporting,
        "caution": caution,
    }


def _sanitize_near_miss(nm: dict[str, Any]) -> dict[str, Any]:
    title_en, title_ar = _zone_titles(nm.get("pillar"))
    level = nm.get("trigger_price")
    if level is None:
        level = nm.get("trigger_level")
    return {
        "zone_title_en": title_en,
        "zone_title_ar": title_ar,
        "direction": nm.get("direction"),
        "key_level": level,
        "distance_usd": nm.get("distance_usd"),
        "distance_atr": nm.get("distance_atr"),
        "proximity_pct": nm.get("pct_ready"),
        "market_conditions_favorable": nm.get("gates_ok", True),
        "market_note_en": _clean_market_note(nm.get("condition_en"), title_en),
        "market_note_ar": _clean_market_note(nm.get("condition_ar"), title_ar),
    }


def _sanitize_what_if(wi: dict[str, Any]) -> dict[str, Any]:
    clean_scenarios: list[dict[str, Any]] = []
    for sc in (wi.get("scenarios") or [])[:6]:
        if not isinstance(sc, dict):
            continue
        title_en, title_ar = _zone_titles(sc.get("pillar"))
        level = sc.get("trigger_price")
        if level is None:
            level = sc.get("trigger_level")
        clean_scenarios.append(
            {
                "zone_title_en": title_en,
                "zone_title_ar": title_ar,
                "direction": sc.get("direction"),
                "key_level": level,
                "distance_usd": sc.get("distance_usd"),
                "level_crossed": bool(sc.get("would_trigger")),
                "market_note_en": _clean_market_note(
                    sc.get("note_en") or sc.get("condition_en"), title_en
                ),
                "market_note_ar": _clean_market_note(
                    sc.get("note_ar") or sc.get("condition_ar"), title_ar
                ),
            }
        )
    return {
        "symbol": wi.get("symbol"),
        "hypothetical_close": wi.get("hypothetical_close"),
        "reference_close": wi.get("reference_close"),
        "delta_usd": wi.get("delta_usd"),
        "levels_evaluated": clean_scenarios,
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
        title_en, title_ar = _zone_titles(s.pillar)
        h_wt = apex_service._effective_health_weight(health_map.get(s.pillar))
        plan = apex_service._plan_for_setup(s, prof, risk_row, health_weight=h_wt)
        compact_setups.append(
            {
                "symbol": s.symbol,
                "zone_title_en": title_en,
                "zone_title_ar": title_ar,
                "direction": s.direction,
                "state": s.state,
                "entry_price": s.entry_price,
                "initial_sl": s.initial_sl,
                "current_sl": s.current_sl,
                "sl_dist": s.sl_dist,
                "wide_stop_adjusted": bool(s.sl_taper_applied),
                "realized_r": s.realized_r,
                "exit_reason": s.exit_reason,
                "market_factors": _compact_market_factors(s.shap_why),
                "multi_tp": _compact_multi_tp(s.multi_tp),
                "updates": (s.updates or [])[-5:],
                "personal_plan": plan.model_dump(mode="json"),
            }
        )
    payload["active_setups"] = compact_setups
    meta["open_setups_count"] = len(open_rows)

    # 2) Latest Near-Miss Radar snapshot (sanitized into objective market levels)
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
        near_misses = [
            _sanitize_near_miss(nm)
            for nm in (radar_data.get("near_misses") or [])[:6]
            if isinstance(nm, dict)
        ]
        meta["near_misses_count"] = len(near_misses)
        payload["nearby_key_levels"] = {
            "ts": radar_row.ts.isoformat(),
            "current_price": ref_close,
            "daily_atr_usd": radar_data.get("datr"),
            "hourly_atr_usd": radar_data.get("h1_atr24"),
            "vwap": radar_data.get("vwap"),
            "levels": near_misses,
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
        payload["what_if"] = _sanitize_what_if(wi)
        meta["what_if_price"] = target_price
        meta["triggered_pillars"] = [
            str(sc.get("pillar"))
            for sc in (wi.get("scenarios") or [])
            if sc.get("would_trigger") and sc.get("pillar")
        ]

    lines = [
        RULES,
        "Live market & risk context (JSON):",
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
            title_en, title_ar = _zone_titles(s.pillar)
            title = title_ar if language == "ar" else title_en
            if language == "ar":
                suggestions.append(
                    {
                        "label": f"حلّل الصفقة المفتوحة ({title}) وحجم اللوت لحسابي",
                        "prompt": (
                            f"حلّل لي الوضع الفني لصفقة {canon} المفتوحة حالياً عند {title}، "
                            "وما هو حجم اللوت وخطة الأهداف الأنسب لحسابي؟"
                        ),
                        "apex_setup_id": s.setup_id,
                        "what_if_price": None,
                    }
                )
            else:
                suggestions.append(
                    {
                        "label": f"Analyze {title} setup & my lot size",
                        "prompt": (
                            f"Analyze the market context of the active {canon} setup around "
                            f"{title}, and the optimal lot and target plan for my account."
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
                if trig is None:
                    trig = nm.get("trigger_level")
                if trig is not None:
                    trig_f = round(float(trig), 2)
                    if language == "ar":
                        suggestions.append(
                            {
                                "label": f"ماذا لو وصل {canon} إلى {trig_f:.2f}؟",
                                "prompt": (
                                    f"لو وصل {canon} إلى مستوى {trig_f:.2f}، ما أهمية هذه المنطقة "
                                    "السعرية فنياً وما السيناريوهات المحتملة حولها؟"
                                ),
                                "apex_setup_id": None,
                                "what_if_price": trig_f,
                            }
                        )
                    else:
                        suggestions.append(
                            {
                                "label": f"What if {canon} reaches {trig_f:.2f}?",
                                "prompt": (
                                    f"If {canon} reaches {trig_f:.2f}, why does this price zone "
                                    "matter technically and what scenarios should traders watch?"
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
                    "label": f"أهم المستويات السعرية القريبة على {canon}",
                    "prompt": (
                        f"ما هي أهم المستويات والمناطق السعرية القريبة على {canon} الآن "
                        "ولماذا تهم من ناحية حركة السعر والسيولة؟"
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
                    "label": f"Key nearby price levels on {canon}",
                    "prompt": (
                        f"What are the most important nearby price levels on {canon} right now "
                        "and why do they matter from a market-structure perspective?"
                    ),
                    "apex_setup_id": None,
                    "what_if_price": None,
                },
                {
                    "label": "Review my personal risk profile & sizing",
                    "prompt": (
                        "Review my personal risk profile, account tier, and stop-width tolerance."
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
