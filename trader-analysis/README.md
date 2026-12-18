# trader-analysis

An expert system that analyses how a trader behaves on gold (XAUUSD). The trader uploads the
official MT5 **Trade History Report** (`.html` or `.xlsx`). The system checks it against a set of
rules and behavioural labels and returns one JSON report for the mobile app.

It is **stateless**: a report goes in, a JSON report comes out, and nothing about the trader is
stored. Every threshold lives in one file, `config/rules_v1.toml`, and every threshold is
provisional until it has been validated on real data. Milestone 2 will add one ML model; this
folder is the rule-based part (milestone 1).

## What it does, in order

`analyse()` (in `app/analysis/analyse.py`) runs these stages. Each stage only uses what is above it.

| # | Stage | What happens |
|---|---|---|
| 1 | Parse the file | Reads the html or xlsx, finds the report language, reads the header, Positions, Orders, Deals, open positions, working orders and the summary. Links every position to its opening order and its deals. Removes the trader's name and account number. Checks upload limits. |
| 2 | Market | If candles are available: finds how many hours the report's clock is ahead of UTC, from the report's own fills, and builds prices at any moment. |
| 3 | Ledger | Rebuilds the balance, classifies deposits and withdrawals, derives the contract size, and computes the risk and equity at each entry. Every value carries an evidence level. |
| 4 | Trades | Builds the list of gold trades once. The rules, the profile and the chart context all share it. |
| 5 | Rules M01-M16 | Runs the rules, then settles severity (magnitude, evidence cap, aggravation, cap again). |
| 6 | Profile | Reads the behavioural labels from the rule results and measures. |
| 7 | Chart context | C01-C05 (what the chart showed at entry) and A01-A02 (what price did after the trade). Needs candles. |
| 8 | Assemble | Builds the per-trade entries, the embedded candle windows and the report sections. |

Between stages the analysis checks a time budget. Without candles every stage still runs; whatever
needs candles says it is "unavailable" instead of guessing.

## The folders

### `app/report/` - reads the MT5 file
| File | Role |
|---|---|
| `reader.py` | Turns html or xlsx bytes into rows of cells, with the upload safety limits. |
| `profiles.py` | The words each report language uses (`mt5_en`, `mt5_ar`). A new language is a new profile here. |
| `parser.py` | Rows to a parsed report: header, sections, summary, issues, unknown-section warnings, number rules. |
| `linking.py` | Joins positions to their orders and deals; pending-order fills; Close By pairs. |
| `models.py` | The typed parser output. |
| `errors.py` | The one exception the parser raises. |
| `symbols.py` | Recognises gold symbols. |

### `app/ledger/` - money, with evidence levels
| File | Role |
|---|---|
| `build.py` | `build_ledger`: runs the pieces below. |
| `balance.py` | Rebuilds the balance deal by deal and checks it against the report. |
| `cashflows.py` | Classifies deposits and withdrawals. |
| `contracts.py` | Derives the contract size; checks each position's profit (a Close By pair is checked as a whole). |
| `risk.py` | Risk at entry and equity for each gold position. |
| `evidence.py` | The evidence levels C, P, D, R, E, I, S, U. |
| `config.py`, `models.py` | Loads the config; the ledger's types. |

### `app/market/` - candles, clock, prices
| File | Role |
|---|---|
| `candles.py` | The candle-source interface and an in-memory source. |
| `fxpro_csv.py` | Reads the FxPro M1 export from a private folder (development only), with a cache. |
| `clock.py` | Measures the export's own clock from the data. |
| `offset.py` | Estimates the report's clock offset per period from its fills. |
| `quotes.py` | The price at a moment: candles plus the offset. |
| `schedule.py` | The gold trading schedule: a closed market is not missing data. |

### `app/news/`
| File | Role |
|---|---|
| `calendar.py` | Loads the versioned US economic calendar from `data/calendar/`: the final schedule (M08, High events only) and `known_at`, the schedule as known at a moment (for model features). |

### `app/rules/` - rules M01-M16
| File | Role |
|---|---|
| `engine.py` | `evaluate_rules`: runs every rule, then settles severity. |
| `context.py` | The gold trades the rules read; a Close By pair counts once. |
| `position_rules.py` | M01-M05. |
| `sequence_rules.py` | M06-M13, M15, M16. |
| `disposition.py` | M14. |
| `severity.py` | The severity order. |
| `models.py` | The result types and status codes. |

