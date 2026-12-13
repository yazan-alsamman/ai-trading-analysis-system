# Chart image analysis with Gemini (Y14)

A logged-in user uploads a screenshot of a price chart and gets a structured, checked analysis:
- trend, patterns, support and resistance, indicators seen;
- an idea (buy, sell or wait, with a confidence);
- a short summary in Arabic or English.

With `AI_LLM_PROVIDER=hosted` a hosted open-weight model (OpenRouter) analyses the image first
and Gemini is the fallback: see `docs/ai-providers.md`.

It is an educational aid and **not financial advice**: every result carries a fixed disclaimer
added by the backend.

**Code:** `backend/app/vision/`
- `images.py`: upload checks and re-encoding;
- `gemini.py`: the model call;
- `schemas.py`: the result and its checks;
- `service.py`: duplicates, quota, storage, history;
- `prompts/chart_v5.md`: the prompt (older versions are kept for the rows they produced).

The API is `app/api/v1/chart_analysis.py`, and the table is `chart_analyses` (migration 0023).
It runs in the backend only; ai-service is not involved.

## 1. Flow

1. **Feature check.** The feature must be on: `GEMINI_API_KEY` is set and
   `CHART_ANALYSIS_ENABLED=true`. Otherwise every endpoint answers 503 `not_configured`, and
   the rest of the platform is unaffected.
