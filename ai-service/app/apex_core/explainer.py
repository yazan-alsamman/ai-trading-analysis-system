"""Grounded Arabic/English explainer for APEX signals, TreeSHAP factors, and Risk Fit.

Strict zero-hallucination architecture:
  Code Computes -> LightGBM Scores -> TreeSHAP Explains -> LLM Translates -> ``verify.py`` Checks!

If no LLM API key is configured, or if the LLM introduces ANY number not literally present in the
deterministic JSON payload (or violates disclaimer/language rules), it cleanly falls back to the
verified bilingual template.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.agent.explain import BANNED, NOT_ADVICE, letters
from app.agent.llm import LLM
from app.agent.llm import default as llm_default
from app.agent.verify import unverified
from app.apex_core.config import ALL_PILLARS
from app.apex_core.schemas import (
    ExplainApexRequest,
    ExplainApexResponse,
    Lang,
    MultiTpPlan,
    RiskFitResult,
    ShapExplanation,
)

logger = logging.getLogger(__name__)

_DIR_LABEL = {
    "ar": {"buy": "شراء", "sell": "بيع"},
    "en": {"buy": "buy", "sell": "sell"},
}

_APEX_SYSTEM_PROMPT = """You are a senior market analyst rewriting a grounded market setup summary.
Rules (STRICT):
1. Write ONLY in the requested LANGUAGE (formal Arabic for ar; clear English for en).
2. NEVER invent, estimate, or round any new number. Every digit you write MUST appear
   verbatim in the JSON facts or reference text.
3. NEVER reveal internal strategy/pillar codes (e.g. P01..P19, P03_Round50_AI, P17_Turtle20d),
   feature counts (22/36/44), model architectures, internal score thresholds, or gate names
   (VG28, CHOP, iScore). Focus objectively on price structure, market drivers, and risk.