### `app/context/` - chart at entry (C01-C05) and hindsight (A01-A02)
| File | Role |
|---|---|
| `build.py` | `evaluate_context`: runs C01-C05 and A01/A02 for each trade and grades the data. C05 is here. |
| `at_entry.py` | C01-C04, the display timeframe, and the C05 spread history. |
| `after.py` | A01 and A02 and the outcome path. |
| `frames.py` | Builds higher-timeframe bars from M1. |
| `indicators.py` | EMA, ATR and trend on closed bars. |
| `models.py` | The context result types. |

### `app/profile/` - behavioural labels
| File | Role |
|---|---|
| `build.py` | `build_profile`: the whole file and each month. |
| `labels.py` | The eight labels. |
| `evidence.py` | Whether there is enough data, and how a label is read from its measures. |
| `stats.py` | Seeded Wilson, bootstrap and day-block intervals. |
| `models.py` | The profile types. |

### `app/analysis/` - the report JSON
| File | Role |
|---|---|
| `analyse.py` | `analyse` and `analyse_report`: the entry points. |
| `sections.py` | Header, input summary, data quality, rules, daily metrics, profile, insufficient evidence. |
| `trades.py` | One JSON entry per gold trade. |
| `charts.py` | The embedded candle windows. |
| `serialize.py` | Objects to plain JSON values. |
| `validate.py` | A small JSON Schema validator. |
| `versions.py` | The versions the report states. |
| `schema/report_v1.schema.json` | The report's JSON Schema. |

Also: `app/blocks.py` resamples whole trading days for the bootstrap intervals.

### Other folders
| Folder | Role |
|---|---|
| `config/` | `rules_v1.toml`: every threshold, severity and message. |
| `data/calendar/` | The economic calendar, one CSV and manifest per version; the newest is used. Version 2026.12.18-2 covers 2021-06 to 2026-12 with High and Medium US events and each change's `notice_date_local`. |
| `tools/` | Developer tools, never imported by `app/`: `try_report.py` (try a report by hand), `snapshots.py` (regenerate the golden snapshots), `portal_export/` (an internal test mapper). |
| `tests/` | The tests. `tests/fixtures/mt5_reports/` holds anonymised reports; `tests/snapshots/` the golden outputs. |

## Where each rule lives

Thresholds are in `config/rules_v1.toml`, section `[rules]` unless noted. Every rule also has an
entry in `[severity]` and a message in `[messages]`.

| Rule | Meaning | Where | Config keys |
|---|---|---|---|
| M01 | No stop loss | `position_rules.py` `stops` | (severity only) |
| M02 | Stop added after entry | `position_rules.py` `stops` | (severity only) |
| M03 | Risk at entry too large | `position_rules.py` `risk_size` | `m03_medium_pct`, `m03_high_pct`, `m03_critical_pct` |
| M04 | Reward to risk too low | `position_rules.py` `reward_to_risk` | `m04_min_rr` |
| M05 | No take profit | `position_rules.py` `targets` | (severity only) |
| M06 | A day with far too many entries | `sequence_rules.py` `daily_count` | `m06_median_multiple` |
| M07 | A burst of entries | `sequence_rules.py` `bursts` | `m07_min_entries`, `m07_window_minutes` |
| M08 | Entry near a High-impact US release | `sequence_rules.py` `news` | `m08_window_minutes` |
| M09 | Bigger entry soon after a loss | `sequence_rules.py` `bigger_after_loss` | `m09_window_minutes`, `m09_lot_ratio` |
| M10 | Size rising entry after entry after losses | `sequence_rules.py` `doubling_chain` | `m10_min_chain` |
| M11 | Hurried or bigger entry after a losing streak | `sequence_rules.py` `after_losing_streak` | `m11_losing_streak`, `m11_gap_percentile`, `m11_max_gap_hours` |
| M12 | Money added soon after a stop-out | `sequence_rules.py` `redeposit_after_stop_out` | `m12_redeposit_hours`, `m12_event_gap_minutes`, `m12_critical_cycle` |
| M13 | Adding to a losing position | `sequence_rules.py` `adding_to_a_loser` | (severity only) |
| M14 | Losses held longer than wins | `disposition.py` `disposition` | `m14_*` |
| M15 | Total open risk too large | `sequence_rules.py` `total_open_risk` | `m15_min_open`, `m15_medium_pct`, `m15_high_pct`, `m15_critical_pct` |
| M16 | Hedge lock (opposite entry while one is open) | `sequence_rules.py` `hedge_lock` | (severity only) |
| C01 | Against the trend on two higher timeframes | `context/at_entry.py` `against_trend` | `[context]` `ema_period`, `atr_period`, `slope_bars`, `slope_min`, `display_*` |
| C02 | Stop too tight | `context/at_entry.py` `stop_distance` | `[context]` `c02_below_atr` |
| C03 | Stop too wide | `context/at_entry.py` `stop_distance` | `[context]` `c03_above_atr` |
| C04 | Entry into a stretched move | `context/at_entry.py` `extended_move` | `[context]` `c04_sma_bars`, `c04_distance_atr`, `c04_run_candles` |
| C05 | Wide spread at entry | `context/build.py` and `at_entry.py` `SpreadHistory` | `[context]` `c05_percentile`, `c05_trading_days`, `c05_min_days` |
| A01, A02 | What price did after the trade (notes, never mistakes) | `context/after.py` `hindsight` | `[context]` `a01_*`, `a02_min_mfe_r` |

