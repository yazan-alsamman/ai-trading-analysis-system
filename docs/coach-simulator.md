# Trading coach simulator

A training mode: the user trades a historical gold market (the 2020 crash, the 2022 rate
crisis, ...) bar by bar on a virtual account, then gets a **score out of 100** computed by
rules and an **AI coaching report in Arabic**. No real money, no broker, and nothing about
today's market: the report only looks back at the scenario.

Code: `backend/app/sim/` (`scenarios.py`, `engine.py`, `scoring.py`, `report.py`,
`service.py`, `importer.py`), routes `backend/app/api/v1/sim.py`, tables `sim_candles` and
`sim_sessions` (migration 0030). Web: `web/src/features/coach/` (`/coach`). Tests:
`backend/tests/test_sim_engine.py`, `test_sim_scoring.py`, `test_sim_api.py`,
`web/src/services/api/coachApi.test.ts`.

Off by default: `SIM_COACH_ENABLED=false` until the scenario bars are imported on the server.

## Scenarios

Defined in `backend/app/sim/scenarios.py` (XAUUSD, times UTC). The briefing describes the
market at the start only, never what came after.

| key | window | difficulty |
|---|---|---|
| `gold-nfp-2024-08` | 2024-08-02 06:00 → 20:00 (one NFP day) | beginner |
| `gold-covid-2020-03` | 2020-03-09 → 2020-03-27 | advanced |
| `gold-ath-2020-08` | 2020-08-05 → 2020-08-14 | intermediate |
| `gold-ukraine-2022-02` | 2022-02-22 → 2022-03-11 | advanced |
| `gold-rates-2022-09` | 2022-09-12 → 2022-09-23 (CPI + FOMC) | intermediate |
| `gold-svb-2023-03` | 2023-03-09 → 2023-03-24 | intermediate |

Each starts with a 10,000 USD account, leverage 1:100, 1 lot = 100 oz, lots 0.01 to 20.
**Cost**: fixed at the fill, per lot the larger of 30 USD and the bar's spread × 100 oz, doubled
within 5 minutes of a high-impact USD release (MT5 keeps each minute's *minimum* spread, so
news minutes would look too cheap). A scenario shows `history_days` of bars before its start.

## Importing bars

The bars are broker data: they live in the server database only, never in this public
repository. Only bars inside a scenario window are kept (unless `--keep-all`).

```bash
# an MT5 "Export Bars" file (ai-service/tools/mt5/ExportHistory.mq5 with GOLD_name=GOLD),
# server time Europe/Athens for FxPro
python -m app.cli sim-import --file GOLDFX_M1_2018_2026.csv --source-tz Europe/Athens
# or a CSV with time,open,high,low,close[,spread] (UTC unless --source-tz; spread in USD),
# plain or .csv.gz, like Fadi's FxPro export (2020-2024, UTC open minute, 2026-12-12)
python -m app.cli sim-import --file xau_m1_2020_2024.csv.gz
# or the platform's own 1m candles (a scenario inside the period the feed has stored)
python -m app.cli sim-import --from-candles XAU/USD
```

Every run prints the coverage of each scenario. `python -m app.cli sim-seed-demo` writes
synthetic bars for development and refuses to run with `ENVIRONMENT=production`.

The high-impact USD events come from the calendar archive (`economic_events`,
[economic-calendar.md](economic-calendar.md)): the newest stored version of each event in
the window. An event's `actual` is hidden until the cursor passes its release time.

## Replay

- `POST /me/sim/sessions {scenario_key, step}` starts a session: the cursor is the scenario
  start; a market order fills at the last close before it.
- The server owns the cursor. `GET .../bars?timeframe=` returns every bar from the history
  start up to the cursor and never after it. `POST .../advance {steps}` reveals the next
  `steps` bars of the step timeframe (weekends and gaps skipped, at most 500);
  `{to: "next_event"}` jumps to 15 minutes before the next high-impact USD release.
