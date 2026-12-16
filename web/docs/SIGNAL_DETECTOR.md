# Signal BS Detector (كشف التوصيات الوهمية والمضللة)

Route `/signal-detector` (sidebar: Research → Signal detector, shortcut `g v`). Works in `demo` and `api` mode.

A user pastes a trade signal from a Telegram channel (Arabic, English, or mixed, up to 800 characters). The feature separates structured extraction from deterministic risk math so the AI model never invents or computes risk numbers. Educational risk analysis only, not financial advice.

## 3-Stage Grounded Pipeline

| Stage | Where | What |
| --- | --- | --- |
| 1. Extraction & Schema | `src/services/schemas/signalDetector.ts`, `src/services/api/signalDetectorApi.ts`, `src/services/demo/signalDetector.ts` | Turns messy text into `ExtractedSignal` (`symbol` normalized to `XAUUSD`, `direction`, `entry_price`, `entry_zone`, `stop_loss`, `take_profits`, `has_open_or_trailing_sl`, `hype_phrases`, `is_pure_advertisement`) validated by Zod and grounded against the raw text. |
| 2. Deterministic Audit | `auditSignal` in `src/domain/signalDetector.ts` | Pure TypeScript arithmetic on `ExtractedSignal` and the live XAU/USD quote (`useLiveQuotes`). Zero React or network dependencies. |
| 3. Bilingual UI | `src/features/signalDetector/SignalDetectorPage.tsx` | Score gauge (`0–100`), verdict badge, SL vs. TP1 bar, live XAU/USD pill, structured red-flag cards, and Arabic (`dir="rtl"`) / English (`dir="ltr"`) explanation. |

**API mode**: calls the existing backend LLM endpoint `POST /api/v1/ai/chat` (one unit of daily chat quota). The reply is accepted only if it is valid JSON passing `ExtractedSignalSchema` **and** every price and hype phrase appears in the pasted message (`parseModelReply`). Any error or hallucination cleanly falls back to the deterministic rule parser (`extractSignal`).

**Demo mode**: deterministic rule parser only, plus 4 quick-test presets anchored to the live XAU/USD quote.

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