## Where each label lives

All in `app/profile/labels.py`; keys in `config/rules_v1.toml` section `[profile]`.

| Label | Function | Config keys |
|---|---|---|
| Style | `style` | `scalper_minutes`, `intraday_hours`, `min_trades` |
| Excessive risk | `excessive_risk` | `risk_median_pct`, `risk_high_pct`, `risk_high_share`, `no_stop_share`, `min_trades` |
| Overtrading | `overtrading` | `overtrading_day_share`, `min_active_days` |
| Escalation after losses | `escalation_after_losses` | `escalation_min_hits`, `min_episodes` |
| Stop-out re-deposit cycle | `stop_out_redeposit_cycle` | `cycle_min` |
| Disposition pattern | `disposition_pattern` | `[rules]` `m14_*`, `min_episodes` |
| Unstructured trading | `unstructured_trading` | `unstructured_min`, `unstructured_risk_cv`, `unstructured_lots_cv`, `unstructured_equity_cv`, `stop_usage_low`, `stop_usage_high` |
| Disciplined | `disciplined` | `disciplined_*` |

The settings shared by all labels are `confidence`, `bootstrap_iterations`, `bootstrap_seed`,
`limited_share` and `examples`.

## How to change a threshold

Edit `config/rules_v1.toml` only; no code change is needed. Then run the tests. If the change is
meant to change the output of the fixtures, regenerate the golden snapshots on purpose (see below)
and review the snapshot diff like any other change.

## Commands (PowerShell, from inside `trader-analysis`)

Set the private folder for this PowerShell window (the candle export and the real trader's file
live there, never in the repository). Without it everything still runs, but the tests that need
candles are skipped.

```powershell
$env:TRADER_ANALYSIS_PRIVATE_DIR = 'C:\Users\Batool\Desktop\senior\private-data'
```

Try a report by hand (a short plain-English summary):

```powershell
.\.venv\Scripts\python -m tools.try_report tests\fixtures\mt5_reports\scenario_fxpro_demo.html
```

Also save the full report JSON, outside the repository:

```powershell
.\.venv\Scripts\python -m tools.try_report tests\fixtures\mt5_reports\scenario_long_fxpro_demo.html --json C:\Users\Batool\Desktop\senior\private-data\out\report.json
```

Run all the tests, and the linter:

```powershell
.\.venv\Scripts\python -m pytest
```

```powershell
.\.venv\Scripts\ruff check .
```

Regenerate the golden snapshots deliberately (needs the private folder):

```powershell
.\.venv\Scripts\python -m tools.snapshots
```

## Golden snapshots

`tests/snapshots/` holds the full report JSON of every anonymised fixture, analysed with the real
candles. `tests/test_snapshots.py` re-runs each fixture and requires an exact match, and on a
mismatch prints which rule, label or trade changed. The generation time is fixed, and the candles
section is stored only as its SHA-256, so no price data is in the repository.

## `ml/` - the offline entry-quality model (milestone 2, in progress)

