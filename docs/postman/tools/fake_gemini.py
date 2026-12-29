"""A stand-in for the Gemini API, so capture_examples.py records chart image analysis without a
key or a paid call. Start it, then start the backend with

    GEMINI_API_KEY=fake CHART_VISION_BASE_URL=http://localhost:8765

It answers ``generateContent`` with a fixed analysis of ``samples/chart_sample.png`` in the
requested language, and ``is_chart: false`` for an image of one colour
(``samples/not_a_chart.png``). A request without an image is the AI assistant chat
(docs/ai-chat.md): it answers a fixed text in the language asked for (a TRIAD one when the
prompt carries TRIAD context). A ``<message>`` without an image is the Signal BS Detector
(docs/signal-detector.md): the capture's gold signal gets a grounded extraction, any other
message one with an invented stop loss (so the backend falls back to its rules). It never sees
a real key.

    python docs/postman/tools/fake_gemini.py [--port 8765]
"""

from __future__ import annotations

import argparse
import base64
import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

TEXTS = {
    "en": {
        "pattern": ("ascending channel", "Higher lows since 2381 and higher highs since 2390."),
        "rsi": "about 64, rising",
        "summary": "Price broke above the 2397 range high and is making higher highs. A "
        "pullback that holds above 2397 would keep the uptrend likely; a close back under it "
        "would weaken it.",
        "reasoning": ["Higher lows since 2381", "Break of the 2397 range high"],
        "warnings": ["No volume visible on the chart"],
    },
    "ar": {
        "pattern": ("قناة صاعدة", "قيعان صاعدة منذ 2381 وقمم صاعدة منذ 2390."),
        "rsi": "حوالي 64 وصاعد",
        "summary": "اخترق السعر قمة النطاق عند 2397 ويصنع قمماً أعلى. ارتداد يبقى فوق 2397 يجعل "
        "استمرار الصعود مرجّحاً، والإغلاق دونها يضعفه.",
        "reasoning": ["قيعان صاعدة منذ 2381", "اختراق قمة النطاق عند 2397"],
        "warnings": ["لا يظهر حجم التداول على الشارت"],
    },
}


CHAT = {
    "en": "Today gold mostly follows the **US dollar** and US yields:\n\n"
    "- A weaker dollar usually lifts gold; a stronger one weighs on it.\n"
    "- The **Fed minutes** on Wednesday can move both.\n"
    "- News sentiment on the platform is slightly positive this week.\n\n"
    "Watch the levels on the chart before acting, and keep your risk small.",
    "ar": "البيتكوين يتأثر اليوم بأمرين أساسيين:\n\n"
    "- **شهية المخاطرة** في الأسواق وحركة الدولار.\n"
    "- أخبار صناديق الـ ETF، ومزاج الأخبار على المنصة إيجابي قليلاً هذا الأسبوع.\n\n"
    "راقب مستويات الدعم والمقاومة على الشارت قبل أي قرار، واجعل مخاطرتك صغيرة.",
}


# a question with TRIAD context (triad_setup_id / triad_at): explains the signal from its SHAP why
TRIAD_CHAT = {
    "en": "This is TRIAD's **demo forward test**, not advice.\n\n"
    "TREND bought at 13:42 because its score, **0.71**, cleared the 0.60 threshold by 0.11:\n\n"
    "- **Yesterday's move** (0.84 daily ATRs) pushed the score up the most (+0.21).\n"
    "- The **4h EMA slope** added +0.12.\n"
    "- Price being far above the session VWAP argued against it (-0.05).\n\n"
    "SHAP shows what moved the model's score, not what will happen next.",
    "ar": "هذا **اختبار تجريبي** لـ TRIAD على حساب ديمو، وليس نصيحة.\n\n"
    "في تلك الدقيقة درس TREND صفقة بيع ورفضها: نتيجته **0.41** بقيت دون العتبة 0.46 بفارق 0.05.\n\n"
    "- **خبر أمريكي مهم خلال ساعة** خفّض النتيجة أكثر من غيره (-0.14).\n"
    "- حركة الأمس دعمت البيع قليلاً (+0.09).\n\n"
    "قيم SHAP تشرح نتيجة النموذج، ولا تتنبأ بالسعر.",
}