- Orders: market / limit / stop with stop loss and take profit, edit levels, close, cancel.
  **Partial close**: `POST .../positions/{id}/close {lots}` closes only `lots` of the
  position (both parts at least the minimum lot); the rest keeps its levels, and its cost,
  margin and risk shrink in proportion. The closed part is a trade with `partial: true` and
  `position_id`; the score folds it back into its position, so it is never an extra trade.
  Fills follow the paper trading engine ([paper-trading.md](paper-trading.md)): pending
  orders and SL/TP run on every revealed 1m bar, gaps fill at the open, the stop wins a bar
  that reaches both. A gap fill drops a level that is already past. Margin = price × lots ×
  contract size / leverage. **Stop out**: when the equity at a bar's worst price falls to
  half the margin used, every position is closed.
- Every action is logged with its scenario time, price, size, levels, the risk in USD and
  the equity at that moment, plus an optional reason (tags `trend`, `level`, `news`,
  `pattern`, `gut` and a note).
- Reaching the end, or `POST .../finish`, closes positions at the last revealed price, scores
  the session and writes the report. `POST .../abandon` ends without a score. A user has at
  most `SIM_MAX_ACTIVE_SESSIONS` active sessions.

## Score (out of 100)

Computed by `scoring.py` from the decision log, never by the model. Process outweighs the
result: the outcome is 10 points.

| axis | rule | points |
|---|---|---|
| risk | a stop on each trade (at entry or within 5 minutes) | 15 × share of trades |
| risk | risk per trade, trades with a stop (loss at the first stop + cost, % of equity): ≤1% full, ≤2% 75%, ≤3% 40%, ≤5% 15%, more 0 | 10 × average |
| risk | max drawdown: ≤3% 10, ≤6% 7, ≤10% 4, ≤20% 1, more or a stop out 0 | 10 |
| risk | planned reward:risk, trades with a stop: ≥2 full, ≥1.5 80%, ≥1 40%; no target 20% | 5 × average |
| execution | exit efficiency of the winners (captured move / best move available) | 8 |
| execution | average win / average loss: ≥1.5 8, ≥1 5.5, ≥0.7 3, else 1 | 8 |
| execution | entry timing: trades that never went more than one 15m ATR against you | 4 × share |
| execution | management, trades that went 1R in your favour (1R = the first stop, or the 15m ATR): stop moved to the entry or beyond, a part closed at ≥1R, or ≥1R kept to the exit full; a part closed in profit below 1R half; none 0. No such trade: full | 5 × average |
| discipline | widened or removed stops: −4 each | 8 |
| discipline | revenge trades (opened ≤15 min after a loss, same size or bigger): −3.5 each | 7 |
| discipline | trades per trading day: ≤6 5, ≤10 3, ≤15 1 | 5 |
| discipline | opened ≤15 min before a high-impact USD release with a stop and risk > 1%: −2.5 each | 5 |
| outcome | the sum of R (net P/L / risk at the first stop; 1% of equity without one): ≥3R 10, >0 7, ≥−2R 4, ≥−5R 2 | 10 |

Fadi's review (2026-12-12): a fault counts once (a stopless trade loses the stop points
only); **cap**: one trade without a stop or risking more than 2% caps the total at 55; not
trading is a valid decision (no score, no penalty; staying out of a release keeps the news
points); the outcome is in R so 2020 and SVB compare.

Elias's review (2026-12-13): management was added (5 points, taken from execution: exit
efficiency 10→8, win/loss 10→8, entry timing 5→4). A trade that went 1R for you and then
closed at a loss without being managed is listed as a `gave_back` mistake. Every stop and
target move is listed in the management detail. The play button no longer blocks orders on
the web: an action waits for the bar in flight and holds the next one.

Grades: A ≥ 85, B ≥ 70, C ≥ 55, D ≥ 40, F below. A session without a trade has no score.
Every point lost is listed with its trade number and time (`mistakes`).

## Report

`report.py` sends the facts (scenario, score, rules, mistakes, trades) to the hosted model
(OpenRouter), then Gemini, within `SIM_REPORT_TIMEOUT_SECONDS` (prompt
`app/sim/prompts/coach_report_v1.md`). An answer is used only when it has the expected
shape (summary, strengths, up to 3 mistakes, 3 drills) and **every number in it appears in
the facts**; otherwise the template writes the report from the same facts. The stored
report says which (`source`: `model` or `template`). `POST .../report` asks the model again.

This is not a research experiment: no model is trained, nothing forecasts a direction, and
no test set is read. The rule thresholds above are a judgement and can be reviewed by the
research lead.
