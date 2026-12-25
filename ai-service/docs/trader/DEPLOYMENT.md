# Deploying the trader scoring engine

How the engine in `app/trader/` is served inside ai-service, what it needs at run time, and what
it changes outside its own folders. Engine `trader-eval/0.7`, report schema v3. The served
artifacts are frozen by SHA-256 in [freeze_E8.md](freeze_E8.md).

## 1. How it is served

**Route.** `POST /v1/trader/evaluate`, registered in `app/main.py` by two lines (decision 68):
the import of `app.trader.api.router` and `app.include_router(trader_router)`. It runs in the same
uvicorn process as the rest of ai-service (`Dockerfile`: `uvicorn app.main:app`, port 8001).

**Request.**
- `multipart/form-data` with exactly one field, `file`: an MT5 History Report, `.html` or `.xlsx`.
- Query parameters, both optional:
  - `lang`: `en` (default) or `ar`, the narrative's language;
  - `narrative`: `auto` (default: the language model when configured, else the template) or
    `template`.
  Any other query parameter is refused.

**Response.**
- `200`: the report JSON, **schema v3**
  ([report_v3.schema.json](../../app/trader/analysis/schema/report_v3.schema.json)), sent with
  `Content-Encoding: gzip` (fixed `mtime`, so identical input gives identical bytes) and
  `Cache-Control: no-store`. Top-level sections: header, input_summary, data_quality, rules,
  daily_metrics, profile, trades, other_symbols, candles, insufficient_evidence, features,
  detectors, trader_type, scores, weak_points, what_if, narrative, engine.
- Refusals: `{"detail": {"reason": ..., "message": ...}}` with a reason code:

| Status | Reason | When |
|---|---|---|
| 400 | `invalid_request` | not multipart, not exactly one `file` field, or an invalid query parameter |
| 413 | `limit_exceeded` | an upload-safety limit: file over 20,000,000 bytes, XLSX over 80,000,000 bytes uncompressed, ratio over 100, over 100 zip entries, over 200,000 rows or 100 columns |
| 422 | `unsupported_file` | not a readable MT5 History Report in a supported profile |
| 503 | `time_budget_exceeded` | the analysis ran past its 60 s budget |
| 500 | `internal_error` | anything else; no detail is returned and only the exception type is logged |

Limits and budget: `[upload]` in [rules_v1.toml](../../app/trader/config/rules_v1.toml).

**Stateless.** The upload is read into memory only: the body is streamed with a size cap and the
multipart form is split in `api.py`, because Starlette's form parser spools a file over 1 MB to a
temporary file. Nothing about the trader is written, stored or logged. Each request is analysed
on its own; the engine keeps no history between requests. Logged-in access, rate limit and daily
quota are not part of the route (an open item for the team).

**Time limits.**
- The whole analysis: 60 s (`time_budget_seconds`), checked between its stages.
- The language model (narrative_v1.1, E6b): 20 s a call, at most 2 calls (one regeneration),
  30 s of language-model time a request, the regeneration only with at least 10 s of it left, and
  no call when less than 30 s of the report's budget is left. The 878-trade history takes about
  20 s without the model; the mocked worst case with the model is 34.1 s.

**Template fallback.** The narrative is written by the language model only when `GEMINI_API_KEY`
is set and `narrative=auto`. Every number in the model's text is checked against the report; a
rejected text is regenerated once, then the template is used. Without a key, on a timeout, an
error, two rejections or too little time, the fixed template in the requested language answers.
`narrative.source`, `narrative.fallback_reason` (`no_key`, `template_only`, `timeout`,
`llm_error`, `rejected`, `rejected_twice`, `time_budget`) and `narrative.model` say which.
Only report numbers are sent to the model, never the file, the trader's name or account.
Details: [narrative.md](narrative.md).

**Price guard (E8a2).** With 10 or more closed trades and price coverage below 0.90, or no price
source, the report withholds the outcome score, the final score with its band and grade, the
confidence and the model-explanation weak points (reason `prices_unavailable`, with the
coverage). The rule score, trader type (with a note), detectors, money weak points and what-if
stay. Details: [final_test.md](final_test.md).