4. NEVER use financial advice words ("buy now", "sell now", "guaranteed", "ننصح", "توصية", "مضمون").
5. Keep the answer concise (2 to 4 plain sentences, NO markdown bullets, **, or ##).
6. Always mention the instrument symbol verbatim and end with the EXACT REQUIRED ENDING
   sentence word for word.
"""


def _fmt(val: Any, decimals: int = 2) -> str:
    return f"{float(val):.{decimals}f}"


def build_template_explanation(
    setup: dict[str, Any],
    shap: ShapExplanation | None,
    multi_tp: MultiTpPlan | None,
    risk_fit: RiskFitResult | None,
    lang: Lang,
) -> tuple[str, list[Any]]:
    """Build deterministic verified template explanation from grounded facts only."""
    pillar_id = str(setup.get("pillar", "APEX"))
    spec = ALL_PILLARS.get(pillar_id)
    symbol = str(setup.get("symbol", "XAUUSD"))
    direction = str(setup.get("direction", "buy")).lower()
    di = _DIR_LABEL[lang].get(direction, direction)
    entry = setup.get("entry_price", setup.get("entry"))
    sl = setup.get("sl_price", setup.get("sl"))
    sl_dist = setup.get("sl_dist")
    if sl_dist is None and entry is not None and sl is not None:
        sl_dist = abs(float(entry) - float(sl))

    parts: list[str] = []
    if lang == "ar":
        title = spec.title_ar if spec else "منطقة سعرية محورية"
        head = f"إعداد {di} على {symbol} ({title})"
        if entry is not None and sl is not None:
            head += f" بسعر دخول {_fmt(entry)} ووقف خسارة {_fmt(sl)}"
            if sl_dist is not None:
                head += f" (مسافة {_fmt(sl_dist)})"
        parts.append(head + ".")

        if shap is not None:
            top_txt = "، ".join(f.label_ar for f in shap.top_for[:3] if f.label_ar)
            if top_txt:
                seg = f"أبرز العوامل السوقية الداعمة لهذا المستوى: {top_txt}"
                if shap.top_against and shap.top_against[0].label_ar:
                    seg += f"، مع عامل تحفّظ رئيسي: {shap.top_against[0].label_ar}"
                parts.append(seg + ".")

        if multi_tp is not None:
            bal = multi_tp.options["balanced"]
            parts.append(bal.summary_ar)

        if risk_fit is not None:
            parts.append(
                f"درجة التوافق مع ملفك {risk_fit.fit_score} من 100، واللوت المحسوب "
                f"{risk_fit.recommended_lots:.2f} بمخاطرة {risk_fit.effective_risk_usd:.2f} "
                f"({risk_fit.effective_risk_pct:.2f}%)."
            )
            if risk_fit.warnings_ar:
                parts.append(risk_fit.warnings_ar[0])
    else:
        title = spec.title_en if spec else "Key Price Zone"
        head = f"{di.upper()} setup on {symbol} ({title})"
        if entry is not None and sl is not None:
            head += f" with entry {_fmt(entry)} and stop {_fmt(sl)}"
            if sl_dist is not None:
                head += f" (distance {_fmt(sl_dist)})"
        parts.append(head + ".")

        if shap is not None:
            top_txt = ", ".join(f.label_en for f in shap.top_for[:3] if f.label_en)
            if top_txt:
                seg = f"Key supporting market drivers around this zone: {top_txt}"
                if shap.top_against and shap.top_against[0].label_en:
                    seg += f", with main caution factor: {shap.top_against[0].label_en}"
                parts.append(seg + ".")

        if multi_tp is not None:
            bal = multi_tp.options["balanced"]
            parts.append(bal.summary_en)

        if risk_fit is not None:
            parts.append(
                f"Profile Fit Score is {risk_fit.fit_score} out of 100, with calculated size "
                f"{risk_fit.recommended_lots:.2f} lots risking {risk_fit.effective_risk_usd:.2f} "
                f"({risk_fit.effective_risk_pct:.2f}%)."
            )
            if risk_fit.warnings_en:
                parts.append(risk_fit.warnings_en[0])

    parts.append(NOT_ADVICE[lang])
    text = " ".join(p.strip() for p in parts if p and p.strip())

    # Assemble complete allowed-numbers sources (derived sl_dist, pillar metadata, 0..100% views)
    derived_facts: dict[str, Any] = {"scale_100": 100, "pct_0": 0}
    if sl_dist is not None:
        derived_facts["sl_dist"] = round(float(sl_dist), 4)
    if spec is not None:
        derived_facts["pillar_meta"] = {
            "title_ar": spec.title_ar,
            "title_en": spec.title_en,
            "summary_ar": spec.summary_ar,
            "summary_en": spec.summary_en,
            "threshold": spec.threshold,
        }
    sources: list[Any] = [setup, text, derived_facts]
    if shap is not None:
        sources.append(shap.model_dump(mode="json"))
        shap_pct_views: dict[str, float] = {"thr_100": round(shap.threshold * 100.0, 1)}
        if shap.percentile_score is not None:
            shap_pct_views["pct_100"] = round(shap.percentile_score * 100.0, 1)
        sources.append(shap_pct_views)
    if multi_tp is not None:
        sources.append(multi_tp.model_dump(mode="json"))
    if risk_fit is not None:
        sources.append(risk_fit.model_dump(mode="json"))
    return text, sources


def _check_llm_output(
    text: str,
    setup: dict[str, Any],
    lang: Lang,
    sources: list[Any],
) -> str | None:
    bad = unverified(text, *sources)
    if bad:
        return f"unverified numbers: {bad[:5]}"
    ending = NOT_ADVICE[lang]
    if not text.rstrip().endswith(ending):
        return "missing required ending"
    low = text.lower()
    hit = [w for w in BANNED[lang] if w in low]
    if hit:
        return f"banned advice words: {hit}"
    if not 80 <= len(text) <= 1800:
        return f"length out of bounds: {len(text)}"
    ar_cnt, lat_cnt = letters(text)
    if (lang == "ar" and ar_cnt <= lat_cnt) or (lang == "en" and ar_cnt > 0):
        return "wrong language"
    if any(m in text for m in ("**", "##", "\n- ", "\n* ")):
        return "markdown formatting not allowed"
    symbol = str(setup.get("symbol", ""))
    if symbol and symbol not in text:
        return "missing symbol"
    return None


def explain_apex_setup(
    req: ExplainApexRequest,
    llm: LLM | None | bool = True,
) -> ExplainApexResponse:
    """Explain an APEX setup with TreeSHAP + Multi-TP + Risk Fit, strictly verified by verify.py."""
    template_text, sources = build_template_explanation(
        req.setup, req.shap, req.multi_tp, req.risk_fit, req.lang
    )
    # Verify template itself against deterministic payload (excluding template_text from sources)
    fact_sources = sources[0:1] + sources[2:]
    # Allow explicit constants used in template labels (e.g., 100 for "out of 100")
    fact_sources.append({"scale_100": 100, "pct_0": 0})
    tmpl_bad = unverified(template_text, *fact_sources)

    model: LLM | None
    if not req.use_llm:
        model = None
    elif llm is True:
        model = llm_default()
    else:
        model = llm or None

    if model is None:
        return ExplainApexResponse(
            text=template_text,
            verified=len(tmpl_bad) == 0,
            template_used=True,
            unverified_numbers=tmpl_bad,
        )

    spec = ALL_PILLARS.get(str(req.setup.get("pillar", "")))
    public_setup = {
        k: v
        for k, v in req.setup.items()
        if k not in {"pillar", "threshold", "percentile_score", "conviction_mult"}
    }
    if spec is not None:
        public_setup["zone_title_ar"] = spec.title_ar
        public_setup["zone_title_en"] = spec.title_en
    public_drivers = None
    if req.shap is not None:
        public_drivers = {
            "supporting": [
                {"label_ar": f.label_ar, "label_en": f.label_en} for f in req.shap.top_for[:4]
            ],
            "caution": [
                {"label_ar": f.label_ar, "label_en": f.label_en} for f in req.shap.top_against[:3]
            ],
        }
    payload = {
        "setup": public_setup,
        "market_drivers": public_drivers,
        "multi_tp": req.multi_tp.model_dump(mode="json") if req.multi_tp else None,
        "risk_fit": req.risk_fit.model_dump(mode="json") if req.risk_fit else None,
    }
    lang_name = "Arabic (formal Modern Standard Arabic)" if req.lang == "ar" else "English"
    user_prompt = "\n\n".join(
        [
            f"LANGUAGE: {lang_name}",
            f"FACTS (JSON):\n{json.dumps(payload, ensure_ascii=False, sort_keys=True)}",
            f"REFERENCE TEXT:\n{template_text}",
            f"REQUIRED ENDING:\n{NOT_ADVICE[req.lang]}",
        ]
    )

    reply = model.write(_APEX_SYSTEM_PROMPT, user_prompt)
    if reply.text is None:
        return ExplainApexResponse(
            text=template_text,
            verified=len(tmpl_bad) == 0,
            template_used=True,
            unverified_numbers=tmpl_bad,
        )

    reason = _check_llm_output(reply.text, req.setup, req.lang, sources)
    if reason is not None:
        logger.info("apex explain llm rejected: %s", reason)
        return ExplainApexResponse(
            text=template_text,
            verified=len(tmpl_bad) == 0,
            template_used=True,
            unverified_numbers=tmpl_bad,
        )

    return ExplainApexResponse(
        text=reply.text,
        verified=True,
        template_used=False,
        unverified_numbers=[],
    )
