# TRIAD explain — contract `triad-explain/0.1` (frozen 2026-12-02, accepted by Yazan the same day)

One request per chart analysis on the website / app. The backend's vision model only **identifies** the chart
(symbol, timeframe, last candle); the backend aligns that candle to its own M1 feed and sends the exact UTC time.
**Every number in the answer comes from TRIAD** (its M1 bars and models). The LLM only phrases it and never decides:
on `NO_TRADE` it must not suggest an entry. Everything is labelled demo / forward test.

Code: `scripts/triad_explain_server.py` (the HTTP service), `scripts/triad_explain.py` (builds the response),
`scripts/triad_why.py`, `src/tsr/live/chart.py`, `src/tsr/live/why.py`. Samples: `docs/explain-samples/` (real 2025 bars,
models of 2026-11). Tests: `tests/test_explain_server.py`.

**Running it on the VPS** (fourth window of `vps/start_triad.bat`, auto-restart): `https://162.35.107.117:8443/explain`.
`.env`: `TSR_EXPLAIN_KEY=tx_…` (made on the VPS, given to the backend privately) and `TSR_EXPLAIN_ALLOW=187.127.76.76`;
without them it refuses to start. TLS: `scripts/triad_explain_cert.py --ip 162.35.107.117` makes a self-signed
certificate; `vps/explain_cert.pem` goes to the backend (verify with it, e.g. `verify="explain_cert.pem"`), the key stays
on the VPS (git-ignored). Windows firewall: inbound TCP 8443 from 187.127.76.76 only. Log: `data/live/explain.log`
(one line per request: IP, status, verdict or error, ms, chart_analysis_id). `GET /health` (same key) lists the models.

## 1. Transport

| Item | Rule |
|---|---|
| Endpoint | `POST https://162.35.107.117:8443/explain` (self-signed certificate, see above); `GET /health` |
| Auth | `X-API-Key: tx_…`, one key, held only by the backend server; separate from the push key |
| Network | IP allow-list: the backend server only (Windows firewall + the reverse proxy) |
| Timeout | backend gives up after 20 s and falls back to its own levels engine, saying so |
| Rate | ≤ 10 requests/min from the backend; TRIAD runs **one at a time** (CPU is shared with the live bots); a second concurrent request waits ≤ 5 s, then `429` |
| Body | JSON, UTF-8, ≤ 8 KB |

**VPS safety (TRIAD side, the one exception to "nothing comes in", BACKEND_PUSH.md §2):** the explain service is its own
process, read-only: it reads M1 bars and TRIAD's open positions from the MT5 terminal and the model files; it never writes
the EA bridge files, never sends orders, never touches the live services' state. If it crashes, trading is unaffected.

## 2. Request

```json
{
  "schema": "triad-explain/0.1",
  "chart_analysis_id": "6f1c…",
  "symbol": "XAUUSD",
  "timeframe": "M15",
  "last_candle": {"open_utc": "2025-11-28T10:00:00Z", "open": 4166.26, "high": 4173.88, "low": 4165.32, "close": 4171.9},
  "range_start_utc": "2025-11-25T10:15:00Z",
  "lang": "ar"
}
```

- `symbol`: `XAUUSD` (or `GOLD`). Anything else → `422 unsupported_symbol` (backend uses its own engine).
- `timeframe`: `M1 M5 M15 M30 H1 H4`. `last_candle.open_utc` must be on a candle boundary.
- `last_candle`: the **backend's** candle from its fxpro M1 feed after it matched the screenshot (send only when that
  alignment succeeded). TRIAD re-checks it against its own bars (§4).
- Range (start → end of the last candle): `M1` ≤ 6 h, `M5` ≤ 24 h, `M15` and above ≤ 3 days.
- `lang`: `ar` or `en`; both labels are always in the response, this only picks the default.

## 3. Response `200`