Separate from `app/`: `ml` may import `app`, never the reverse (a test enforces it). Needs
`pip install -e ".[ml]"` (pyarrow, numpy). Generated datasets go to
`TRADER_ANALYSIS_PRIVATE_DIR/ml/`, never into the repo. Settings: `config/model_v1.toml`.

| File | Role |
|---|---|
| `ml/data/bars.py` | Training bar loader: the FxPro M1 export to cleaned bars with flags. Server time to UTC with the clock measured by `app/market/clock.py` (compared with Europe/Athens, not assumed). Summary bars (B30) stay as rows without prices, i.e. gaps. Dataset version id = source SHA-256 + code version + config. |
| `ml/data/integrity.py` | Flags, never deletions: duplicate or out-of-order times, OHLC sanity, extreme one-bar jumps that revert, bars in closed market; missing open minutes (the daily break and weekend are closed, not gaps). |
| `ml/data/verify.py`, `timecheck.py` | Data-quality report per year, the B30 check, the NFP/CPI release-minute check and the daily-break check. Counts and percentages only. |
| `ml/data/build.py` | `python -m ml.data.build`: writes the Parquet dataset, `.quality.json` and `.gaps.parquet`. |
| `ml/data/access.py` | The ONE reader of the dataset for candidates, labels, features, training, validation and evaluation. Calls the lockbox on every request. |
| `ml/lockbox.py` | The final test (from 2025-07-01) is sealed: `LockboxSealedError` unless `open_final_test(reason, model_version)` ran in this process. Opening needs `ml/frozen/<model_version>.json` and is appended to `ml/lockbox_log.jsonl` (committed; no data). |
| `ml/splits.py` | Periods, purging (label window crossing a boundary) and the embargo (in open-market time: longest label window including the daily break 9 h + one trading week 115 h = 124 trading hours, about 7.5 to 8.5 calendar days) on both sides of validation; `cutoffs` turns it into the calendar instants. A long and a short candidate of one timestamp always share a period. |

Model inputs: **tick volume and the VOL column are never features.** TICKVOL is not stable over
the years: its monthly median falls from 655 to 374 from 2022-05 and its 95th percentile from 1077
to 578 from 2022-07 (inside the training period, which starts 2021-09), with a smaller drift in
2024-25. A feature built from it would not mean the same thing in training and validation.
Evidence: `tick_volume_diagnostic` in the data-quality report (median and p95 per year, per month
for 2023-2025, detected breaks); on NFP/CPI the release-minute tick jump is 36-50% of events in
2021-22, 22% in 2023 and 0% in 2024-26, while the range jump is 96-100% every year. VOL is
unreliable (zero for long stretches, e.g. 2017). The time check passes or fails on the price range
of the release-minute bar only (a jump on at least 90% of events, with the control time at most
10%); tick fields are informational. Recorded in `config/model_v1.toml` (`[features_excluded]`).

Feature rule (enforced in the feature step, later): a feature may read bars before a period
starts, but never a bar after the candidate's entry time (`BarStore.read_window` ends before it).

`ml/` has its own bar loader and does not import `ai-service/app/data/mt5.py`: trader-analysis
never imports team code (amendment 2, decision 1). This supersedes the design's loader-reuse line
(assumption B32). The data checks (`ml/data/build.py`, `verify.py`) read every year, including the
sealed one, and report counts only; the lockbox governs every model step.

```powershell
.\.venv\Scripts\python -m ml.data.build
```

### Candidates and labels (`ml/labels/`, step 3)

`python -m ml.labels.build` writes `private-data/ml/labels/labels_<id>.parquet` and `.report.json`
for the training and validation periods only (the sealed period is never read; each period is read
up to its own end through the access layer). Settings: `[labels]` and `[horizons.*]` in
`config/model_v1.toml`.

