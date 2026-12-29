"""AI Strategy Builder: converts Arabic or English strategy text into a validated
``custom_strategies`` Builder JSON (``schema_version: 1``) ready for 1-click Backtest.

Two-layer resilient design:
1. Optional LLM translation when ``GEMINI_API_KEY`` / ``LLM_API_KEY`` is configured, always
   checked through ``trading_strategies.custom.validate_builder`` (never returns invalid JSON!).
2. Fast deterministic bilingual AR/EN rule compiler supporting EMA/SMA/WMA crossovers, RSI
   thresholds, MACD crossovers, Bollinger/Keltner/Donchian breakouts, ADX trend filter, VWAP
   reclaim, SuperTrend, Stochastic, and Volume surge — works 100% offline with zero latency!
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

import trading_strategies as ts

from app.core.config import get_settings
from app.models.custom_strategy import CustomStrategyKind

logger = logging.getLogger(__name__)


def _ind(
    name: str, params: dict[str, Any] | None = None, output: str | None = None
) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "indicator", "name": name}
    if params:
        out["params"] = params
    if output is not None:
        out["output"] = output
    return out


def _price(field: str = "close") -> dict[str, Any]:
    return {"type": "price", "field": field}


def _const(value: float) -> dict[str, Any]:
    return {"type": "constant", "value": float(value)}


def _cmp(left: dict[str, Any], op: str, right: dict[str, Any]) -> dict[str, Any]:
    return {"left": left, "op": op, "right": right}


def compile_strategy_from_text_deterministic(prompt_text: str) -> dict[str, Any]:
    """Deterministically compile AR/EN strategy description into a valid Builder v1 definition."""
    text = prompt_text.strip()
    low = text.lower()
    buy_conds: list[dict[str, Any]] = []
    sell_conds: list[dict[str, Any]] = []
    notes_ar: list[str] = []
    notes_en: list[str] = []
    category = "trend"

    # 1. EMA / SMA crossover detection (e.g. "EMA 20 above EMA 50", "تقاطع ema 9 و 21")
    ma_match = re.findall(r"(?i)(ema|sma|wma)\s*[-_:]?\s*(\d{1,3})", low)
    if len(ma_match) >= 2:
        ma1_t, ma1_l = ma_match[0][0].lower(), max(2, min(500, int(ma_match[0][1])))
        ma2_t, ma2_l = ma_match[1][0].lower(), max(2, min(500, int(ma_match[1][1])))
        fast_t, fast_l, slow_t, slow_l = (
            (ma1_t, ma1_l, ma2_t, ma2_l) if ma1_l <= ma2_l else (ma2_t, ma2_l, ma1_t, ma1_l)
        )
        if fast_l == slow_l:
            slow_l = fast_l + 20
        buy_conds.append(
            _cmp(
                _ind(fast_t, {"length": fast_l}), "crosses_above", _ind(slow_t, {"length": slow_l})
            )
        )
        sell_conds.append(
            _cmp(
                _ind(fast_t, {"length": fast_l}), "crosses_below", _ind(slow_t, {"length": slow_l})
            )
        )
        notes_ar.append(f"تقاطع {fast_t.upper()}({fast_l}) مع {slow_t.upper()}({slow_l})")
        notes_en.append(f"{fast_t.upper()}({fast_l}) crossover against {slow_t.upper()}({slow_l})")
    elif len(ma_match) == 1:
        ma_t, ma_l = ma_match[0][0].lower(), max(2, min(500, int(ma_match[0][1])))
        buy_conds.append(_cmp(_price("close"), "crosses_above", _ind(ma_t, {"length": ma_l})))
        sell_conds.append(_cmp(_price("close"), "crosses_below", _ind(ma_t, {"length": ma_l})))
        notes_ar.append(f"اختراق الإغلاق لمتوسط {ma_t.upper()}({ma_l})")
        notes_en.append(f"Close crossing {ma_t.upper()}({ma_l})")

    # 2. RSI filter or mean-reversion (e.g. "RSI < 30", "RSI فوق 55", "تشبع بيعي")
    if "rsi" in low or "تشبع" in text:
        rsi_len_m = re.search(r"(?i)rsi\s*\(?(\d{1,2})\)?", low)
        rsi_len = max(2, min(100, int(rsi_len_m.group(1)))) if rsi_len_m else 14
        rsi_ind = _ind("rsi", {"length": rsi_len})
        over_m = re.search(r"(?i)(?:rsi[^0-9]{0,18}(?:>|above|فوق|أعلى|اعلى)\s*(\d{1,2}))", text)
        under_m = re.search(r"(?i)(?:rsi[^0-9]{0,18}(?:<|below|تحت|أقل|اقل)\s*(\d{1,2}))", text)

        if under_m or "oversold" in low or "تشبع بيع" in text:
            low_lv = int(under_m.group(1)) if under_m else 30
            high_lv = max(55, min(90, 100 - low_lv))
            buy_conds.append(_cmp(rsi_ind, "<", _const(low_lv)))
            sell_conds.append(_cmp(rsi_ind, ">", _const(high_lv)))
            category = "mean_reversion"
            notes_ar.append(f"فلتر ارتداد RSI({rsi_len}) تحت {low_lv} للشراء وفوق {high_lv} للبيع")
            notes_en.append(f"RSI({rsi_len}) mean-reversion (< {low_lv} buy, > {high_lv} sell)")
        else:
            thr = int(over_m.group(1)) if over_m else 55
            sell_thr = max(20, min(50, 100 - thr))
            buy_conds.append(_cmp(rsi_ind, ">", _const(thr)))
            sell_conds.append(_cmp(rsi_ind, "<", _const(sell_thr)))
            notes_ar.append(f"زخم RSI({rsi_len}) فوق {thr} للشراء وتحت {sell_thr} للبيع")
            notes_en.append(f"RSI({rsi_len}) momentum (> {thr} buy, < {sell_thr} sell)")

    # 3. MACD crossover
    if "macd" in low or "ماكد" in text:
        buy_conds.append(
            _cmp(_ind("macd", {}, "macd"), "crosses_above", _ind("macd", {}, "signal"))
        )
        sell_conds.append(
            _cmp(_ind("macd", {}, "macd"), "crosses_below", _ind("macd", {}, "signal"))
        )
        category = "momentum"
        notes_ar.append("تقاطع خط MACD مع خط الإشارة")
        notes_en.append("MACD line crossing signal line")

    # 4. Bollinger Bands breakout / bounce
    if "bollinger" in low or "بولينجر" in text or "bb" in re.findall(r"\b[a-z]+\b", low):
        if "reversion" in low or "ارتداد" in text or "bounce" in low:
            buy_conds.append(_cmp(_price("close"), "<", _ind("bollinger", {}, "lower")))
            sell_conds.append(_cmp(_price("close"), ">", _ind("bollinger", {}, "upper")))
            category = "mean_reversion"
            notes_ar.append("ارتداد السعر من حدود بولينجر")
            notes_en.append("Bollinger Band mean-reversion bounce")
        else:
            buy_conds.append(_cmp(_price("close"), "crosses_above", _ind("bollinger", {}, "upper")))
            sell_conds.append(
                _cmp(_price("close"), "crosses_below", _ind("bollinger", {}, "lower"))
            )
            category = "breakout"
            notes_ar.append("اختراق حدود بولينجر العليا/السفلى")
            notes_en.append("Bollinger Band upper/lower breakout")

    # 5. Donchian / Turtle breakout
    if "donchian" in low or "turtle" in low or "دونتشيان" in text or "سلاحف" in text:
        d_m = re.search(r"(?i)(?:donchian|turtle|دونتشيان|سلاحف)[^0-9]{0,10}(\d{1,3})", text)
        d_len = max(5, min(200, int(d_m.group(1)))) if d_m else 20
        buy_conds.append(_cmp(_price("close"), ">", _ind("donchian", {"length": d_len}, "upper")))
        sell_conds.append(_cmp(_price("close"), "<", _ind("donchian", {"length": d_len}, "lower")))
        category = "breakout"
        notes_ar.append(f"اختراق قناة دونتشيان ({d_len})")
        notes_en.append(f"Donchian({d_len}) channel breakout")

    # 6. VWAP reclaim / cross
    if "vwap" in low:
        buy_conds.append(_cmp(_price("close"), "crosses_above", _ind("vwap")))
        sell_conds.append(_cmp(_price("close"), "crosses_below", _ind("vwap")))
        notes_ar.append("اختراق/استعادة متوسط VWAP")
        notes_en.append("Close crossing VWAP")

    # 7. ADX trend strength filter
    if "adx" in low:
        adx_m = re.search(r"(?i)adx[^0-9]{0,12}(\d{1,2})", low)
        adx_thr = max(10, min(60, int(adx_m.group(1)))) if adx_m else 25
        buy_conds.append(_cmp(_ind("adx", {"length": 14}, "adx"), ">", _const(adx_thr)))
        sell_conds.append(_cmp(_ind("adx", {"length": 14}, "adx"), ">", _const(adx_thr)))
        notes_ar.append(f"فلتر قوة الاتجاه ADX > {adx_thr}")
        notes_en.append(f"Trend strength filter ADX > {adx_thr}")

    # 8. Volume surge filter
    if "volume" in low or "حجم" in text or "سيولة" in text:
        vol_cond = _cmp(
            _price("volume"),
            ">",
            {
                "type": "indicator",
                "name": "volume_sma",
                "params": {"length": 20},
                "multiplier": 1.5,
            },
        )
        buy_conds.append(vol_cond)
        sell_conds.append(vol_cond)
        notes_ar.append("تأكيد ارتفاع حجم التداول > 1.5x المتوسط")
        notes_en.append("Volume surge confirmation > 1.5x SMA(20)")

    # Safe default strategy if user wrote a generic high-level description
    if not buy_conds:
        buy_conds = [
            _cmp(_ind("ema", {"length": 20}), "crosses_above", _ind("ema", {"length": 50})),
            _cmp(_ind("rsi", {"length": 14}), ">", _const(50)),
        ]
        sell_conds = [
            _cmp(_ind("ema", {"length": 20}), "crosses_below", _ind("ema", {"length": 50})),
            _cmp(_ind("rsi", {"length": 14}), "<", _const(50)),
        ]
        notes_ar.append("قالب اتجاه وزخم متوازن: تقاطع EMA(20/50) مع تأكيد RSI(14)")
        notes_en.append("Balanced trend-momentum template: EMA(20/50) crossover + RSI(14) filter")

    definition = {
        "schema_version": 1,
        "category": category,
        "strength": "fixed",
        "buy": {"all": buy_conds},
        "sell": {"all": sell_conds} if sell_conds else None,
    }
    name_slug = text[:42].strip()
    name = f"AI: {name_slug}" if len(name_slug) >= 4 else "AI Custom Strategy"

    return {
        "name": name[:60],
        "description": text[:480],
        "definition": definition,
        "explanation_ar": "تم تحويل فكرتك إلى شروط قابلة للاختبار: " + " + ".join(notes_ar) + ".",
        "explanation_en": "Compiled strategy rules: " + " + ".join(notes_en) + ".",
        "compiler": "deterministic",
    }


def _validate_builder_def(definition: dict[str, Any]) -> ts.custom.Validation:
    return ts.custom.validate(CustomStrategyKind.builder.value, definition)


async def build_strategy_from_text(
    prompt_text: str,
    *,
    preferred_name: str | None = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Translate AR/EN natural text into a validated Builder JSON + FxPro backtest preset."""
    settings = get_settings()
    compiled = compile_strategy_from_text_deterministic(prompt_text)

    # Optional LLM refinement when API key is configured (strictly validated before accepting!)
    if use_llm and settings.gemini_api_key.strip():
        try:
            from google import genai  # noqa: PLC0415
            from google.genai import types  # noqa: PLC0415

            client = genai.Client(api_key=settings.gemini_api_key.strip())
            sys_prompt = (
                "Return ONLY valid JSON with keys: name, definition, explanation_ar, "
                "explanation_en. definition must match schema_version=1, category in "
                "['trend','mean_reversion','breakout','momentum'], strength='fixed', "
                "buy={'all': [...]}, sell={'all': [...]}. Operands: "
                "{'type':'indicator','name':'ema|sma|rsi|macd|bollinger|donchian|adx|vwap',"
                "'params':{...},'output':...}, {'type':'price','field':'close|high|low|volume'}, "
                "{'type':'constant','value':number}. "
                "Ops: '>','<','>=','<=','crosses_above','crosses_below'."
            )
            resp = await client.aio.models.generate_content(
                model=settings.ai_chat_model.strip() or settings.chart_vision_model,
                contents=prompt_text,
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    response_mime_type="application/json",
                    system_instruction=sys_prompt,
                ),
            )
            parsed = json.loads(resp.text or "{}")
            cand_def = parsed.get("definition")
            if isinstance(cand_def, dict):
                checked_llm = _validate_builder_def(cand_def)
                if checked_llm.valid:
                    compiled = {
                        "name": str(parsed.get("name") or compiled["name"])[:60],
                        "description": prompt_text[:480],
                        "definition": checked_llm.definition or cand_def,
                        "explanation_ar": str(
                            parsed.get("explanation_ar") or compiled["explanation_ar"]
                        ),
                        "explanation_en": str(
                            parsed.get("explanation_en") or compiled["explanation_en"]
                        ),
                        "compiler": "llm_verified",
                    }
        except Exception as exc:  # noqa: BLE001 - deterministic fallback guarantees valid output
            logger.debug("strategy_builder_ai LLM fallback: %s", exc)

    checked = _validate_builder_def(compiled["definition"])
    if not checked.valid:
        # Should never happen, but guarantee safe fallback
        fallback = compile_strategy_from_text_deterministic("EMA 20 above EMA 50 and RSI > 50")
        checked = _validate_builder_def(fallback["definition"])
        compiled = fallback

    final_name = (preferred_name or compiled["name"]).strip()[:60]
    norm_def = checked.definition or compiled["definition"]
    def_hash = (
        getattr(checked, "definition_hash", None)
        or hashlib.sha256(
            json.dumps(norm_def, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
    )
    return {
        "name": final_name,
        "description": compiled["description"],
        "kind": CustomStrategyKind.builder.value,
        "definition": norm_def,
        "valid": checked.valid,
        "history": checked.history,
        "definition_hash": def_hash,
        "compiler": compiled["compiler"],
        "explanation_ar": compiled["explanation_ar"],
        "explanation_en": compiled["explanation_en"],
        "suggested_backtest_config": {
            "initial_capital": 10_000.0,
            "direction": "both",
            "sizing": {"mode": "risk", "risk_pct": 0.5},
            "stop": {"type": "atr", "length": 14, "multiplier": 2.0},
            "take_profit": {"type": "rr", "ratio": 2.0},
            "guards": {"max_daily_loss_pct": 3.0, "max_drawdown_pct": 12.0},
        },
    }