# the Signal BS Detector's capture body (spec.py, signal_detector): every value is in the text
SIGNAL = {
    "symbol": "XAUUSD",
    "direction": "BUY",
    "entry_price": 4120,
    "entry_zone": None,
    "stop_loss": 4105,
    "take_profits": [4126, 4135],
    "has_open_or_trailing_sl": False,
    "hype_phrases": ["مضمونة 100%", "VIP"],
    "is_pure_advertisement": False,
}


def signal_extraction(text: str) -> dict:
    if "@ 4120" in text:
        return SIGNAL
    # an invented stop loss: refused by the backend's grounding check
    return {
        **SIGNAL,
        "direction": "SELL",
        "entry_price": None,
        "stop_loss": 4999,
        "take_profits": [],
        "hype_phrases": [],
    }


def analysis(language: str, is_chart: bool) -> dict:
    if not is_chart:
        return {"is_chart": False}
    t = TEXTS[language]
    return {
        "is_chart": True,
        "symbol_guess": "XAU/USD",
        "timeframe_guess": "15m",
        "trend": "up",
        "trend_strength": 0.68,
        "patterns": [{"name": t["pattern"][0], "confidence": 0.6, "description": t["pattern"][1]}],
        "support_levels": [2381.0, 2397.0],
        "resistance_levels": [2408.0],
        "indicators_seen": [{"name": "RSI(14)", "reading": t["rsi"]}],
        "idea": {
            "action": "buy",
            "confidence": 0.55,
            "entry": 2406.0,
            "stop_loss": 2398.0,
            "take_profit": 2422.0,
            "risk_reward": 9.9,  # recomputed by the backend: 2.0
            "entry_low": 2403.0,
            "entry_high": 2407.0,
        },
        "last_candle": {"open": 2404.2, "high": 2407.1, "low": 2403.5, "close": 2406.0},
        "price_axis": [
            {"price": 2380.0, "y": 0.86},
            {"price": 2400.0, "y": 0.47},
            {"price": 2420.0, "y": 0.08},
        ],
        "summary": t["summary"],
        "reasoning": t["reasoning"],
        "warnings": t["warnings"],
    }


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - http.server API
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        parts = [p for c in body.get("contents", []) for p in c.get("parts", [])]
        text = " ".join(p.get("text", "") for p in parts)
        language = "ar" if "Requested language: ar" in text else "en"
        image = next((p["inlineData"] for p in parts if "inlineData" in p), None)
        is_chart = True
        if image is not None:
            data = image["data"] + "=" * (
                -len(image["data"]) % 4
            )  # the SDK sends url-safe, unpadded
            pixels = Image.open(io.BytesIO(base64.urlsafe_b64decode(data))).convert("RGB")
            is_chart = any(lo != hi for lo, hi in pixels.getextrema())
        if image is None and "<message>" in text:  # the Signal BS Detector
            reply, tokens = json.dumps(signal_extraction(text), ensure_ascii=False), (640, 88)
        elif image is None:  # the assistant chat: plain text
            chat_language = "ar" if "Answer language: Arabic" in text else "en"
            texts = TRIAD_CHAT if "TRIAD context." in text else CHAT
            reply, tokens = texts[chat_language], (1180, 96)
        else:
            reply = json.dumps(analysis(language, is_chart))
            tokens = (1612, 412 if is_chart else 9)
        answer = {
            "candidates": [
                {
                    "content": {
                        "role": "model",
                        "parts": [{"text": reply}],
                    },
                    "finishReason": "STOP",
                }
            ],
            "usageMetadata": {
                "promptTokenCount": tokens[0],
                "candidatesTokenCount": tokens[1],
                "thoughtsTokenCount": 238,
                "totalTokenCount": tokens[0] + tokens[1] + 238,
            },
            "modelVersion": "gemini-3.6-flash",
        }
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args: object) -> None:
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=8765)
    port = parser.parse_args().port
    print(f"fake Gemini on http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