| File | Role |
|---|---|
| `atr.py` | Bars of M1/M5/M15 and Wilder's ATR on the last 200 closed bars for many entries at once; equal to `app.context.indicators.atr` on `Frames.closed_bars` (rule C01), checked in tests and on a sample at every build. |
| `series.py` | Dense per-minute view of a period; the exclusions, counted by reason in a fixed order: embargo, purged, market closed, daily-break window (30 min either side), too little history, gap or flagged bar in the ATR look-back, label window crossing the weekend, gap or flagged bar in the label window (this also catches holidays and early closes), zero ATR. A window may cross the scheduled daily break. |
| `barriers.py` | Triple-barrier outcome on the M1 path; profit at X R, loss at 1 R; both in one bar is ambiguous. Main: cost-free, entry at the bid close, both directions on the bid path. Cost-inclusive variants: long at the ask on the bid path, short at the bid on the ask path. |
| `weights.py` | Average uniqueness on the trading-minute grid (open minutes); ambiguous samples get weight 0 and do not count. |
| `pipeline.py`, `build.py` | The engine (`label_entries` refuses sealed entries before reading) and the build with its report. |

Assumptions: R is 1 x ATR(14) with rule C01's 200-bar warm-up; the entry is at the close of a bar
(= the open of the next M1 bar) and uses only bars closed by then; `t_end` is the close of the
bar that touched, or `t + T`; the spread is the lowest in the bar (optimistic, hence the x0.5 and
x2 variants); a missing minute right before a closure is not a gap (the feed stops a minute early
in 2024-25; it is reported as `kept_only_thanks_to_edge_minute_tolerance`); a removed summary bar
at a closed minute is not a gap, at an open minute it is.

**Redesign (step 3b), two decisions.**

*Decision 1, cost-free main label.* The main label enters at the BID close at `t` for both
directions and checks both barriers on the BID path (X = 1, loss 1 R), so the short is the exact
mirror of the long. The cost-inclusive label of step 3 stays as sensitivity only (`cost_x05`,
`cost_x1` = the step-3 main, `cost_x2`; `x2` is X = 2 cost-free). Why: the FxPro "lowest in bar"
spread changes regime, with a median of 24-25 points in 2021-23 and 10 points in 2024-25, and
price and R in dollars rose (H-scalp median R about $0.39 in 2021 and $1.02 in 2025). In the
cost-inclusive label the spread is a large and changing share of R (H-scalp median spread/R 0.62
in 2021, 0.11 in 2025), so its base rate drifted from 0.26 in training to 0.42 in validation for
H-scalp (0.39 to 0.47 for H-short, 0.44 to 0.48 for H-intraday): a broker-history artefact in the
target that the model cannot see (spread is not a feature). The model is about market context, not
one broker's execution cost, and production traders use other brokers. Consequence: the main
label is close to a coin flip by construction (profit and loss shares are equal; only timeouts and
ambiguous bars break the symmetry), and the long and the short label of one time are nearly
complements, never both 1. Any information the model gets must come from features, not from the
base rate.

*Decision 2, windows in trading time.* The time barrier T counts open-market minutes. The window
may continue across the scheduled daily break: the closed hour is skipped and the first bar after
the reopen is scanned normally (a reopening gap that touches a barrier counts). Still excluded:
windows crossing the weekend close, holidays and early closes (a gap in scheduled-open minutes),
unscheduled gaps, removed summary bars and flagged bars. The entry exclusion (30 min either side of
the break) and the edge-minute tolerance are unchanged. `t_end` is a calendar time; weights use the
open-minute grid. Purging and the lockbox use the longest calendar window (T plus the break: 75 min,
3 h and 9 h), still inside the embargo (124 trading hours since step 4b).

### Point-in-time features (`ml/features/`, step 4)

`python -m ml.features.build` writes `private-data/ml/features/features_<id>.parquet` and
`.report.json`, keyed by `(t, horizon, direction)` in the row order of the label set, for the
label set's training and validation candidates only (bars through the lockbox's access layer; a
period's bars are read up to its end and `lookback_pad_days` before its start: past data). The
feature dictionary (name, group, level, definition, look-back; no data) is
[docs/features.md](docs/features.md), generated by `python -m ml.features.spec`. Settings:
`[features]` and `[sessions.*]` in `config/model_v1.toml`.

| File | Role |
|---|---|
| `spec.py` | The 50 features and the explicit allow-list; effective look-back of each. |
| `bars.py` | M1 to H4 bars on the server clock with defective bars marked (`full`) and removed (`ok`); `holiday_adjusted` makes confirmed holiday closures closed market. |
| `compute.py` | The features, rule C01's EMA/ATR/trend, direction signing. |
| `sessions.py`, `calendar_features.py` | Sessions in their own zones and the running session's range against its typical range; the weekly open; minutes to/since events through `Calendar.known_at`. |
| `build.py` | The build, the report (missing share, PSI, medians) and the version id. |

