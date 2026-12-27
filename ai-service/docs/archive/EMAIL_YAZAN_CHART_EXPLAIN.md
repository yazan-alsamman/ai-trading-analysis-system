**To:** Yazan
**Subject:** Proposal: chart-image explanation on top of TRIAD (contract draft `triad-explain/0.1`)

Hi Yazan,

We'd like to add a feature to the app. A user uploads a gold chart screenshot and gets an explanation of every important
moment on it, grounded in our TRIAD engine (with SHAP reasons), not in an LLM's guess. This is a proposal and contract draft.
Nothing is built yet on our side, and the existing `triad-push/0.1` push is unchanged.

## 1. Pipeline

```
chart image (app)
  -> [backend] vision extraction model -> EXTRACTION JSON (section 2)
  -> [TRIAD]  align with our real M1 gold data (check last_candle), run the engine + SHAP for every moment -> ENGINE JSON (section 3)
  -> [backend] LLM gets image + ENGINE JSON -> analysis text (section 4)
  -> app
```

**The key rule:** the vision model only identifies the chart (symbol, timeframe, time window, last candle, user marks).
It never supplies prices or candles to the engine. TRIAD needs exact M1 data and a long history (H1 ATR, previous day,
5 days, Asia session, levels), and it reads those from its own data.

## 2. Extraction JSON (vision model output, backend -> TRIAD)

```json
{
  "extraction_ok": true,
  "symbol": "XAUUSD",
  "timeframe": "M15",
  "timezone_hint": "server UTC+2 | UTC | unknown",
  "visible_range": { "start": "2026-12-01 08:00", "end": "2026-12-02 14:45" },
  "last_candle": { "time": "2026-12-02 14:45", "open": 4182.3, "high": 4186.0, "low": 4179.8, "close": 4184.9 },
  "price_axis": { "min": 4120.0, "max": 4210.0 },
  "user_marks": [
    { "type": "hline", "price": 4200.0, "label": "resistance" },
    { "type": "arrow", "time": "2026-12-02 10:30", "price": 4165.0, "label": "entry?" }
  ],
  "indicators_visible": ["EMA 50", "RSI 14"],
  "user_question": "ليش طلع هون؟",
  "confidence": { "symbol": 0.98, "timeframe": 0.95, "time_axis": 0.80, "prices": 0.85 }
}
```

| field | why we need it |
|---|---|
| `symbol`, `timeframe` | what to analyse. TRIAD covers **gold only**; any other symbol gets "not covered by the engine". |
| `visible_range`, `timezone_hint` | which moments to analyse. The time zone is the hardest part to read from a screenshot. |
| `last_candle` | **the alignment key.** We match it against our data (e.g. close within about $1) to confirm the time and time zone. No match means we stop and return an error. We never analyse on misaligned data. |
| `price_axis` | sanity check only. |
| `user_marks`, `user_question` | lets the answer address the user's own lines and question. |
| `indicators_visible` | context for the text only. TRIAD does not use the user's indicators. |
| `confidence` | if `time_axis` or `symbol` is low, ask the user to confirm instead of guessing. |

Error shape from TRIAD: `{ "ok": false, "reason": "not_gold | no_alignment | low_confidence | out_of_data_range" }`.

## 3. Engine JSON (TRIAD -> backend), one item per candle of the image's timeframe

```json
{
  "t": "2026-12-02 10:30",
  "decision": "BUY | SELL | NO_TRADE",
  "brains": {
    "LEVELS": { "event": "break PDH", "score_pct": 3.1, "picked": true, "size": "1R" },
    "TREND":  { "candidates": 4, "best_score": 0.21, "threshold": 0.18, "picked": true },
    "SWARM":  { "candidates": 9, "best_score": 0.05, "threshold": 0.11, "picked": false }
  },
  "shap_top": [
    { "feature": "trend_h1",      "label": "ترند الساعة صاعد بقوة",   "effect": "+0.09" },
    { "feature": "day_range_rel", "label": "اليوم لسا ما استهلك مداه", "effect": "+0.05" },
    { "feature": "ahead_1",       "label": "قريب من قمة أمس",         "effect": "-0.03" }
  ],
  "context": {
    "levels_near": { "PDH": 4188.0, "PDL": 4151.2, "ASIA_H": 4176.5, "ROUND": 4175.0 },
    "atr_h1": 18.9,
    "day_range_used": 0.62,
    "news_next_60m": "USD CPI 15:30",
    "regime_alarm": "ON",
    "open_positions": { "long": 12, "short": 0, "cap": 30 }
  }
}
```

- Most moments have no trade. For those we return `NO_TRADE`, the reason (no event, or the best candidate was below the
  threshold), and the SHAP of the best candidate that was **not** taken, so the text can answer "why not here?".
- SHAP comes from LightGBM's built-in `pred_contrib` (no new library). `label` is a fixed Arabic text per feature, from a
  dictionary we provide.
- Times are UTC in our response. We also echo the time zone we resolved.

## 4. LLM rules (backend prompt)

1. Every number, level and direction comes from the ENGINE JSON. The image is only for visual description (shape of the
   move, where the user's lines are). The LLM does not invent levels.
2. **The LLM explains, it does not decide.** If TRIAD says `NO_TRADE`, the text must not suggest an entry. (We tested an
   LLM trading on its own judgement before: 53 trades, −2.3R.)
3. Arabic output: summary → why the engine entered or didn't → risks (news, nearby level, side cap) → what would change
   the picture.
4. Label the answer like the read endpoints: demo / forward test, not financial advice.

## 5. Open questions for you

1. **Where does the explain call run?** TRIAD runs on the VPS and today only pushes out. Options: (a) an inbound HTTPS
   endpoint on the VPS (`POST /explain`, X-API-Key, IP allow-list), or (b) a TRIAD "explain" worker next to the backend
   that has a copy of the data and models. What do you prefer?
2. Which vision model and which LLM will you use on the backend? We only need the extraction JSON above.
3. Rate and size limits: how many explain requests per minute and how long a visible range (we suggest at most 3 days of
   M15 per request)?
4. Should explain results also go to a table (`triad_explain` next to `triad_events`) for history and review?

Once you answer 1–4, we'll freeze `triad-explain/0.1` and build our side (alignment + per-moment engine + SHAP), first
offline on a few recent gold charts.

Thanks,