**Prices at serving time (step E12).** Three modes, chosen by `TRADER_PRICE_SOURCE`
(section 5): unset, the development export only (as before E12); `backend`, the team's REST
endpoint (Amendment 2); `hybrid`, the export up to its last bar and the backend after it. OFF by
default. **Without a working price source, a served report for a history with 10 or more trades
has its outcome and final scores withheld by the guard.**

## 2. Environment variables (names only)

| Name | What it does | Needed at serving time |
|---|---|---|
| `GEMINI_API_KEY` | Enables the language-model narrative (the team's google-genai client, `app/agent/llm.py`). Never logged. | No. Without it the template answers (`fallback_reason: no_key`). Needed for the model-written text; a production key is needed for real traffic (the free key's daily quota stopped the E6b run after 13 of 187 calls). |
| `GEMINI_MODEL` | The team's default Gemini model name. | No (the team default applies). |
| `TRADER_NARRATIVE_MODEL` | Names a different model for the trader narrative only. | No (falls back to `GEMINI_MODEL`). |
| `TRADER_ANALYSIS_PRIVATE_DIR` | Folder of the pinned FxPro GOLD M1 export (development and evaluation). | No. Without it there are no candles: candle-dependent parts say unavailable and the price guard withholds the scores (section 1). In `hybrid` mode it holds the pinned export the backend extends (section 5). |
| `TRADER_PRICE_SOURCE` | Price-source mode: unset (as before E12), `backend` or `hybrid` (section 5). | No. Unset, empty, any other value or a mode whose settings are missing: the behaviour before E12, with the reason logged (names only). |
| `TRADER_CANDLES_BASE_URL` | The backend's address without `/api/v1` (for example `https://triad.blog`). HTTPS with a verified certificate; plain HTTP only for a loopback host. | Only for `backend` and `hybrid`. |
| `TRADER_CANDLES_API_KEY` | A `market:read` API key, sent only in the `X-API-Key` header. Secret: never logged, never in a report or an error. | Only for `backend` and `hybrid`. |
| `TRADER_CANDLES_INSTRUMENT_ID` | The gold instrument's UUID in the backend. | No. Without it the instrument is looked up once per request. |

`EXPLAIN_LLM_TIMEOUT_SECONDS` belongs to the team's `/v1/explain` and is not read by the trader
narrative (its timeouts are in `narrative_v1.toml`). No other variable is read by `app/trader/`.

## 3. Packaging

The `Dockerfile` copies `pyproject.toml` and `app/` (the build context is `ai-service/`, and
`.dockerignore` keeps `app/` whole) and installs the package with `pip install .`, a regular
(non-editable) install. Such an install carries only the data files that
`[tool.setuptools.package-data]` lists.

**Fixed in step E11.** Until then the list named `app.config`, `app.catalog` and `app.agent` only,
so a wheel held every `app/trader/*.py` file but none of the 28 data files of `app/trader`, and in
the image `POST /v1/trader/evaluate` failed at its first step (no calendar found). With the
owner's approval (a team-file change beyond decision 68) one entry was added:

```toml
"app.trader" = ["analysis/schema/*", "config/*", "data/calendar/*", "data/calendar/.gitattributes",
                "models/*", "models/.gitattributes"]
```

It covers the four folders of `app/trader` that hold non-.py files: the report schemas, the
configs (score, rules, narrative, price pin), the calendar and the model files. `*` skips dot
files, so the two `.gitattributes` files are named. Every data path in `app/trader` is built from
the module's own location (`Path(__file__)`), so the files are found in an installed package.

**Checked:** a wheel built offline from a copy outside the repository holds all 28 files;
installed into a fresh virtual environment and run from a folder outside the source tree, the
route returned a valid schema-v3 report for a synthetic report (no private folder: the price
guard withheld the outcome and final scores, template narrative). `tests/trader/test_packaging.py`
builds the wheel in a temporary folder and fails if any non-.py file of `app/trader` is missing;
it skips where setuptools is not installed (the ai-service development environment has none).

## 4. Changes outside the trader folders

Trader-owned folders: `ai-service/app/trader/`, `ai-service/tests/trader/`,
`ai-service/tools/trader_synth/`, `ai-service/docs/trader/`, and `trader-analysis/`.

Against `origin/ai/trader-analysis-parser` and against `origin/main` (local copies, step E10),
exactly two team files differ:

| File | Change | Allowed by |
|---|---|---|
| `ai-service/app/main.py` | +2 lines: import the trader router and include it | decision 68 |
| `ai-service/pyproject.toml` | +6 lines: the optional extras `trader-notebooks` (matplotlib, nbformat, nbclient, ipykernel) and `trader-train` (lightgbm, scikit-learn), with their comments; no run-time dependency added | decision 68 |
| `ai-service/pyproject.toml` | +2 lines: the `app.trader` package-data entry (section 3) | the owner, step E11 (beyond decision 68; for Amendment 5) |

The local `main` branch (661c460, 2026-12-03) is older than `origin/main`; every other file that
differs from it differs between it and `origin/main` too, i.e. it comes from team pull requests
already merged, not from this branch.

`trader-analysis/` differs from `origin/ai/trader-analysis-parser` by the E1 "Moved" note in its
README (8f8d19c) and the removal of the stopped entry-quality model (58d1ec3, 881480e).

## 5. Price sources (step E12, Amendment 2)

Code: [backend_candles.py](../../app/trader/market/backend_candles.py); the route's
`default_sources()` calls its `request_sources` for each request (a post-test change, recorded in
[freeze_E8.md](freeze_E8.md), step E12). Tests: `tests/trader/test_backend_candles.py` (a fake
backend on 127.0.0.1; no test reaches the real one).

**Modes and precedence.** Read for each request:

1. `TRADER_PRICE_SOURCE` unset or empty: exactly the behaviour before E12. The pinned export when
   `TRADER_ANALYSIS_PRIVATE_DIR` is set (report source name `fxpro export`), else no candles
   (`none`).
2. `backend`: the backend only (`team backend`). Needs `TRADER_CANDLES_BASE_URL` and
   `TRADER_CANDLES_API_KEY`; `TRADER_ANALYSIS_PRIVATE_DIR` is not read for candles.
3. `hybrid`: for each requested window, the minutes up to the end of the export's last bar come
   from the export, exactly as before; only the minutes after it are asked of the backend
   (`fxpro export + team backend`). Needs the pinned export in `TRADER_ANALYSIS_PRIVATE_DIR`, the
   URL and the key.
4. Any other value, a missing setting, a URL that is not HTTPS (plain HTTP only for a loopback
   host) or one with credentials, a query or a fragment: rule 1, and a warning names the setting
   (once per process). An instrument id that is not a UUID is logged and looked up instead.

The export is built and checked against its SHA-256 once per process (as before); a backend
source is new for each request and keeps its bars in memory for that request only (no disk
cache, nothing about the trader stored or logged).

**Requests.** `GET {base}/api/v1/market/instruments/{id}/candles` with `timeframe=1m`,
`closed_only=true`, `start` and `end` in UTC, `limit=5000` and the key in `X-API-Key`. Bars are
fetched in blocks of three UTC days; contiguous missing blocks are fetched as one range,
paginated from just after the last bar returned. Two one-bar requests per upload give the
backend's first and last closed bar. Without `TRADER_CANDLES_INSTRUMENT_ID` the instrument is
looked up once per request with `GET /api/v1/market/instruments?q=XAU&source=fxpro`, keeping the
one FxPro instrument whose symbol is `XAU/USD` or `XAUUSD` (the backend stores the feed as
`fxpro:XAU/USD`, so a search for `XAUUSD` alone finds nothing); zero or two matches mean every bar
is missing.

**Budget and cap.** 8 s of fetching per upload, counted from the first request (one request waits
at most 4 s; a timeout is retried once), and at most 250,000 bars per upload (50 full pages).
Reason: the route's limit is 60 s, the narrative needs 30 s of it left before it calls the
model, and an 878-trade history with prices took about 19 s to compute (evaluate 2.2 s, 500
bootstrap resamples 16.2 s), which leaves about 10 s. An 878-trade history spread over 408 days
needs about 417,000 bars, so it can only be partly covered: the guard then decides.

**Failures.** A 401, 403, 404, 422, 429 (no waiting loop) or any other status, a timeout after
its retry, a TLS or network error, a malformed answer, the cap or the budget stops the fetching
for the rest of the request. Nothing is raised to the user: what was not fetched is missing.