2. **Upload checks**, on one dedicated thread per API worker so the event loop never waits:
   - the type comes from the **magic bytes** (PNG, JPEG, WebP), never from the header or file
     name; anything else is 415;
   - at most `CHART_IMAGE_MAX_BYTES` (5 MB), else 413;
   - at least 200 × 200 px, and at most 40 Mpx **before decoding** (a decompression bomb is
     never decoded; Pillow's own `MAX_IMAGE_PIXELS` guard is set to the same value), else 422.
3. **Re-encoding with Pillow:**
   - the EXIF orientation is applied, the image is converted to RGB, and the longest side is
     scaled to at most 1568 px;
   - every metadata entry (EXIF, ICC, text) is dropped;
   - it is sent as PNG, or as a quality-90 JPEG when the PNG would be over 1 MB.
4. **Duplicates.** The same user, image (SHA-256 of the upload), language and hints within
   24 h returns the stored result (`cached: true`), with no model call and no quota.
5. **Slot.** At most `CHART_ANALYSIS_MAX_CONCURRENT` (1) analyses run at a time per API worker,
   so 2 for the backend. A request waits up to 10 s for a slot, then gets 503 `busy` with
   `Retry-After: 10`, and no quota is taken.
6. **Quota.** One unit of the daily quota is taken (Redis, per user per UTC day). When it is
   used up: 429 with `Retry-After` = seconds to 00:00 UTC. If the request is cancelled before a
   result is stored (the client or a proxy hung up) the unit is given back. If the client gave
   up but the server finished, the result is stored and counted: sending the same image again
   (step 4) or `GET /analysis/chart-image` (history) returns it without a new unit. Both nginx
   layers wait 150 s for this route, so a client should wait about 150 s too.
7. **Gemini.** The official `google-genai` SDK, async (`client.aio.models.generate_content`),
   with one client per process.
   - The image goes first (`Part.from_bytes`), then the request text (language and hints).
   - Structured output: `response_mime_type="application/json"`,
     `response_schema=ModelChartAnalysis`, temperature 0.2, and the versioned prompt as the
     system instruction.
   - `response.parsed` is validated again with Pydantic. Free text is never parsed.
8. **Checks by code.** See §2. The disclaimer is added in the requested language.
9. **Storage.** The row is stored and returned.

## 2. Result schema

| Field | |
|---|---|
| `is_chart` | false: the image is not a price chart. Every other field is empty, the API answers 422 `not_a_chart`, and the call **counts** against the quota |
| `symbol_guess`, `timeframe_guess` | only from visible text, else null |
| `trend`, `trend_strength` | `up` / `down` / `sideways`, and 0–1 |
| `patterns` | `[{name, confidence 0–1, description}]` |
| `support_levels`, `resistance_levels` | numbers, only when the price axis is readable |
| `indicators_seen` | `[{name, reading}]` |
| `idea` | `{action: buy/sell/wait, confidence 0–1, entry, stop_loss, take_profit, risk_reward}`, with every price nullable |
| `summary` | 2–4 sentences in the requested language |
| `reasoning`, `warnings` | lists of strings |
| `disclaimer` | fixed per language, **added by the backend** |

Checks by code (`schemas.finalize`). These never reject a whole result:
- confidences and `trend_strength` are clamped to 0..1;
- non-positive or non-finite prices are dropped;
- the idea's prices must be on the right side: for a buy, stop < entry < target; for a sell,
  target < entry < stop. Otherwise the three prices are dropped and a warning is added;
- `risk_reward` is **computed** from the kept prices (|target − entry| / |entry − stop|), never
  taken from the model.

### Example (English)

`POST /api/v1/analysis/chart-image` (multipart: `image=@xau15m.png`, `language=en`,
`symbol=XAU/USD`, `timeframe=15m`) returns 200:

```json
{
  "id": "6f1c…", "created_at": "2026-10-27T09:12:44Z", "status": "ok", "language": "en",
  "symbol_hint": "XAU/USD", "timeframe_hint": "15m",
  "model": "gemini-3.6-flash", "prompt_version": "chart_v4",
  "image": {"sha256": "9b2e…", "bytes": 412337, "width": 1920, "height": 1080, "mime": "image/png"},
  "result": {
    "is_chart": true, "symbol_guess": "XAU/USD", "timeframe_guess": "15m",
    "trend": "up", "trend_strength": 0.7,
    "patterns": [{"name": "ascending triangle", "confidence": 0.62,
                  "description": "Flat resistance near 2412 with higher lows since 2385."}],
    "support_levels": [2385.0, 2396.5], "resistance_levels": [2412.0],
    "indicators_seen": [{"name": "RSI(14)", "reading": "about 61, rising"}],
    "idea": {"action": "buy", "confidence": 0.55, "entry": 2413.0, "stop_loss": 2403.0,
             "take_profit": 2433.0, "risk_reward": 2.0},
    "summary": "Price is making higher lows under a flat resistance at 2412. A close above it would make a continuation likely; until then the range holds.",
    "reasoning": ["Higher lows since 2385", "RSI above 50 and rising"],
    "warnings": ["Few candles visible to the left of the pattern"],
    "disclaimer": "This is an automated analysis for educational purposes only, not financial advice. Trading decisions and their risks are yours alone."
  },
  "error": null,
  "usage": {"input_tokens": 1830, "output_tokens": 640, "latency_ms": 4210},
  "cached": false
}
```

### Example (Arabic)

The same image with `language=ar`. Only the texts change; enums and numbers stay as they are:

```json
{
  "status": "ok", "language": "ar",
  "result": {
    "is_chart": true, "trend": "up", "trend_strength": 0.7,
    "patterns": [{"name": "مثلث صاعد", "confidence": 0.62,
                  "description": "مقاومة أفقية قرب 2412 مع قيعان صاعدة منذ 2385."}],
    "idea": {"action": "buy", "confidence": 0.55, "entry": 2413.0, "stop_loss": 2403.0,
             "take_profit": 2433.0, "risk_reward": 2.0},
    "summary": "السعر يصنع قيعاناً صاعدة تحت مقاومة أفقية عند 2412. الإغلاق فوقها يجعل استمرار الصعود مرجّحاً، وحتى ذلك يبقى النطاق قائماً.",
    "reasoning": ["قيعان صاعدة منذ 2385", "مؤشر RSI فوق 50 وصاعد"],
    "warnings": ["عدد الشموع الظاهرة قبل النموذج قليل"],
    "disclaimer": "هذا التحليل آلي ولأغراض تعليمية فقط، وليس نصيحة مالية. قرار التداول ومخاطره عليك وحدك."
  }
}
```

## 3. Endpoints (`/api/v1/analysis/chart-image`, JWT users)

| Method | Path | |
|---|---|---|
| POST | `` | multipart: `image` (required), `language` (`ar`/`en`; default: the user's notification-preferences language, else `ar`), `symbol` and `timeframe` hints. Synchronous: returns the stored analysis. Costs `RATE_LIMIT_EXPENSIVE_COST` units of the per-minute rate limit |
| GET | `` | your history, newest first, `limit` (≤ 100) and `offset` → `{items, total, limit, offset}` |
| GET | `/quota` | `{limit, used, remaining, resets_at}` (UTC day) |
| GET | `/{id}` | one of your analyses; 404 for anyone else's |
| DELETE | `/{id}` | 204; 404 for anyone else's. The quota is not given back |

**Errors** (`detail = {code, message, …}`). None of them is ever a 500.

| Status | `code` | When |
|---|---|---|
| 413 | `image_too_large` | over `CHART_IMAGE_MAX_BYTES` (Nginx refuses over 6 MB first) |
| 415 | `unsupported_image` | not PNG, JPEG or WebP by its bytes |
| 422 | `image_too_small`, `image_too_many_pixels`, `invalid_image` | the checks above (no quota) |
| 422 | `not_a_chart` | the model says it is not a chart (counted; `analysis_id` given) |
| 422 | `blocked`, `empty_answer`, `invalid_answer`, `could_not_analyse` | a blocked or safety answer, an empty or invalid structured answer, or a 4xx from the model (counted) |
| 429 | `quota_exceeded` | daily quota used up; `Retry-After` |
| 503 | `not_configured` | no key, the feature off, or the key refused by Google |
| 503 | `busy` | no free slot within 10 s; `Retry-After: 10` (no quota) |
| 503 | `model_busy`, `model_unavailable`, `timeout` | 429 or 5xx after 2 retries with backoff, a network error, or no answer within `CHART_VISION_TIMEOUT_SECONDS`; `Retry-After: 30`. The quota unit is given back and the row is stored as `error` |

## 4. Quotas, limits and cost

| Setting | Default | |
|---|---|---|
| `CHART_ANALYSIS_DAILY_LIMIT_TRADER` | 5 | analyses per UTC day |
| `CHART_ANALYSIS_DAILY_LIMIT_ANALYST` | 20 | |
| `CHART_ANALYSIS_DAILY_LIMIT_EXPERT` | 20 | |
| `CHART_ANALYSIS_DAILY_LIMIT_ADMIN` | 100 | |
| `CHART_ANALYSIS_MAX_CONCURRENT` | 1 | in flight per API worker (2 workers: 2) |
| `CHART_IMAGE_MAX_BYTES` | 5242880 | 5 MB; Nginx allows 6m on this route only, with a 60 s read timeout |
| `CHART_VISION_TIMEOUT_SECONDS` | 45 | the whole call, retries included |

A duplicate within 24 h is free. `not_chart` and refused answers count, because the model ran.
Service failures (503) do not.

**Cost per call (estimate).**
- Tokens: one image of at most 1568 px (on the order of 1,000–1,600 input tokens), plus the
  prompt (about 700), plus the JSON answer and the model's thinking (about 500–1,000 output
  tokens). `output_tokens` stores the answer plus the thinking, as both are billed.
- At Google's listed prices for Gemini 3.6 Flash:
  - the introductory rate until 31 Dec 2026 ($0.75 input / $3.75 output per 1M tokens) gives
    about **$0.003–0.005 per call**;
  - the standard rate from 1 Jan 2027 ($1.50 / $7.50) gives about **$0.006–0.010 per call**.
- At these rates, 100 traders using their full 5 a day comes to about $1.5–5 a day.
- Check the current rates on https://ai.google.dev/gemini-api/docs/pricing. Every row stores
  `input_tokens` and `output_tokens`, and `/admin/system/status` sums the last 24 h.

## 5. Prompt versioning

The system instruction is `backend/app/vision/prompts/<version>.md`; today that is `chart_v5`.
Every row stores `prompt_version`. A change to the wording is a **new file** (`chart_v5.md`)
and a new `PROMPT_VERSION` in `gemini.py`, never an edit of an old one, so stored results
always say which prompt produced them.

The `chart_v1` rules:
- analyse only what is visible;
- never invent an unreadable price (use null);
- keep confidences calibrated, and prefer `wait` with a low confidence when the chart is
  unclear;
- say "high-probability" or "likely", never "guaranteed";
- answer in the requested language;
- set `is_chart=false` for anything that is not a price chart;
- do not add a disclaimer (the backend adds it).

`chart_v2` (2026-12-02) adds two things so the web app can draw the answer on the screenshot:
- `idea.entry_low` / `idea.entry_high`: the entry zone the model reads (a buy or sell idea
  only). Kept only when low < high, the entry is inside and the stop and target are outside
  on the right sides; otherwise the zone alone is dropped with a warning. Yazan decided on
  2026-12-02 to show it for this feature, labelled as the model's own reading, not a signal.
- `price_axis`: two or three labelled axis values with their height in the image (`y`, 0 =
  top, 1 = bottom). Kept only with two or more ticks, a higher price always higher in the
  image and at least 10% of the height between the first and last tick. The browser fits a
  line through them and draws support, resistance, the entry zone, stop and target on the
  image the user just uploaded (it never leaves the browser again). When the axis is unusable,
  or for an older analysis whose image is gone, the same levels are drawn on a plain price
  scale. Positions on the image are approximate and the UI says so.
- The 24 h duplicate cache only reuses a row made with the current prompt version.

`chart_v3` (2026-12-02): on a real TradingView screenshot `chart_v2` read the axis but gave no
levels (rule 3 "never invent a price" made the model too shy). Now the model reads
`price_axis` first (it is also the 4th key of the schema, so it is written before the levels),
must give at least one support and one resistance from the visible swing lows/highs whenever
the axis is readable (a height between two labels is read, not invented), and gives a zone to
watch for `wait` (entry, stop and target stay null).

### The engine (2026-12-02)

Yazan's call: the numbers should come from the platform, not from the vision model's guess.
After the model's answer is checked, `app/vision/engine.py` looks for the same chart in the
platform's own data:

1. The model's (or the user's) symbol and timeframe are matched to an active instrument
   (`XAUUSD`, `XAU/USD`, `OANDA:XAUUSD`, `XAUUSDm`, and the broker names `GOLD`, `GOLD#`, `GOLDm` all match `XAU/USD`; real feeds first:
   fxpro, binance, twelvedata) and to a stored timeframe (`M5` -> 5m, `30m` -> 15m, `W` -> 1d).
