# Signal BS Detector (كشف التوصيات الوهمية والمضللة)

`POST /api/v1/ai/signal-detector` (JWT): a user pastes a trade signal from a Telegram channel
(Arabic, English or mixed, at most 800 characters) and gets a credibility score out of 100, a
verdict, red flags and an explanation in Arabic and English. One contract for the web and the
mobile app. Stateless: no table, no migration, nothing stored. Educational risk analysis only,
not financial advice.

Code: `backend/app/signal_detector/audit.py` (rules, parser, grounding, score: pure),
`service.py` (model call, fallback, live price), route `backend/app/api/v1/signal_detector.py`,
schemas `backend/app/schemas/signal_detector.py`. Tests: `backend/tests/test_signal_detector_audit.py`
(Elias's 25 reference cases from the web, same expected values) and `test_signal_detector.py`
(the endpoint; the model is a fake). The logic is a port of Elias's
`web/src/domain/signalDetector.ts` (branch `e/signal-detector`): same rules, weights, regular
expressions and wording, so both give the same answer for the same message.

## Request

```json
{ "text": "XAUUSD BUY @ 4120\nSL: 4118\nTP1: 4126", "live_price": null }
```

- `text`: 1–800 characters, not blank.
- `live_price` (optional, > 0): the XAU/USD price the entry is compared with. Null: the latest
  1-minute close of the platform's XAU/USD (`CTRADER_INSTRUMENT`), as the AI chat uses. When
  the message is about another symbol (e.g. `EURUSD`) and no `live_price` is sent, no live price
  is used (the gold price says nothing about it) and `meta.note` says so.

422: empty, blank or longer than 800 characters, `live_price <= 0`, unknown keys. 401 without a
login. The model never causes a 5xx.

## How it works

1. **Extraction.** The AI assistant's model (`AI_LLM_PROVIDER`: the hosted model, then Gemini;
   temperature 0, JSON answer) copies the signal's fields out of the message: `symbol`,
   `direction`, `entry_price`, `entry_zone`, `stop_loss`, `take_profits`,
   `has_open_or_trailing_sl`, `hype_phrases`, `is_pure_advertisement`. The prompt is the web's
   (`service.SYSTEM_PROMPT`). The answer is used only when it matches the strict schema (a price
   as a string is refused) **and** every price and hype phrase in it is written in the message.
   Otherwise the deterministic rule parser reads the message: model off
   (`AI_CHAT_ENABLED=false` or no key), the daily quota used up, a model error or timeout, not
   JSON, off schema, or an invented value. `meta.method` is `model` or `rules`; `meta.note`
   says why the rules were used.
2. **Audit.** Pure arithmetic on the extraction and the live price; no model. XAU/USD scale:
   1.00 USD = 100 points (10 pips; 1 point = 0.01 USD).

| Rule (flag code) | Points | Severity |
|---|---|---|
| Missing, open or trailing stop loss (`MISSING_STOP_LOSS`) | -40 | critical |
| Inverted levels for the direction (`INVERTED_LEVELS`) | -50 | critical |
| Risk-to-reward below 1 (`RR_TRAP`) | -35 | high |
| Stop loss wider than 500 points (`WIDE_STOP_LOSS`) | -20 | warning |
| Entry more than 15.00 USD (1,500 points) from the live price (`STALE_ENTRY`) | -25 | warning |
| Hype / scam phrase (`HYPE_PHRASE`) | -10 each, at most -30 | warning |
| Pure advertisement, no entry, stop or target (`PURE_ADVERTISEMENT`) | -45 | critical |

Information flags (0 points): `NO_DIRECTION`, `NO_TAKE_PROFIT`, `ENTRY_FROM_LIVE_PRICE` (no
entry in the message: distances are measured from the live price). Score = 100 minus the
penalties, kept in 0–100. Verdict: `PROFESSIONAL_SETUP` ≥ 75, `HIGH_RISK_CAUTION` 45–74,
`LIKELY_BS_TRAP` < 45. The explanation is built only from the computed numbers and flags.

**Quota.** When the model is asked it takes one unit of the assistant's daily quota
(`AI_CHAT_DAILY_LIMIT_<ROLE>`, `GET /ai/chat/quota`); a failed call gives it back. With no unit
left the rules still answer. Rate-limit cost: `AI_CHAT_COST`. Logged: method, model, score,
verdict, latency; never the message.

## Response

```json
{
  "extraction": {
    "symbol": "XAUUSD", "direction": "BUY", "entry_price": 4120.0, "entry_zone": null,
    "stop_loss": 4118.0, "take_profits": [4126.0], "has_open_or_trailing_sl": false,
    "hype_phrases": [], "is_pure_advertisement": false
  },
  "metrics": {
    "entry_reference": 4120.0, "entry_source": "entry", "sl_points": 200.0, "tp1_points": 600.0,
    "risk_reward_ratio": 3.0, "risk_reward_formatted": "1 : 3.00", "live_price": 4120.5,
    "live_price_deviation": -0.5, "live_price_deviation_points": 50.0
  },
  "flags": [],
  "credibility_score": 100,
  "verdict": "PROFESSIONAL_SETUP",
  "explanation": { "en": "Professional setup: credibility score 100 out of 100. …", "ar": "…" },
  "meta": {
    "method": "model", "model": "gemini-2.5-flash", "note": null,
    "live_price_source": "market", "live_price_at": "2026-12-28T14:05:00Z"
  },
  "disclaimer": "Educational risk analysis only, not financial advice."
}
```

A flag: `{"code", "severity", "penalty", "title": {"en", "ar"}, "en", "ar"}`.
`meta.live_price_source`: `request`, `market` or null (no live price: the stale-entry rule is
skipped); `meta.live_price_at`: the candle time when it came from the market.

## For the apps

- Web: replace the `POST /ai/chat` call plus the local grounding and audit with this endpoint
  (`api` mode); the demo mode can keep the TypeScript parser.
- Mobile: call this endpoint and render the response; no logic in the app.