| Field | Meaning |
|---|---|
| `verdict` | `SIGNAL` = a TRIAD brain opened a signal inside the last candle; else `NO_TRADE` |
| `signals_now` | those signals: brain, side, score, threshold, top 8 SHAP factors (EN + AR meaning) |
| `open_positions` | TRIAD's open GOLD positions (brain, side, entry, stop, opened_utc), read from MT5 by magic; `null` offline |
| `context` | price, NY time, session; volatility (H1 / D1 ATR, today's range, expected range today); trend and momentum; all 10 TRIAD levels nearest first with $ distance and broken-today flags; next USD high-impact release |
| `conditions` | TRIAD's own trigger rules near price: "a 1-minute candle CLOSES above / below X" → would it be a candidate, and the LEVELS / TREND score if it happened now + top 4 factors. `kind: triad_trigger_condition`: a description of the engine, **not an entry suggestion** |
| `range.brains.<BRAIN>` | the important moments only: every `signal` in the range (top 3 factors; top 8 for the last candle), the 3 closest `near_misses` (best rejected candidates: score, gap to threshold, top 3 factors), and a `summary` (signals, candidate minutes without a signal, blocked minutes, closest gap) |
| `alignment` | TRIAD's candle, $ differences, tolerance, whether the candle is complete |
| `label`, `disclaimer` | `demo / forward test`; disclaimer text in EN and AR |
| `latency_ms` | build time on the VPS (≈ 2 s for 6 h of M1, ≈ 5 s for 3 days of M15 on the test machine) |

Size: ≈ 20–30 KB on a quiet range, up to ≈ 75 KB for 3 busy days (many signals). Units: prices in $, scores in the
brain's unit (`expected_net_R` for TREND / SWARM, win probability for LEVELS), times in UTC ISO and NY `HH:MM`.

## 4. Errors

| HTTP | `error` | When | Backend does |
|---|---|---|---|
| 400 | `bad_schema`, `missing_field`, `bad_candle_time` | malformed request | log, fallback |
| 401 | `bad_key` | key missing or wrong | alert |
| 404 | `no_bars` | TRIAD has no bars for that candle (market closed, outside its data) | fallback |
| 409 | `alignment_failed` | TRIAD's candle differs by > $1 close or > $2 high / low; body has both candles | fallback, keep the case |
| 422 | `unsupported_symbol`, `unsupported_timeframe`, `range_too_long` | outside §2 | fallback |
| 429 | `busy` | another request running > 5 s, or > 10 / min | fallback |
| 5xx / timeout | — | service down | fallback |

Error body: `{"schema": "triad-explain/0.1", "chart_analysis_id": …, "error": "<code>", "http": <n>, "detail": …}`.

## 5. Rules for the explanation text (backend prompt)

```
You explain TRIAD, an automated gold (XAUUSD) engine running as a DEMO / FORWARD TEST. Say so.
Input: a triad-explain/0.1 JSON computed by TRIAD from its own data. Use only its numbers and levels; never invent
levels, patterns, indicators or news.
1. Verdict first. SIGNAL: say which brain, side, score vs threshold, and the top 3-5 SHAP factors in plain words.
   NO_TRADE: say TRIAD has no trade at this candle. Do NOT suggest an entry, a direction, a stop or a target.
2. Where price is: nearest TRIAD levels above / below with $ distance, trend and momentum, volatility vs normal,
   next high-impact USD release if within a few hours.
3. conditions = TRIAD's own rules ("a 1-minute close above X would make a buy candidate; its score now would be S vs
   threshold T"). Present them as how the engine works, not as advice; say the score is an estimate for this moment.
4. Recent moments from range: signals, and the closest near misses with why they stayed below the threshold.
SHAP shows what moved the model's score; it is not causality and not a forecast. No promises, no sizing advice.
Answer in the requested language (meaning_ar for Arabic). Short sections, prices to 2 decimals.
```

## 6. Storage (backend)

`triad_explain` next to `triad_events`, keyed by `chart_analysis_id`: the extraction JSON, the request sent, TRIAD's
response or error, the resolved time, latency. Deleted with the analysis or the user. Used to review cases.

## 7. Versioning

`0.1` is frozen: fields may be **added** in 0.1.x; renaming or removing a field or changing a meaning makes it `0.2`.

## 8. Decided with Yazan (2026-12-02)

- `conditions` are **hidden on NO_TRADE** by the site: it shows only that there is no trade and the explanation, no price
  thresholds near the current price. TRIAD still returns the section (shown with SIGNAL, kept for review).
- Vision: the free NVIDIA model via OpenRouter (its use is logged by NVIDIA, not linked to identity; accepted because
  the images are public chart screenshots), Gemini as fallback. Backend's choice.
- Open: Fadi sends 5-10 real gold screenshots with the right answer (symbol, timeframe, last candle OHLC + UTC);
  HTTP service and `open_positions` built 2026-12-02 (`scripts/triad_explain_server.py`).