2. Alignment, as in Fadi's triad-explain/0.1 draft (2026-12-02): never analyse misaligned
   data. The prompt asks the model for the OHLC of the last candle (`last_candle`, read from
   the legend; `chart_v5` asks for it first, before the axis, with the TradingView legend as
   the example, after nemotron returned none on a real TradingView screenshot). 5m and 15m
   bars are built from our 1m candles, so the bar still forming (usually the screenshot's last
   candle) is there too. Among our bars of the last 3 days (7 for 1d), the newest whose close is within
   0.03% of the price (about $1 on gold) and whose high and low are within twice that is the
   screenshot's last candle, and the 300 bars up to it are used. Otherwise `engine_skipped`
   says why (`not_covered`, `no_last_candle`, `no_alignment`, `error`) and the model's reading
   is shown. One exception (Yazan, 2026-12-02): for gold, when the model could not read the
   last candle at all, the screenshot is taken as current and our newest bar is used
   (`engine.alignment = "latest"`, said in the reasoning and on the page; no open setup is
   shown for it).
3. Trend from EMA 20/50 and the slow EMA's move over 50 bars in ATRs; ATR 14; support and
   resistance from swing pivots (extreme of 3 bars on each side, plus the window's high and
   low), merged within 0.35 ATR, the nearest level then the nearest levels touched twice, up
   to three a side.