**Coverage (what the price guard sees).** A trade counts as covered only when its own span lies
inside the backend's first and last closed bar, every block it touches was fetched completely,
and no block in the engine's 16-day hourly lookback before it failed. **A failed or partial fetch
therefore counts as not covered**, and with 10 or more trades and coverage below 0.90 the guard
withholds the outcome and final scores. An empty series (no bars at all) covers nothing.

**Missing spread.** The backend's spread is the time-weighted mean ask minus bid of the minute;
backfilled bars carry none (`null`). The engine's existing rule is used: `null` becomes a spread
of 0, which the context checks treat as "no spread" (C05 answers `not_assessable_no_spread`, and
the spread history leaves such bars out). For such bars the context checks in
`app/trader/context/after.py`, `app/trader/market/quotes.py` and `app/trader/market/offset.py`
take the ask as equal to the bid (a sell's path and fill, the quote, the offset match).
**Scores are not affected:** the v3 features never read a bar's spread (a sell's ask is the bid
plus the configured `reference_spread`, 0.26). Note also that the export's spread is the lowest of
the minute, the backend's the mean.

**Recommended production mode: `hybrid`.** The export gives the long history the backend does not
hold (the backfill covers at most 400 days); the backend gives the recent minutes the export does
not. Refresh the export from MT5 from time to time so the backend part stays short. To update the
pin: put the new export in the private folder, compute its SHA-256
(`python -c "from pathlib import Path; from app.trader.market.fxpro_csv import file_sha256; print(file_sha256(Path('<private-dir>/<file>')))"`),
and set `file` and `sha256` in `app/trader/config/price_export.toml`. That file is in the freeze
manifests, so a re-pin is a change after the test: it needs the owner's approval and a new
post-test freeze entry, as step E12's.

**The key.** Keys belong to an ordinary account: the backend has no service accounts. Create one
on the web app's settings page (API keys section, scope `market:read`). A trader account may hold
2 keys at up to 60 requests a minute; analyst and expert accounts 5 keys at up to 300. Production
should use a dedicated team account with the analyst or expert role, whose key is set directly in
ai-service's server settings (`TRADER_CANDLES_API_KEY`) and never sent to anyone.

**What only an admin can do:** turn the cTrader feed on (`CTRADER_ENABLED` in the server's `.env`,
a manual edit), run the backfill (`POST /api/v1/admin/feeds/ctrader/backfill`, at most 400 days),
give an account the analyst or expert role, and revoke any key.

**Not wired yet:** no backend, web or mobile code calls `POST /v1/trader/evaluate`.

**Smoke test against the real backend (step E12 Part D, 2026-12-25; read only, 10 requests,
aggregates only).**

- **Instrument:** exactly one match, `fxpro:XAU/USD`, price basis bid. First closed bar
  2025-10-26 22:00 UTC, latest 2026-12-24 18:39 UTC (checked 2026-12-25 11:36 UTC, a holiday):
  the cTrader feed is live. No null spreads among the 3,184 bars of the last three days.
- **Against the pinned export, 2026-12-23 (UTC):** 1,380 bars on each side, all 1,380 matched
  minute by minute, no null spread. Median absolute difference 0.03 (open), 0.02 (high), 0.03
  (low), 0.03 (close); largest 0.80, 0.25, 0.15, 0.81. Median spread 0.22 on the backend (mean of
  the minute) against 0.15 in the export (lowest of the minute).
- **The demo revenge persona (40 trades), engine run twice:**

  | | Export (CSV) | `backend` |
  | --- | --- | --- |
  | Price coverage | 1.00 | 0.05 |
  | Guard | scores shown | withheld |
  | Final score, grade | 39.61, D (no band: too few trading days) | withheld |
  | Top trader type | revenge, 0.448 | overtrader, 0.602 |
  | Fetch | none | 8.02 s, 6 requests, 5,260 bars, stopped at the budget |

  **Finding:** the backend answered about one request every 1.3 s, so the 8 s budget ran out
  after 6 requests (the lookup, the two bounds and three pages), well before the persona's
  roughly 17,000 bars. The guard then withheld the scores, as designed, and without price
  features the trader type changed. With the backend at this speed, `backend` mode does not cover
  even a short history inside the budget; `hybrid` asks the backend only for the minutes after
  the export, which is the recommended mode for this reason too. Setting
  `TRADER_CANDLES_INSTRUMENT_ID` saves one request per upload.
