"""A short plain-text explanation of TRIAD's chart reading (docs/chart-analysis.md "TRIAD
explain"): the language model writes it from TRIAD's numbers only (OpenRouter, then Gemini, as
the assistant), and a fixed template writes one or two sentences when no model answers in time.
Fadi's contract §5 sets the rules; the page shows the raw details behind a toggle."""

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from app.core.config import get_settings
from app.llm import hosted

if TYPE_CHECKING:
    from app.services.triad_explain import TriadExplainView

logger = logging.getLogger(__name__)

PROMPT = Path(__file__).parent / "prompts" / "triad_chart_text_v1.md"
MAX_CHARS = 1200
TEMPERATURE = 0.2
Source = Literal["llm", "template"]


def _facts(v: "TriadExplainView") -> dict[str, Any]:
    """What the model sees: the reading as shown (no conditions on NO_TRADE), trimmed."""

    def sig(s: Any) -> dict[str, Any]:
        return {
            "brain": s.brain,
            "time_ny": s.time_ny,
            "side": s.side,
            "score": s.score,
            "threshold": s.threshold,
            "factors": [
                {
                    "meaning": f.meaning,
                    "meaning_ar": f.meaning_ar,
                    "effect": f.effect,
                    "shap": f.shap,
                }
                for f in s.factors[:5]
            ],
        }

    above = [lv for lv in v.levels if (lv.distance_usd or 0) > 0]
    below = [lv for lv in v.levels if (lv.distance_usd or 0) < 0]
    near = [min(above, key=lambda x: x.distance_usd or 0)] if above else []
    near += [max(below, key=lambda x: x.distance_usd or 0)] if below else []
    return {
        "verdict": v.verdict,
        "timeframe": v.timeframe,
        "candle_utc": v.candle_utc.isoformat(),
        "price": v.price,
        "session": v.session,
        "signals_now": [sig(s) for s in v.signals_now],
        "nearest_levels": [
            {"name": lv.name, "price": lv.price, "distance_usd": lv.distance_usd} for lv in near
        ],
        "next_release": v.next_release,
        "closest_near_miss": sig(v.near_misses[0]) if v.near_misses else None,
    }


def _clean(text: str) -> str | None:
    text = " ".join(text.replace("*", "").replace("#", "").split())
    return text[:MAX_CHARS] if len(text) >= 20 else None


async def llm_text(v: "TriadExplainView", language: str) -> str | None:
    """The model's paragraph, or None (not configured, failed or too slow)."""
    s = get_settings()
    budget = s.triad_explain_text_timeout_seconds
    if budget <= 0:
        return None
    system = PROMPT.read_text(encoding="utf-8")
    user = (
        f"Language: {'Arabic' if language == 'ar' else 'English'}\n"
        f"TRIAD reading:\n{json.dumps(_facts(v), ensure_ascii=False, default=str)}"
    )
    started = time.monotonic()
    if hosted.configured()[0]:
        try:
            reply = await hosted.chat(
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                timeout=budget,
                max_tokens=400,
                temperature=TEMPERATURE,
            )
            if out := _clean(reply.content):
                return out
        except hosted.HostedError as exc:
            logger.warning("triad text: hosted model failed (%s)", exc.code)
        except Exception:  # noqa: BLE001 - the template answers instead
            logger.warning("triad text: hosted model failed", exc_info=True)
    left = budget - (time.monotonic() - started)
    if left <= 1 or not s.gemini_api_key.strip():
        return None
    try:
        from google.genai import types  # noqa: PLC0415

        from app.assistant import chat  # noqa: PLC0415

        response = await asyncio.wait_for(
            chat.get_client().aio.models.generate_content(
                model=chat.model_name(),
                contents=[types.Content(role="user", parts=[types.Part.from_text(text=user)])],
                config=types.GenerateContentConfig(
                    temperature=TEMPERATURE, max_output_tokens=400, system_instruction=system
                ),
            ),
            timeout=left,
        )
        return _clean(getattr(response, "text", None) or "")
    except Exception:  # noqa: BLE001 - the template answers instead
        logger.warning("triad text: Gemini failed", exc_info=True)
        return None


SIDE = {"ar": {"buy": "شراء", "sell": "بيع"}, "en": {"buy": "buy", "sell": "sell"}}


def template_text(v: "TriadExplainView", language: str) -> str:
    """One or two sentences from the same numbers, when no model answers."""
    ar = language == "ar"
    lang = "ar" if ar else "en"
    f = _facts(v)
    parts: list[str] = []
    if v.verdict == "SIGNAL" and v.signals_now:
        s = v.signals_now[0]
        side = SIDE[lang].get(s.side or "", "")
        # the plain meaning without its scale note; "side" (the trade's own direction) says nothing
        top = [
            ((x.meaning_ar if ar else x.meaning) or x.meaning or x.feature).split(" (")[0]
            for x in s.factors
            if x.effect == "for" and x.feature != "side"
        ][:3]
        if ar:
            parts.append(
                f"عند هذه الشمعة أعطى TRIAD إشارة {side} من {s.brain}"
                + (
                    f"، درجته {s.score:.3f} فوق العتبة {s.threshold:.3f}"
                    if s.score is not None and s.threshold is not None
                    else ""
                )
                + (f". أكثر ما رفع الدرجة: {'، '.join(top)}." if top else ".")
            )
        else:
            parts.append(
                f"At this candle TRIAD gave a {side} signal from {s.brain}"
                + (
                    f", score {s.score:.3f} above its threshold {s.threshold:.3f}"
                    if s.score is not None and s.threshold is not None
                    else ""
                )
                + (f". What raised the score most: {'; '.join(top)}." if top else ".")
            )
    else:
        miss = v.near_misses[0] if v.near_misses else None
        if ar:
            parts.append(
                "لا توجد صفقة لدى TRIAD عند هذه الشمعة"
                + (
                    f"؛ أقرب محاولة كانت {SIDE['ar'].get(miss.side or '', '')} من {miss.brain}"
                    + (f" الساعة {miss.time_ny} بتوقيت نيويورك" if miss.time_ny else "")
                    + " وبقيت تحت عتبتها."
                    if miss
                    else "."
                )
            )
        else:
            parts.append(
                "TRIAD has no trade at this candle"
                + (
                    f"; the closest attempt was a {miss.side or ''} from {miss.brain}"
                    + (f" at {miss.time_ny} New York" if miss.time_ny else "")
                    + " and it stayed below its threshold."
                    if miss
                    else "."
                )
            )
    near = f["nearest_levels"]
    if near:
        bits = [
            (
                f"{lv['name']} عند {lv['price']:.2f} ({abs(lv['distance_usd'] or 0):.2f}$ "
                f"{'فوق' if (lv['distance_usd'] or 0) > 0 else 'تحت'})"
            )
            if ar
            else (
                f"{lv['name']} at {lv['price']:.2f} (${abs(lv['distance_usd'] or 0):.2f} "
                f"{'above' if (lv['distance_usd'] or 0) > 0 else 'below'})"
            )
            for lv in near
        ]
        if ar:
            parts.append("أقرب مستويات TRIAD: " + "، ".join(bits) + ".")
        else:
            parts.append("Nearest TRIAD levels: " + "; ".join(bits) + ".")
    return " ".join(parts)


async def write(v: "TriadExplainView", language: str) -> tuple[str, Source]:
    text = await llm_text(v, language)
    if text:
        return text, "llm"
    return template_text(v, language), "template"