4. The idea is an open setup of the AI engine for that instrument (state ARMED / ACTIVE),
   else an open TRIAD setup (when this user may read TRIAD), and only when the matched bar is
   among our newest three (a current screenshot). Otherwise it is `wait` with no zone and no
   prices: without an engine setup nothing suggests an entry (Fadi's rule). Its `confidence`
   is null: the engine gives no probability. The text says rule-based and not a
   recommendation. This is the interim until TRIAD's own explain endpoint exists, and stays as
   the fallback after it.

The result then has `levels_source = "engine"`, `engine` (instrument, timeframe, bars, last
bar time, last close, ATR, where the idea came from) and `model_reading` (the model's own
trend, levels, idea and summary). Otherwise it stays `levels_source = "model"`. Any error in
the engine is logged and the model's answer is kept. The web draws the engine's levels on the
screenshot through the model's `price_axis`, so placement is still approximate while the
prices are exact.

### TRIAD explain (triad-explain/0.1, 2026-12-02)

For a gold chart that the engine **matched** to one of our bars (never on the `latest`
fallback), the backend also asks TRIAD's `POST <TRIAD_EXPLAIN_URL>/explain` on the VPS for the
engine's own reading (contract: ai-service/triad/docs/TRIAD_EXPLAIN.md; code:
`app/services/triad_explain.py`). The vision model only identified the chart; every number in
`result.triad` comes from TRIAD.

- Sent: `XAUUSD`, timeframe `M1 M5 M15 M30 H1 H4` (1d is not covered), **our** matched bar as
  `last_candle` (`open_utc` + OHLC from the fxpro feed), the longest range TRIAD takes (M1 6 h,
  M5 24 h, M15 and above 3 days), the answer language. Header `X-API-Key: tx_…`
  (`TRIAD_EXPLAIN_KEY`, not the push key).
