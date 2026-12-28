# Postman collection

The whole REST API in one Postman collection: **every endpoint**, each with a saved example
response (captured from a real run) plus its main error cases, tests on every request, and
automatic login/refresh.

| File | |
|---|---|
| `AI-Trading-Platform.postman_collection.json` | The collection (Postman v2.1) |
| `environments/Production.postman_environment.json` | The VPS: `http://187.127.76.76:8080` |
| `environments/Local.postman_environment.json` | Docker Compose: `http://localhost` (use `http://localhost:8000` for a bare uvicorn) |
| `tools/` | Generator: `spec.py` (the requests), `capture_examples.py`, `build_collection.py`, `fake_gemini.py` and `fake_lightotp.py` (local stand-ins for Gemini and LightOTP) |

## Use it

1. Postman → **Import** → the collection and both environments.
2. Select an environment and fill in `user_email` / `user_password` (and `admin_email` /
   `admin_password` for the Admin folder; `user_phone` only to try the WhatsApp code requests,
   which send a real message). Secrets stay in your local Postman: never commit
   filled-in environments.
3. Send any request. The collection's pre-request script logs in, caches the access token
   until it expires and refreshes it with the refresh token; `/admin/*` requests (and the few
   others sent as the admin, such as **TRIAD → Create TRIAD push key**) use a separate admin
   token.

No account? Send **Auth → Register**: with `user_email` empty, the new account becomes the
collection's user. Some requests (sharing a workspace, publishing a strategy) need the analyst
role; for a trader they answer 403 and the runner skips what depends on them.

The formal contract is [`docs/api/openapi.json`](../api/openapi.json) (WebSocket:
[`asyncapi.yaml`](../api/asyncapi.yaml)). Swagger UI `/docs`, ReDoc `/redoc` and `/openapi.json`
answer on a local stack but are **off in production** unless `API_DOCS_ENABLED=true`, so use this
collection or the committed file against the VPS.

### بالعربي

استورد ملف الـ collection وملفّي الـ environments، اختر بيئة (السيرفر أو المحلي) واكتب بريدك
وكلمة المرور فقط؛ التوكن يُجلب ويُجدَّد تلقائياً. كل request فيه مثال response حقيقي وأمثلة
للأخطاء المهمة، ويمكن تشغيل الـ collection كاملة بالترتيب من الـ Runner.

## Structure

```
01 · Health                 09 · Backtests              17 · TRIAD
02 · Auth                   10 · Workspaces             18 · Experts & Subscriptions
03 · Users (me)             11 · API Keys               19 · Chat
     WhatsApp Number & OTP       Using an API key       20 · Expert Studio
04 · Market Data            12 · News                   21 · Notifications
     Chart Image Analysis   13 · Community              22 · Admin
     AI Assistant Chat      14 · Price Alerts                Users · Market Data · cTrader Feed
05 · Indicators             15 · Paper Trading               API Keys & Rate Limits
06 · Strategies & Signals   16 · Coach Simulator             AI Engine · News & Moderation
     Predictions                                             Subscriptions & Chat · Notifications
07 · Risk Management                                         WhatsApp Codes (OTP)
08 · Custom Strategies                                  23 · Realtime (WebSocket)
```

Folders are ordered for the **Collection Runner** / Newman: each folder creates what it needs,
uses it and deletes it again, and ids flow between requests through environment variables
(`instrument_id`, `workspace_id`, `backtest_id`, …). A 429 is waited out (`Retry-After`) and the
request is sent again. Postman v2.1 files cannot hold WebSocket requests, so folder 23 documents
`/ws/market` (URL, messages, chat events, close codes) for a **New → WebSocket** tab.

```bash
npx newman run docs/postman/AI-Trading-Platform.postman_collection.json \
  -e docs/postman/environments/Local.postman_environment.json \
  --working-dir docs/postman \
  --env-var user_email=you@example.com --env-var user_password='...' \
  --env-var admin_email=admin@example.com --env-var admin_password='...'
```

**Admin → Market Data → Import economic calendar CSV** uploads
[`samples/calendar_history_sample.csv`](samples/calendar_history_sample.csv). Newman resolves it
through `--working-dir docs/postman`; in the Postman app, pick the file again in the request's
**Body → form-data** tab (or set Postman's working directory to this folder). **Market Data →
Chart Image Analysis → Analyse chart image** uploads [`samples/chart_sample.png`](samples/chart_sample.png)
the same way. Chart analysis answers 503 `not_configured` on a server without `GEMINI_API_KEY` (Production
has one), and each new analysis takes one unit of your daily quota. **Market Data → Trader Report
Evaluation → Evaluate MT5 History Report** uploads [`samples/mt5_report_sample.xlsx`](samples/mt5_report_sample.xlsx)
(a synthetic FxPro demo account) the same way; it answers 503 `trader_unavailable` when ai-service
is not running.

Once HTTPS is live on `triad.blog` (`docs/https.md`), set the Production
environment's `base_url` to `https://triad.blog` and `ws_url` to
`wss://triad.blog`; until then it points at `http://187.127.76.76:8080`.

On production, Register, Admin and the create requests write real data (the calendar import adds
the sample's events, Activate AI model switches the active model, Backfill cTrader bars starts a real backfill, Analyse chart image makes a real, billed Gemini call): prefer Local for full runs.

## Updating after an API change

The JSON files are generated; edit `tools/spec.py`, never the collection by hand.

1. Add a `Req` for each new endpoint to `tools/spec.py` (in the folder where it belongs, in
   run order), with a realistic body, `captures` for ids that later requests need and
   `variants` for the important errors.
2. `cd backend && python ../docs/postman/tools/build_collection.py --check` lists every API
   route missing from `spec.py` (and stale ones).
3. Start a local stack with demo data (`seed-instruments`, `seed-demo-candles`, a Celery
   worker for backtests) and run
   `python docs/postman/tools/capture_examples.py --admin-email … --admin-password …`
   to refresh `tools/examples.json`. For the chart analysis and AI assistant chat examples, first start
   `python docs/postman/tools/fake_gemini.py` and run the backend with
   `GEMINI_API_KEY=fake CHART_VISION_BASE_URL=http://localhost:8765` (no key, no paid call).
   For the WhatsApp code (OTP) examples, also start `python docs/postman/tools/fake_lightotp.py`
   and set `LIGHTOTP_TOKEN=fake LIGHTOTP_BASE_URL=http://localhost:8766` (no real message).
4. `python docs/postman/tools/build_collection.py` writes the collection and environments;
   run Newman as above before committing.
