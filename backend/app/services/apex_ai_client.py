"""Async HTTP client for ``ai-service`` GOLD APEX endpoints (``/v1/apex/*``) with safe fallback.

Every call enforces ``settings.apex_ai_timeout_seconds`` and gracefully falls back to verified
deterministic AR/EN templates or precomputed radar grids so a brief ``ai-service`` restart never
stalls VPS ingestion, Telegram delivery, or user queries.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.apex_risk import PILLAR_META, canonical_symbol

logger = logging.getLogger(__name__)


def _fallback_explanation(
    *,
    symbol: str,
    pillar: str,
    direction: str,
    entry_price: float,
    sl_price: float,
    sl_dist: float,
    percentile_score: float | None,
    shap_why: dict[str, Any] | None,
    lang: str,
) -> str:
    meta = PILLAR_META.get(pillar)
    top_pos = (shap_why or {}).get("top_positive") or []
    top_neg = (shap_why or {}).get("top_negative") or []
    _ = percentile_score  # Never expose internal model thresholds/percentiles in user prose

    if lang == "ar":
        side = "شراء" if direction == "buy" else "بيع"
        title = meta.title_ar if meta else "منطقة سعرية محورية"
        parts = [
            f"إعداد {side} على {symbol} ({title}) قرب {entry_price:.2f} "
            f"(وقف الخسارة {sl_price:.2f} بمسافة {sl_dist:.2f}$)."
        ]
        if top_pos:
            drivers = "، ".join(
                str(f.get("label_ar") or f.get("label_en"))
                for f in top_pos[:3]
                if f.get("label_ar") or f.get("label_en")
            )
            if drivers:
                parts.append(f"أبرز العوامل السوقية الداعمة: {drivers}.")
        if top_neg:
            risks = "، ".join(
                str(f.get("label_ar") or f.get("label_en"))
                for f in top_neg[:2]
                if f.get("label_ar") or f.get("label_en")
            )
            if risks:
                parts.append(f"عوامل تستدعي الحذر: {risks}.")
        return " ".join(parts)

    side_en = "BUY" if direction == "buy" else "SELL"
    title_en = meta.title_en if meta else "Key Market Zone"
    parts_en = [
        f"{side_en} setup on {symbol} ({title_en}) near {entry_price:.2f} "
        f"(stop loss {sl_price:.2f}, distance ${sl_dist:.2f})."
    ]
    if top_pos:
        drivers_en = ", ".join(
            str(f.get("label_en") or f.get("label_ar"))
            for f in top_pos[:3]
            if f.get("label_en") or f.get("label_ar")
        )
        if drivers_en:
            parts_en.append(f"Key supporting market factors: {drivers_en}.")
    if top_neg:
        risks_en = ", ".join(
            str(f.get("label_en") or f.get("label_ar"))
            for f in top_neg[:2]
            if f.get("label_en") or f.get("label_ar")
        )
        if risks_en:
            parts_en.append(f"Watch factors: {risks_en}.")
    return " ".join(parts_en)


async def explain_setup(
    *,
    symbol: str,
    pillar: str,
    direction: str,
    entry_price: float,
    sl_price: float,
    sl_dist: float,
    percentile_score: float | None,
    threshold: float | None,
    shap_why: dict[str, Any] | None,
    multi_tp: dict[str, Any] | None,
    langs: tuple[str, ...] = ("ar", "en"),
) -> dict[str, str]:
    """Request verified AR/EN explanations from ``ai-service /v1/apex/explain`` with fallback."""
    settings = get_settings()
    base = settings.ai_service_url.rstrip("/")
    results: dict[str, str] = {}

    for lang in langs:
        fallback = _fallback_explanation(
            symbol=symbol,
            pillar=pillar,
            direction=direction,
            entry_price=entry_price,
            sl_price=sl_price,
            sl_dist=sl_dist,
            percentile_score=percentile_score,
            shap_why=shap_why,
            lang=lang,
        )
        if not base or not shap_why or not multi_tp:
            results[lang] = fallback
            continue

        payload = {
            "setup": {
                "symbol": canonical_symbol(symbol),
                "pillar": pillar,
                "direction": direction,
                "entry_price": entry_price,
                "sl_price": sl_price,
                "sl_dist": sl_dist,
                "percentile_score": percentile_score,
                "threshold": threshold,
            },
            "shap": shap_why,
            "multi_tp": multi_tp,
            "lang": lang,
        }
        try:
            async with httpx.AsyncClient(timeout=settings.apex_ai_timeout_seconds) as client:
                resp = await client.post(f"{base}/v1/apex/explain", json=payload)
            if resp.status_code == 200:
                body = resp.json()
                text_out = str(body.get("text") or "").strip()
                results[lang] = text_out or fallback
            else:
                results[lang] = fallback
        except Exception as exc:  # noqa: BLE001
            logger.debug("apex_ai_client.explain_setup(%s) fallback: %s", lang, exc)
            results[lang] = fallback

    return results


async def simulate_what_if(
    *,
    symbol: str,
    hypothetical_close: float,
    hypothetical_high: float | None,
    hypothetical_low: float | None,
    radar_data: dict[str, Any] | None,
) -> dict[str, Any]:
    """Call ``ai-service /v1/apex/what-if`` or fall back cleanly to the latest radar grid."""
    settings = get_settings()
    base = settings.ai_service_url.rstrip("/")
    canon = canonical_symbol(symbol)
    ref_close = (
        float(radar_data["close_price"])
        if radar_data and radar_data.get("close_price") is not None
        else None
    )
    delta_usd = round(hypothetical_close - ref_close, 2) if ref_close is not None else 0.0

    if base and radar_data:
        payload = {
            "symbol": canon,
            "hypothetical_close": hypothetical_close,
            "hypothetical_high": hypothetical_high,
            "hypothetical_low": hypothetical_low,
            "radar_snapshot": radar_data,
        }
        try:
            async with httpx.AsyncClient(timeout=settings.apex_ai_timeout_seconds) as client:
                resp = await client.post(f"{base}/v1/apex/what-if", json=payload)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "symbol": canon,
                    "hypothetical_close": hypothetical_close,
                    "reference_close": ref_close,
                    "delta_usd": delta_usd,
                    "scenarios": data.get("scenarios") or [],
                    "summary_ar": data.get("summary_ar") or "",
                    "summary_en": data.get("summary_en") or "",
                }
        except Exception as exc:  # noqa: BLE001
            logger.debug("apex_ai_client.simulate_what_if fallback: %s", exc)

    # Local fallback using the latest radar snapshot's precomputed near_misses & what_if_grid
    scenarios: list[dict[str, Any]] = []
    if radar_data:
        for item in radar_data.get("what_if_grid") or []:
            px = item.get("hypothetical_close")
            if px is not None and abs(float(px) - hypothetical_close) <= max(
                abs(hypothetical_close) * 0.015, 25.0
            ):
                scenarios.append(item)
        if not scenarios:
            for nm in (radar_data.get("near_misses") or [])[:5]:
                trig = nm.get("trigger_price")
                if trig is None:
                    trig = nm.get("trigger_level")
                dist = (
                    round(float(trig) - hypothetical_close, 2)
                    if trig is not None
                    else nm.get("distance_usd")
                )
                would_trigger = trig is not None and (
                    (nm.get("direction") == "buy" and hypothetical_close >= float(trig))
                    or (nm.get("direction") == "sell" and hypothetical_close <= float(trig))
                )
                scenarios.append(
                    {
                        "pillar": nm.get("pillar"),
                        "direction": nm.get("direction"),
                        "hypothetical_close": hypothetical_close,
                        "trigger_price": trig,
                        "distance_usd": dist,
                        "would_trigger": bool(would_trigger),
                        "note_ar": nm.get("condition_ar") or "",
                        "note_en": nm.get("condition_en") or "",
                    }
                )

    triggered = [s for s in scenarios if s.get("would_trigger")]
    if triggered:
        titles_ar = "، ".join(
            PILLAR_META[str(s.get("pillar"))].title_ar
            if str(s.get("pillar")) in PILLAR_META
            else "منطقة سعرية رئيسية"
            for s in triggered[:4]
        )
        titles_en = ", ".join(
            PILLAR_META[str(s.get("pillar"))].title_en
            if str(s.get("pillar")) in PILLAR_META
            else "key price zone"
            for s in triggered[:4]
        )
        summary_ar = (
            f"عند وصول السعر افتراضياً إلى {hypothetical_close:.2f} على {canon}، "
            f"سيختبر أو يتجاوز السعر مناطق فنية مهمة: {titles_ar}."
        )
        summary_en = (
            f"At a hypothetical level of {hypothetical_close:.2f} on {canon}, price would "
            f"test or cross key technical zones: {titles_en}."
        )
    else:
        summary_ar = (
            f"عند إغلاق افتراضي {hypothetical_close:.2f} على {canon}، يبقى السعر ضمن النطاق "
            "الحالي دون تجاوز فوري لأقرب المستويات الهيكلية المرصودة."
        )
        summary_en = (
            f"At a hypothetical close of {hypothetical_close:.2f} on {canon}, price remains "
            "inside the current range without crossing the nearest key structural levels."
        )

    return {
        "symbol": canon,
        "hypothetical_close": hypothetical_close,
        "reference_close": ref_close,
        "delta_usd": delta_usd,
        "scenarios": scenarios,
        "summary_ar": summary_ar,
        "summary_en": summary_en,
    }


async def reload_models(models_dir: str | None = None) -> dict[str, Any] | None:
    """Ask ``ai-service /v1/apex/models/reload`` to hot-swap the active LightGBM bundle."""
    settings = get_settings()
    base = settings.ai_service_url.rstrip("/")
    if not base:
        return None
    try:
        async with httpx.AsyncClient(timeout=settings.apex_ai_timeout_seconds) as client:
            resp = await client.post(
                f"{base}/v1/apex/models/reload",
                json={"models_dir": models_dir},
            )
        if resp.status_code == 200:
            return dict(resp.json())
        logger.warning(
            "apex_ai_client.reload_models failed: HTTP %s %s", resp.status_code, resp.text
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("apex_ai_client.reload_models error: %s", exc)
    return None