- 20 s timeout (`TRIAD_EXPLAIN_TIMEOUT_SECONDS`), at most `TRIAD_EXPLAIN_PER_MINUTE` (10) calls a
  minute from this server; TRIAD itself answers one at a time.
- `result.triad`: `verdict` (`SIGNAL` / `NO_TRADE`) on the last candle, the signals in it with
  their top SHAP factors (English and Arabic meaning), price, session, TRIAD's nearest levels,
  the next USD high-impact release, the range's signals and closest near misses, and TRIAD's
  disclaimer in the answer language. Labelled demo / forward test.
- `conditions` (TRIAD's trigger rules near price) are shown only with a `SIGNAL`; on `NO_TRADE`
  they are left out (Yazan, TRIAD_EXPLAIN.md §8). They stay in the stored response.
- Any failure keeps the levels engine's answer and fills `result.triad_skipped`: `off` (no URL
  or key), `not_gold`, `unsupported_timeframe`, `not_aligned`, `busy` (429 or over our minute
  limit), `timeout`, `unavailable` (5xx, network), `no_bars`, `alignment_failed` (409: TRIAD's
  candle differs by more than $1 close or $2 high/low), `rejected` (other 4xx; a 401 is logged
  as an error), `bad_response`.
- Every call is stored in `triad_explain` (migration 0029): the model's identification
  (symbol, timeframe, last candle), the request, TRIAD's answer or error, the candle time and
  the latency, one row per analysis, deleted with it (and so with the user). For reviewing
  cases with Fadi.

- **Plain text first** (Yazan, 2026-12-02): `result.triad.text` is a short paragraph in the
  analysis language, written by the language model from TRIAD's numbers only (OpenRouter, then
  Gemini, like the assistant; prompt `app/services/prompts/triad_chart_text_v1.md`, Fadi's
  contract §5) within `TRIAD_EXPLAIN_TEXT_TIMEOUT_SECONDS` (60, Yazan; Nginx and the clients wait up to 150 s
  for a chart analysis because of it). The model never sees
  conditions on `NO_TRADE`. When no model answers, `app/services/triad_text.py` writes one or
  two sentences from the same data (`text_source`: `llm` or `template`). The page shows the
  text, and the signals, SHAP factors, levels and near misses behind a collapsed "تفاصيل".
- **Drawn on the chart** (web, `chartLevels.ts` `triadLevelsOf`): TRIAD's 6 nearest levels as
  dotted lines labelled `TRIAD <code>` (PDH, ASL, H4L, ...), and with a `SIGNAL` the level whose
  close-through triggers it as a solid `TRIAD buy/sell trigger` line. On `NO_TRADE` no trigger
  and no entry is drawn. TRIAD's contract has no entry, stop or target prices, so none are drawn
  for it; the zone and levels of our engine are drawn as before.

