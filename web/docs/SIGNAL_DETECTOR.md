# Signal BS Detector (كشف التوصيات الوهمية والمضللة)

Route `/signal-detector` (sidebar: Research → Signal detector, shortcut `g v`). Works in `demo` and `api` mode.

A user pastes a trade signal from a Telegram channel (Arabic, English, or mixed, up to 800 characters). Extraction is strictly separated from deterministic risk math so the AI model never invents or computes risk numbers. Educational risk analysis only, not financial advice.

## Modes

| Mode | Where | What |
| --- | --- | --- |
| `api` | `src/services/api/signalDetectorApi.ts`, `src/services/schemas/signalDetector.ts` | Single call to `POST /api/v1/ai/signal-detector` (`docs/signal-detector.md`). The backend performs LLM extraction, strict schema + grounding checks, fallback to its deterministic parser when needed, live XAU/USD lookup, and the 7-rule audit. The response is validated with `SignalDetectorResponseSchema` (Zod) and rendered with `meta.method`, `meta.note`, `meta.live_price_source`, and `meta.live_price_at`. |
| `demo` | `src/services/demo/signalDetector.ts`, `src/domain/signalDetector.ts` | Local TypeScript deterministic rule parser and pure arithmetic audit against the simulated XAU/USD quote, plus 4 quick-test presets. |
| UI | `src/features/signalDetector/SignalDetectorPage.tsx` | Score gauge (`0–100`), verdict badge, SL vs. TP1 bar, live XAU/USD pill, structured red-flag cards, method/price-source metadata, and Arabic (`dir="rtl"`) / English (`dir="ltr"`) explanation. |

## Scoring Rules (Starts at 100)

XAU/USD point scale: `1.00 USD = 100 points` (`10 pips`, `1 point = 0.01 USD`).

| Rule | Points | Severity |
| --- | --- | --- |
| Missing, open, or trailing stop loss (`MISSING_STOP_LOSS`) | -40 | Critical |
| Inverted price logic (`INVERTED_LEVELS`) | -50 | Critical |
| Beginner risk-to-reward trap (`risk_reward_ratio < 1.0`, `RR_TRAP`) | -35 | High risk |
| Artificially wide stop loss (`sl_points > 500`, `WIDE_STOP_LOSS`) | -20 | Warning |
| Stale entry (`> 15.00 USD` / `1,500 points` from live XAU/USD, `STALE_ENTRY`) | -25 | Warning |
| Hype / scam phrases (`HYPE_PHRASE`) | -10 each (max -30) | Warning |
| Pure promotional advertisement (`PURE_ADVERTISEMENT`) | -45 | Critical |

Verdicts: `PROFESSIONAL_SETUP` (`>= 75`), `HIGH_RISK_CAUTION` (`45..74`), `LIKELY_BS_TRAP` (`< 45`).
