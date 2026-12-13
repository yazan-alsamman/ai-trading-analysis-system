"""The coach report of a finished session (docs/coach-simulator.md).

The facts (scenario, rule score, trades, mistakes) go to the hosted model first, then Gemini,
within ``SIM_REPORT_TIMEOUT_SECONDS``. An answer is used only when it has the expected shape
and every number in it appears in the facts (a model must not invent a price or a percent);
otherwise the template writes the report from the same facts. The report looks back only: it
never says where the market goes now.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings
from app.llm import hosted
from app.sim.engine import SimState
from app.sim.scenarios import Scenario

logger = logging.getLogger(__name__)

PROMPT = Path(__file__).parent / "prompts" / "coach_report_v1.md"
PROMPT_VERSION = "coach_report_v1.1"
TEMPERATURE = 0.3
MAX_TOKENS = 1200
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "strengths": {"type": "array", "items": {"type": "string"}},
        "mistakes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"title": {"type": "string"}, "detail": {"type": "string"}},
                "required": ["title", "detail"],
            },
        },
        "drills": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "strengths", "mistakes", "drills"],
}


class ReportMistake(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    detail: str = Field(min_length=2, max_length=600)


class Report(BaseModel):
    summary: str = Field(min_length=10, max_length=1200)
    strengths: list[str] = Field(max_length=5)
    mistakes: list[ReportMistake] = Field(max_length=5)
    drills: list[str] = Field(min_length=1, max_length=5)


AXIS_AR = {"risk": "إدارة المخاطر", "execution": "التنفيذ", "discipline": "الانضباط"}


def facts(scenario: Scenario, state: SimState, score: dict[str, Any]) -> dict[str, Any]:
    trades = [
        {
            "id": t.id,
            "side": t.side,
            "lots": t.lots,
            "entry_time": t.entry_time.isoformat(),
            "entry_price": t.entry_price,
            "exit_time": t.exit_time.isoformat(),
            "exit_price": t.exit_price,
            "exit_reason": t.reason,
            "stop_loss_at_entry": t.initial_stop_loss,
            "take_profit_at_entry": t.initial_take_profit,
            "pnl_usd": t.pnl,
            "partial_close_of": t.position_id,
        }
        for t in sorted(state.trades, key=lambda t: t.entry_time)
    ][:30]
    return {
        "scenario": {
            "title": scenario.title_ar,
            "briefing": scenario.briefing_ar,
            "skills": list(scenario.skills_ar),
            "initial_balance_usd": scenario.initial_balance,
        },
        "score": {
            "total": score.get("total"),
            "grade": score.get("grade"),
            "axes": score.get("axes"),
            "return_pct": score.get("return_pct"),
            "buy_hold_pct": score.get("buy_hold_pct"),
            "max_drawdown_pct": score.get("max_drawdown_pct"),
            "win_rate_pct": score.get("win_rate_pct"),
            "net_pnl_usd": score.get("net_pnl"),
            "trades": score.get("trades"),
            "stop_outs": score.get("stop_outs"),
            "total_r": score.get("total_r"),
            "capped_at": score.get("cap") if score.get("capped") else None,
        },
        "rules": [
            {k: f[k] for k in ("title_ar", "points", "max", "detail_ar")}
            for f in score.get("findings", [])
        ],
        "mistakes": [
            {k: m[k] for k in ("kind", "at", "trade_id", "detail_ar")}
            for m in score.get("mistakes", [])
        ][:15],
        "trades": trades,
    }


# --- the number check ------------------------------------------------------------------------

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def numbers(text: str) -> list[float]:
    out = []
    for raw in NUMBER.findall(text.translate(ARABIC_DIGITS)):
        try:
            out.append(float(raw.replace(",", "")))
        except ValueError:
            continue
    return out


def _allowed(data: dict[str, Any]) -> set[float]:
    found = set(numbers(json.dumps(data, ensure_ascii=False)))
    extra = {float(round(x)) for x in found} | {round(x, 1) for x in found}
    # small counts, "3 exercises", "1-2% of the account", "100" in "out of 100"
    return found | extra | {float(i) for i in range(0, 11)} | {100.0}


def invented(report: Report, data: dict[str, Any]) -> list[float]:
    """The numbers in the report that the facts do not hold (rounding allowed)."""
    allowed = _allowed(data)
    text = " ".join(
        [report.summary, *report.strengths, *report.drills]
        + [f"{m.title} {m.detail}" for m in report.mistakes]
    )
    bad = []
    for x in numbers(text):
        if not any(abs(x - y) <= max(0.051, 0.0005 * abs(y)) for y in allowed):
            bad.append(x)
    return bad


def _parse(content: str, data: dict[str, Any]) -> Report | None:
    try:
        report = Report.model_validate(hosted.parse_json(content))
    except (ValidationError, ValueError, TypeError) as exc:
        logger.warning("coach report: bad shape (%s)", type(exc).__name__)
        return None
    if bad := invented(report, data):
        logger.warning("coach report: invented numbers %s", bad[:5])
        return None
    return report


async def _ask(data: dict[str, Any], budget: float) -> tuple[Report, str] | None:
    system = PROMPT.read_text(encoding="utf-8")
    user = json.dumps(data, ensure_ascii=False)
    started = time.monotonic()
    if hosted.configured()[0]:
        try:
            reply = await hosted.chat(
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                timeout=budget,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                schema=SCHEMA,
            )
            if report := _parse(reply.content, data):
                return report, reply.model
        except hosted.HostedError as exc:
            logger.warning("coach report: hosted model failed (%s)", exc.code)
        except Exception:  # noqa: BLE001 - Gemini or the template answers instead
            logger.warning("coach report: hosted model failed", exc_info=True)
    left = budget - (time.monotonic() - started)
    if left <= 2 or not get_settings().gemini_api_key.strip():
        return None
    try:
        from google.genai import types  # noqa: PLC0415

        from app.assistant import chat  # noqa: PLC0415

        response = await asyncio.wait_for(
            chat.get_client().aio.models.generate_content(
                model=chat.model_name(),
                contents=[types.Content(role="user", parts=[types.Part.from_text(text=user)])],
                config=types.GenerateContentConfig(
                    temperature=TEMPERATURE,
                    max_output_tokens=MAX_TOKENS,
                    system_instruction=system,
                    response_mime_type="application/json",
                ),
            ),
            timeout=left,
        )
        if report := _parse(getattr(response, "text", None) or "", data):
            return report, chat.model_name()
    except Exception:  # noqa: BLE001 - the template answers instead
        logger.warning("coach report: Gemini failed", exc_info=True)
    return None


# --- the template ----------------------------------------------------------------------------

DRILLS = {
    "no_stop": "حط وقف خسارة مع كل أمر قبل ما تضغط تنفيذ، حتى لو كان بعيد.",
    "oversized": "احسب الحجم بحيث الخسارة عند الوقف ما تتجاوز 1% من الحساب.",
    "stop_widened": "لما يقرب السعر من الوقف، لا تحركه. اقبل الخسارة واكتب السبب.",
    "revenge": "بعد أي خسارة استنى 15 دقيقة على الأقل قبل الصفقة الجاية.",
    "news_risk": "قبل أي خبر قوي إما ما تفتح صفقة أو خفّض المخاطرة لأقل من 1%.",
    "gave_back": "لما تصير الصفقة رابحة 1R، انقل الوقف لسعر الدخول أو سكّر نصها (التأمين).",
}
DEFAULT_DRILLS = [
    "اكتب خطة الصفقة (الدخول، الوقف، الهدف) قبل التنفيذ.",
    "جرّب نسبة عائد لمخاطرة 2 أو أكتر بكل صفقة.",
    "عيد نفس السيناريو وحاول تحسّن محور الانضباط.",
]


def template(score: dict[str, Any]) -> Report:
    if score.get("status") == "no_trades":
        return Report(
            summary="ما فتحت ولا صفقة بهالسيناريو، وهاد مش غلط: عدم التداول بالأزمات قرار "
            "صحيح كتير أوقات. ما في درجة لأنو ما في قرارات نقيّمها، عيد السيناريو إذا بدك تقييم.",
            strengths=["حافظت على رأس المال كامل."],
            mistakes=[],
            drills=DEFAULT_DRILLS,
        )
    findings = score.get("findings", [])
    strong = [f for f in findings if f["max"] and f["points"] >= 0.8 * f["max"]]
    weak = sorted(findings, key=lambda f: f["points"] / f["max"] if f["max"] else 1)
    axes = score.get("axes", {})
    best_axis = max(
        (a for a in axes if a in AXIS_AR),
        key=lambda a: axes[a]["points"] / axes[a]["max"] if axes[a]["max"] else 0,
        default=None,
    )
    total = float(score["total"])
    total_text = f"{total:.0f}" if total.is_integer() else f"{total}"
    summary = f"درجتك {total_text} من 100 (تقدير {score['grade']})، والعائد {score['return_pct']}%."
    if best_axis:
        summary += f" أقوى محور عندك: {AXIS_AR[best_axis]}."
    if score.get("capped"):
        summary += f" الدرجة انحدّت عند {score['cap']:.0f} لأنو في صفقة بلا وقف أو بمخاطرة فوق 2%."
    by_kind: dict[str, dict[str, Any]] = {}
    for m in score.get("mistakes", []):
        by_kind.setdefault(m["kind"], m)
    mistakes = [
        ReportMistake(title=_KIND_AR.get(kind, "ملاحظة"), detail=m["detail_ar"])
        for kind, m in list(by_kind.items())[:3]
    ]
    if not mistakes:
        mistakes = [
            ReportMistake(title=f["title_ar"], detail=f["detail_ar"])
            for f in weak[:2]
            if f["points"] < f["max"]
        ]
    drills = [DRILLS[k] for k in by_kind if k in DRILLS][:3]
    drills += [d for d in DEFAULT_DRILLS if d not in drills][: 3 - len(drills)]
    return Report(
        summary=summary,
        strengths=[f"{f['title_ar']}: {f['detail_ar']}" for f in strong[:3]],
        mistakes=mistakes,
        drills=drills,
    )


_KIND_AR = {
    "no_stop": "صفقة بدون وقف",
    "oversized": "حجم أكبر من اللازم",
    "stop_widened": "تبعيد الوقف",
    "revenge": "تداول انتقامي",
    "news_risk": "مخاطرة قبل خبر",
    "gave_back": "ربح ما تأمّن",
}


async def build(scenario: Scenario, state: SimState, score: dict[str, Any]) -> dict[str, Any]:
    """The stored report: its text, where it came from, the prompt version."""
    data = facts(scenario, state, score)
    answer = None
    if score.get("status") == "scored":
        budget = get_settings().sim_report_timeout_seconds
        try:
            answer = await asyncio.wait_for(_ask(data, budget), timeout=budget + 5)
        except TimeoutError:
            logger.warning("coach report: no answer within the budget")
    if answer is not None:
        report, model = answer
        source = "model"
    else:
        report, model, source = template(score), None, "template"
    return {
        **report.model_dump(),
        "source": source,
        "model": model,
        "prompt_version": PROMPT_VERSION,
    }