Rules, each with a test (`tests/test_features*.py`): a feature at `t` reads only M1 bars that
opened before `t`, and a higher-timeframe bar only if it closed at `t` (never the forming one);
typical levels come from earlier days only; scale-free only (ATR units, percent, ratios,
counts, minutes); never spread, tick volume, VOL, price level, year, date, trader or label (a
test holds the explicit list of 50 names); the calendar through `known_at(t)`; trend features
equal `app.context.indicators.trend` (rule C01) on the app's own bars, including across the
server clock's daylight-saving change. Directional features (returns, EMA distance and slope,
swing distances, extension, consecutive candles, trend state, `direction`) are multiplied by +1
for a long and -1 for a short; the others are identical. `tf0/tf1/tf2` are the horizon's
timeframe and the two above it (H-scalp M1/M5/M15, H-short M5/M15/H1, H-intraday M15/H1/H4).

Missing values are NaN and counted, never filled; no candidate is dropped for them. Since step 4b
a feature is NaN only if (a) fewer than 95 % of the expected open-market bars of its look-back are
present (a defective bar, a gap, a flagged bar or more than 20 % of its open minutes missing, is not
present), or (b) any of the last `recent_bars` = 20 bars before `t` on its timeframe is missing.
Otherwise missing bars are skipped, as `app/` aggregates bars; values are computed over the app's
`warmup_bars` = 200 closed bars (rule C01), so a trend feature equals rule C01 wherever it is not
NaN. Why 20: it is the longest short window any feature reads (returns up to 12, range 20, swing
20, the 20-bar mean, 20 consecutive candles) and above the ATR period 14 (the last 14 bars carry
64 % of Wilder's ATR): a hole there leaves "now" unknown, while one 21 or more bars back only touches
older, low-weight bars.

*Holidays (`config/model_holidays.toml`, `ml/data/holidays.py`).* The schedule has no holidays, so
their closures used to count as outages. A fixed candidate list (New Year's Day, MLK Day, Presidents'
Day, Good Friday, Memorial Day, Juneteenth from 2022, Independence Day, Labor Day, Thanksgiving and
the day after, Christmas Eve, Christmas Day, New Year's Eve, and the observed weekday for a fixed
holiday on a weekend) is confirmed against the data: a date is accepted only where the bars show a
closure of the day session reaching the daily break (at least 60 minutes; "closed" if it starts
within 30 minutes of the first scheduled minute, else "early_close" with its start). The check
reads bar PRESENCE only (timestamps; no price) for all years including the sealed period, as a
data-verification step like step 2 Part A: it is the only other reader of the raw loader and it
never goes through, or weakens, the model access layer. For features these minutes are closed
market, like weekends; for labels the rule is unchanged (a window crossing a holiday closure or
early close stays excluded).

*Regime-relative volatility.* `tfX_atr_pctile` (X = 0, 1, 2) replaces the ATR in percent of price
(whose PSI against training was 0.24 to 0.77 because gold's volatility regime changed): the
percentile in 0-1 (ties count half) of the current ATR percent within that timeframe's values
sampled at every H1 close over the previous 250 trading days (window measured back from the last
sample before `t`; samples strictly before `t`; NaN with under half of the expected samples).
`tf0_atr_ratio` (short ATR over long ATR) is unchanged. Its look-back (250 trading days) is why
`lookback_pad_days` is 450.

Embargo (step 4b, replaces "3 x period"): measured in open-market time, 124 trading hours = the
longest label window including the daily break (9 h) + one trading week (115 h), on both sides of
validation. The splits only go forward in time (training, then validation; walk-forward folds are
expanding-window and forward only), and a feature reading older bars from an earlier period uses
past data a deployed model uses too, so the feature look-back is not leakage and is not in the
embargo; leakage across a boundary comes from label windows, which purging removes. The embargo
guards against serial correlation between neighbouring regimes. It recovered 58 calendar days of
validation (229 to 287 days, +25 %).

## Privacy

No trader data is stored by the system. The repository contains only anonymised fixtures. The
real trader's history, the candle export and its cache stay in the private folder outside the
repository. Parsed objects never keep the trader's name or full account number.