**Connection (2026-12-02).** `https://162.35.107.117:8443` (Fadi's VPS). Its certificate is
self-signed, so it is **pinned**: `TRIAD_EXPLAIN_CA_FILE=/app/app/certs/triad_explain.pem` (in
the backend image) is the only certificate trusted for this call, with the IP checked against
its SAN; SHA-256 `B5:52:32:01:A2:EF:27:F3:20:CC:AE:38:F7:6A:01:12:C0:81:79:2F:55:79:86:C4:8A:8C:6C:F2:EA:DA:E1:CA`
(a test checks the file against it). TLS verification is never turned off. TRIAD lets only our
server (187.127.76.76) in, and wants `X-API-Key` on `GET /health` as well as on `/explain`.
The deploy writes the URL and CA file into `/opt/trading/.env` when missing, and the key from
the GitHub secret `TRIAD_EXPLAIN_KEY` (never printed). A new certificate from Fadi: replace the
file and the fingerprint in the test, then deploy.

**Model id.** `CHART_VISION_MODEL` (`gemini-3.6-flash`). To see the ids a key can use, run this
locally, never at startup in production:
`python -c "from google import genai; print([m.name for m in genai.Client(api_key='…').models.list()])"`

## 6. Privacy

- **Images are never stored.** Only the SHA-256 of the upload, its size, dimensions and type
  are kept, with the result, the hints and the token counts.
- The re-encoded image (no metadata) is sent to Google's Gemini API for this one call, under
  Google's API terms. Users should not upload screenshots that show account numbers or personal
  data.
- Logs carry the model, token counts, latency, attempts and `is_chart`; never the image, its
  base64 or the key. The SDK's own loggers are kept at WARNING.
- A user can delete any of their analyses (`DELETE /{id}`), and deleting the user deletes them
  all (`ON DELETE CASCADE`).

## 7. Memory (measured)

The backend container has two API workers. It was measured locally from the production image,
with 2 workers and a fake Gemini that answers after 2 s: 3 rounds of **4 parallel uploads of
3000 × 2000 noisy JPEGs, 4.5 MB each** (the worst case under 5 MB).

| Version | cgroup peak | OOM kills at 544m |
|---|---|---|
| first version (PNG always, decoding on the default thread pool) | 744 MiB (at 1g) | **2 workers killed** |
| final: one image thread per worker, in-place Pillow steps, JPEG above 1 MB, one analysis per worker | 508 MiB, 479 MiB anonymous (at 544m) | 0 |

- An idle backend is about 296 MiB, about 175 MiB per worker.
- One analysis adds about 40 MiB to a worker: decoding about 10, the SDK import 13, the call
  about 15.
- The heavy uploads add about 190 MiB at the peak. The load test's normal API peak was
  400 MiB, so the backend `mem_limit` goes from **544m to 640m (+96m)**, which leaves room for
  both at once. The sum of all limits goes from 3424 MiB to **3520 MiB** (about 45% of the
  7.8 GB host).

## 8. How to enable it on the server

1. In GitHub, go to **Settings → Secrets and variables → Actions → New repository secret**.
   Name it `GEMINI_API_KEY` and paste the key from https://aistudio.google.com/apikey.
2. Merge to `main` (or **Actions → Deploy → Run workflow**). The step "Gemini API key into
   .env" masks the key and writes it into `/opt/trading/.env` **only if it is missing or
   empty**; an existing value is never overwritten.
   - With no secret, it prints `GEMINI_API_KEY not set in GitHub: skipped` and the deploy goes
     on.
   - The next step's `up -d` runs with the new image tag, which recreates the backend so it
     reads the key. Nothing else needs a restart.
3. Check that `GET /api/v1/admin/system/status` shows `"chart_analysis": {"enabled": true,
   "model": "gemini-3.6-flash", …}`. While it shows `"enabled": false`,
   `"disabled_reason": "GEMINI_API_KEY is not set"`, the feature is off, which is not an error.
4. Smoke test as any user: `GET /api/v1/analysis/chart-image/quota` returns 200. Then one
   `POST` with a chart screenshot returns `status: ok`.

**To rotate the key:** the deploy never overwrites a value, so either edit `GEMINI_API_KEY=`
in `/opt/trading/.env` by hand and recreate the backend, or empty it and run Deploy with the
new secret. **To turn the feature off without removing the key:** set
`CHART_ANALYSIS_ENABLED=false` and recreate the backend.

## 9. The fake Gemini (development and CI only)

`tools/fake_gemini/fake_gemini.py` stands in for Google in the end-to-end suite
(`backend/tests_e2e/test_11_chart_analysis.py`). **CI never calls Gemini.**

- **How the backend reaches it.** `CHART_VISION_BASE_URL` (empty by default, so Google) is
  passed to the official SDK as `HttpOptions(base_url=...)`. The SDK, the request it builds (the
  image, the request text, the response schema, the key in the `x-goog-api-key` header) and the
  parsing of the answer stay the real ones; only the host changes. No dependency override and no
  test-only code path in the backend.
- **What it answers.** `POST /{version}/models/{model}:generateContent`: a one-colour image is
  `is_chart: false`; anything else is a chart with a fixed buy idea, in the language the request
  text asks for. `POST /_fake/mode {"mode": "ok" | "429" | "500" | "blocked"}` changes the
  answer, `GET /_fake/requests` lists what it received (model, language, image size, and whether
  the key came in the header; never the key or the image), `POST /_fake/reset` starts again.
- **Why it never reaches production.** It is a compose service with the profile `fake-gemini`
  in `docker-compose.yml` only (no published port), it is not in
  `infra/deploy/docker-compose.prod.yml`, and `CHART_VISION_BASE_URL` is empty in
  `.env.example`. The e2e job sets it, and a dummy `GEMINI_API_KEY`, in its own `.env` only.
- **Locally:** `docker compose --profile fake-gemini up -d fake-gemini`, then in `.env`
  `CHART_VISION_BASE_URL=http://fake-gemini:8002` and any non-empty `GEMINI_API_KEY`, and
  recreate the backend.
