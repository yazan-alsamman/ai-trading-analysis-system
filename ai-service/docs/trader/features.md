# Feature engine, detectors and the Layer A score (steps E2, E2c and E3b)

Trader Report Scoring Engine (`trader-eval/0.4`): the guide's Sections 4 (features), 5 (detectors)
and 8.1 (Layer A), with decisions 69-72, 74, 77 and 83 and the "Overlapping measures" paragraph of
Amendment 4. Code: `app/trader/engine/`.

- **Settings, anchors and weights:** `app/trader/config/score_v3.toml` since step E3b, SHA-256
  `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e`. The report records the hash, computed with line endings normalised to LF.
- **Earlier versions:** `score_v1.toml` and `score_v2.toml` stay in the repository unchanged, as
  records.
- **Changes:** each one, with its reason, is in [v2 -> v3 changes](#v2---v3-changes-step-e3b)
  and [v1 -> v2 changes](#v1---v2-changes-step-e2c).

## The input (design rule 1)

`engine/history.py` defines the one input model. The milestone-1 parser output is converted into it
(`engine/convert.py`), and the synthetic generator will produce the same structure.

| Field | Meaning |
| --- | --- |
| `trade_id`, `side`, `volume` | position ticket, buy / sell, lots |
| `open_time`, `close_time` | the history's own clock (the account's server time) |
| `open_utc`, `close_utc` | real time when the clock offset is known, else null |
| `entry_price`, `exit_price` | the fills |
| `initial_known`, `sl_initial`, `tp_initial` | stop and target placed with the opening order (unknown is not "none") |
| `sl_final`, `tp_final` | in force at closing |
| `commission`, `swap`, `net_pnl` | money, signed |
| `stop_changes` | recorded stop modifications; **read by no v1 feature**: MT5 History Reports do not carry them (decision 83) |
| `source` | manual / ea when known |
| account | currency, contract size, starting balance, cash flows (deposit, withdrawal, adjustment) |

The converter reads only closed gold positions with every needed cell. The opening stop and target
are known when milestone 1 could read the opening order (`sl_status` other than `initial_unknown`).
A stop on the wrong side of the entry is a data error for that trade (guide 2.4): its opening stop
and target become unknown.

The balance before each trade is rebuilt from the balance before the first deal, the cash flows,
and the net result of every other closed position. Those other positions (another symbol, or a
position with missing cells) enter as adjustments.

Close By pairs are handled by a convention. MT5 shows each leg closed at the other leg's open
price, which counts the spread twice, and books the pair's whole result on one leg. In an
equal-volume pair, both legs are taken to close at the midpoint of the two opens. The legs then add
up exactly to the pair's result.

Prices are read only through `ClippedPrices`, which stops at the minute of the history's last close
(design rule 2). A request for a later price raises `FutureAccessError`. Only bars that had closed by
the moment they describe are used.

## Notation (guide 4)

| Term | Definition |
| --- | --- |
| E_i | The balance just before trade i opens: starting balance, cash flows and closed results up to then. Other open trades' floating results are not included, because they need prices. |
| risk_i | \|entry - initial stop\| × contract size × volume, in money, when the stop at entry is known and set. |
| Proxy risk | Used when risk_i is unknown (no stop, or the stop at entry is unknown): the median risk_i of the trader's stopped trades. Without any stopped trade: 1 × ATR(14, H1) at entry × contract size × volume, which needs prices. |
| R_i | net_i / (risk_i or the proxy) |
| Previous outcome | Trade i's "previous trade" is the last trade that closed at or before i opened. The "next trade" after a close is the first one opened at or after it. |

## Feature map

Units: shares and percentages are fractions (0.01 = 1%). "min" means `min_qualifying` = 10
qualifying observations (5 in v1); with fewer, the feature is unavailable with the reason "too few
qualifying trades". Every unavailable feature returns `{"value": null, "reason": ...}` and is never
0 (design rule 3).

- **Source.** `new` means the engine computes it under its own name. No milestone-1 value is reused
  (see [Overlaps](#overlaps-with-milestone-1)).
- **Inputs.** `T` = trades only; `T+B` = trades and a known balance; `T+M` = trades, a USD account
  and a known contract size; `P` = prices (UTC times plus the candle source); `C` = UTC times plus
  the economic calendar.
- **Scored.** `yes` features have anchors in `score_v3.toml`. `desc` features are reported but
  never scored.

### Risk management (axis weight 30)

| Feature | Definition | Unit | Inputs | Scored | Unavailable when |
| --- | --- | --- | --- | --- | --- |
| no_sl_rate | Share of trades with no stop at any recorded moment (none at entry and none at closing), among trades whose stop is known. A final stop proves there was one. | share | T | yes | fewer than min trades with a known stop |
| risk_pct_median | Median of risk_i / E_i over trades with a stop at entry | share of balance | T+M+B | yes | not USD, or no contract size; no balance; fewer than min stopped trades |
| risk_pct_p95 | 95th percentile (linear interpolation) of the same | share of balance | T+M+B | yes | as above |
| max_loss_pct | Worst net_i / E_i, as a positive share (0 when no trade lost) | share of balance | T+B | yes | no balance; fewer than min trades |
| planned_rr_median | Median \|tp - entry\| / \|entry - sl\| using the opening stop and target | ratio | T | desc (v2) | fewer than min trades with both known |
| realised_payoff | Average win / \|average loss\| | ratio | T | desc | no win or no loss; fewer than min trades |
| loss_beyond_sl_rate | Share of stopped losing trades with R_i below -1.2 (R from risk_i, not the proxy) | share | T+M | yes | not USD, or no contract size; fewer than min stopped losers |
| max_drawdown | Largest fall of the trading-only equity index. Each close multiplies the index by 1 + net / balance just before that close, so deposits and withdrawals are not drawdowns. | share | T+B | yes | no balance; fewer than min trades |
| exposure_peak | Maximum, over entries, of the sum of open risk (risk_i or the proxy) / E | share of balance | T+M+B | yes | not USD; no balance; fewer than min entries with every open risk known |
| leverage_used_p95 | 95th percentile, over entries, of open notional (volume × contract × entry price) / E | multiple of balance | T+M+B | yes | not USD; no balance; fewer than min entries |

### Discipline (axis weight 20)

| Feature | Definition | Unit | Inputs | Scored | Unavailable when |
| --- | --- | --- | --- | --- | --- |
| risk_cv | Population sd / mean of risk_i / E_i over the trades with an initial stop (v2; replaces v1's lot_cv, which fell back to the volume) | ratio | T+M+B | yes | not USD, or no contract size; no balance; fewer than min stopped trades |
| trades_per_day_mean | Mean entries per active day (history-clock date) | trades | T | desc | fewer than min active days |
| trades_per_day_max | Maximum entries on one day | trades | T | desc | as above |
| trades_per_day_cv | Population sd / mean of entries per active day | ratio | T | yes | as above |
| disposition_ratio | Median holding time of losers / median of winners | ratio | T | yes | fewer than min winners or losers; winners' median is 0 |
| hour_entropy | Shannon entropy of the entry hour (history clock, 24 bins) / ln 24 | 0-1 | T | yes | fewer than min trades |
| symbol_count, symbol_hhi | Distinct symbols, and the Herfindahl index of trade share | — | — | — | always: gold only (decision 67) |
| tp_hit_rate | Share of trades with a final target and a stop at entry that closed within 0.1 × \|entry - sl\| of the target | share | T | desc (v2) | fewer than min such trades |
| early_close_rate | Share of winners with a planned target that captured less than half the planned move | share | T | yes | fewer than min such winners |
| weekend_hold_rate | Share of trades open at a Saturday 12:00 on the history clock | share | T | yes | fewer than min trades |

### Psychology (axis weight 20)

| Feature | Definition | Unit | Inputs | Scored | Unavailable when |
| --- | --- | --- | --- | --- | --- |
| size_after_loss | Median of volume / previous volume after a loss, divided by the same after a win | ratio | T | yes | fewer than min after a loss or after a win |
| reentry_gap_after_loss | Median minutes from a losing close to the next entry, divided by the same after a win (below 1 = faster after losses) | ratio | T | yes | as above; median after a win is 0 |
| martingale_index | Spearman correlation between the losing streak at each entry and that entry's volume. It is 0 by definition when every volume is equal. | correlation | T | yes | no losing trade before another entry; fewer than min trades |
| tilt_score | For each moment a run of 3 consecutive losses completes: entries in the next 2 h / the trader's mean entries in the 2 h after any close, multiplied by the mean volume of those entries / the mean volume of all trades (1 when there are no entries). 1 = no change. | ratio | T | yes | no run of 3+ losses; fewer than min trades |
| overconfidence | The same after a run of 3 consecutive wins | ratio | T | yes | no run of 3+ wins; fewer than min trades |
| pnl_after_loss | Mean R of trades opened within 30 min after a losing close, minus mean R of the other trades | R | T(+M) | yes | fewer than min in either group |
| same_side_reentry | Share of losses followed within 30 min by an entry in the same direction (gold only, so the same symbol always) | share | T | yes | fewer than min such losses |

### Entry quality (axis weight 15; needs prices)

| Feature | Definition | Unit | Inputs | Scored | Unavailable when |
| --- | --- | --- | --- | --- | --- |
| mae_r | Median adverse excursion, entry to exit, divided by the stop distance at entry, or by ATR(14, H1) when there is no known stop | R (ATR) | P | yes | no prices for the period; fewer than min priced trades |
| mfe_r | The same for the favourable excursion | R (ATR) | P | desc | as above |
| entry_efficiency | Median MFE / (MFE + MAE) | 0-1 | P | yes | as above |
| exit_efficiency | Median captured move / MFE for winners, clipped to 0-1 | 0-1 | P | yes | as above, among winners |
| trend_alignment | Share of entries in the direction of the H1 EMA(50) slope; zero slopes are left out | share | P | desc | as above |
| news_entry_rate | Share of entries within ±15 min (ends included) of a High-impact release of NFP, CPI, FOMC statement, GDP advance or PCE in the project calendar (v2: the FOMC press conference is not counted) | share | C | yes | no calendar; clock offset unknown; entries outside the calendar's coverage (High events from 2016-01-19 since calendar v2026.12.22-1), or fewer than min inside it |
| spread_cost_r | Median of (reference spread × volume × contract + \|commission\|) / (risk_i or proxy); the reference spread is one constant of the configuration (v2: $0.26) | R | T+M | yes | not USD; fewer than min trades with a risk |
| chase_rate | Share of entries after a move of more than 1.5 × ATR(14, H1) in the trade's direction over the M1 bars of the last 75 minutes (15 M5 bars) | share | P | yes | no prices; fewer than min judged trades |

Price facts (`engine/prices.py`):

- **H1 bars.** Built from M1 on whole UTC hours. ATR(14) is the simple mean of the true range of
  the last 14 closed H1 bars. The EMA(50) runs over the last 150 closed H1 bars, seeded by an SMA.
  With fewer than 60 closed H1 bars there is no ATR and no trend.
- **Excursions.** Taken from the entry price, the exit price and the M1 bars that lie wholly inside
  the trade. A buy is valued at the bid; a sell at the bid plus the reference spread of the
  configuration (v2; v1 used the bar's own spread).
- **Chase move.** Needs at least 30 M1 bars in the 75-minute window.
- **Spread.** That of the last M1 bar that closed within 10 minutes before the entry. It is kept
  in the price facts, but since v2 no feature reads it.
- **Coverage.** A trade is priced only when the clipped source covers it from entry to exit.

### Performance and edge (axis weight 15)

| Feature | Definition | Unit | Inputs | Scored | Unavailable when |
| --- | --- | --- | --- | --- | --- |
| win_rate | Wins / trades (a zero result is not a win) | share | T | desc | fewer than min trades |
| breakeven_wr | \|avg loss\| / (avg win + \|avg loss\|) | share | T | desc | no win or no loss |
| profit_factor | Gross profit / \|gross loss\| | ratio | T | yes | no losing trade (the ratio has no upper bound) |
| expectancy_r | Mean R | R | T(+M) | yes | fewer than min trades with an R |
| sharpe_trade | Mean R / sample sd of R | ratio | T(+M) | yes | as above; every R equal |
| edge_pvalue | One-sided p-value of mean R > 0. Weekly blocks (ISO week of entry) of R centred on 0 are resampled with replacement, 2,000 times with a fixed seed; p = (count of resampled means ≥ observed + 1) / 2,001 | p | T(+M) | desc (v2) | fewer than 4 trading weeks or min trades |
| skill_vs_random | Percentile of the trader's net result among 1,000 copies that keep every entry, exit, volume and cost but flip each direction at random (fixed seed); ties count half. It uses the fills' own prices, so it needs no candles. | 0-1 | T+M | yes | not USD; fewer than min trades |
| return_concentration | Share of gross profit from the top 10% of winning trades (the count rounded up; v1: the best 3 trades) | share | T | desc (v3) | fewer than 20 winning trades |

### Strategy profile (descriptive, guide 4.6)

| Feature | Definition | Unit | Inputs | Unavailable when |
| --- | --- | --- | --- | --- |
| median_hold_minutes | Median holding time | minutes | T | no trades |
| style | scalper below 15 min, intraday below 1 day, else swing (guide 4.6), from the median hold | tag | T | no trades |
| main_session | The most common entry session on each exchange's local clock with daylight saving (v2): london 08:00-17:00 Europe/London, new_york 08:00-17:00 America/New_York, london_new_york_overlap when both are open, late from 17:00 to midnight New York, asia otherwise | tag | UTC | clock offset unknown |
| long_share | Share of buys | share | T | no trades |
| ea_share | Share of trades an expert advisor placed, among those whose source is known | share | T | the history does not say (MT5 History Reports do not; milestone 1 does not classify it) |

### Count

| Axis | Features | Scored | Descriptive | Always unavailable |
| --- | --- | --- | --- | --- |
| Risk | 10 | 8 | 2 | 0 |
| Discipline | 11 | 6 | 3 | 2 (gold only) |
| Psychology | 7 | 7 | 0 | 0 |
| Entry quality | 8 | 6 | 2 | 0 |
| Performance | 8 | 4 | 4 | 0 |
| Profile | 5 | 0 | 5 | 0 |
| **Total** | **49** | **31** | **16** | **2** |

Counts for score_v3. In v2, 32 features were scored (return_concentration too); in v1, 35 were
scored and 12 were descriptive: planned_rr_median, tp_hit_rate and edge_pvalue were scored then.

Reused milestone-1 values: **none** (see below).

### Overlaps with milestone 1

Amendment 4 says milestone-1 rules keep their own definitions, and a milestone-1 value is reused only
where the definition is the same. No engine feature matched one exactly, so each is computed under
its own name from the normalised history:

| Engine feature | Milestone-1 measure | Difference |
| --- | --- | --- |
| no_sl_rate | M01 | M01 also counts a trade whose opening stop is unknown, with no stop at closing and not closed by its stop, as an inferred hit. The engine leaves such a trade out. |
| risk_pct_* | M03, the profile's median risk % | M03's equity includes the floating result of other open gold positions; the engine uses the balance. |
| planned_rr_median | M04 | M04 falls back to the closing stop and target when the opening ones are unknown. The engine uses the opening ones only. |
| exposure_peak | M15 | M15 counts only positions with a stop and uses equity with floating P&L. The engine uses the proxy risk and the balance. |
| news_entry_rate | M08 | M08 uses ±5 minutes (Amendment 4); the engine uses ±15. |
| revenge detector, reentry features | M11 | M11 uses a 3-loss streak and up to 4 hours; the engine uses one loss and 15 / 30 minutes (guide 5.1, 4.3). |
| size_after_loss | M09 | M09 is a 1.5× lot rise within 60 minutes; the engine uses a ratio of medians (guide 4.3). |
| trend_alignment | C01 | C01 is milestone 1's context rule; the engine uses the H1 EMA(50) slope (guide 4.4). |
| disposition_ratio | Profile disposition label, M14 | Milestone 1 uses a day-bootstrap interval and leaves Close By pairs out; the engine uses the plain median ratio. |
| style | Profile style label | Milestone 1 uses scalper below 5 min; the guide's engine uses below 15. |

## Detectors (guide Section 5)

Every detector returns `flag`, `strength` (0-1), `episodes` and `trade_ids`. The thresholds of
score_v3 were calibrated in step E3b on synthetic training data only (dataset e3a3-b39bbd64962b,
generator v1.3) by the pre-registered rule: the highest F1 among candidates whose false-positive
rate is at most 5% ([v2 -> v3 changes](#v2---v3-changes-step-e3b)). A detector that cannot run
returns null for flag, strength and episodes, with a reason. With fewer than 10 closed trades, no
detector runs.

| Detector | Episode | Strength | Flag |
| --- | --- | --- | --- |
| revenge | A loss followed by the next entry within 5 min that has ≥ 2 × its risk (volume when a risk is unknown) or the same direction. The baseline is the same test after wins. | clip((rate - baseline) / 0.4, 0, 1) | strength ≥ 0.5 and ≥ 5 episodes |
| martingale (v3) | Within one losing streak, a run of ≥ 3 consecutive escalations: each entry has ≥ 2 × the volume of the losing trade that closed last before it (a geometric chain; no median-volume condition) | episodes / 3, capped at 1 | ≥ 1 episode **and** an escalation rate (episodes / losing streaks of 3+ losses) ≥ 0.25 (drives the cap of 40) |
| grid | At an entry, ≥ 3 same-direction positions open, each opened at a worse price than the one before; overlapping groups are merged. A group counts only when it averages down without protection: ≥ 2 positions without an initial stop, or the group's combined initial-stop risk above 3 × the history's median per-trade risk | groups / 3, capped at 1 | ≥ 3 groups |
| overtrading | A 2-hour window from an entry with more than 8 × the median entries per active 2-hour block; overlapping windows are merged | share of trades in bursts / 0.2, capped at 1 | ≥ 1 episode |
| tilt | A burst (as overtrading) with a window that starts within 4 h after the day's realised loss first passes 1% of the balance at the day's first close | episodes / 3, capped at 1 | ≥ 1 episode |
| no_stop (v3) | Trades without an initial stop, among those whose stop at entry is known (at least 10 of them) | the share without an initial stop | share ≥ 0.7. v2's measures (after-loss rate, first-trade days, stops removed in a streak) stay as details |
| stop_moved_away | With the opening stop known: a stopped loser whose closing stop is further from the entry, or removed (`mode: order_history`). Without it: a loser with R below -1.2 on the closing stop (`mode: proxy`). | share of stopped losers / 0.2, capped at 1 | ≥ 1 episode and strength ≥ 0.5 (share ≥ 0.1) |

**Validation status (step E3c; documentation only, no value changed).** Per detector, with the
training and validation precision / recall / F1 / FPR and what each is used for:
[model_card_detectors.md](model_card_detectors.md).

| Detector | Status | Used for |
| --- | --- | --- |
| revenge | validated with caveat (low recall) | flag in the report |
| martingale | validated with caveat (recall 0.31: 0.01-lot step, percent sizing, m = 2.0; grid flags 78% of martingale traders) | flag; Layer A cap 40 |
| grid | validated | flag |
| overtrading | validated with caveat: validation false-positive rate above target (0.069 against 0.05); not re-tuned, since re-tuning on validation would be selection on validation | flag (no cap) |
| tilt | experimental: not validated against the generator (it follows the guide, a burst after a daily loss; the generator's tilt is a larger risk after losses; training F1 0.05). Risk increase after losses is measured by `size_after_loss` and `tilt_score` | flag as experimental information (no cap, no weight) |
| no_stop | validated | flag (the no-stop cap of 50 uses the feature `no_sl_rate`, not this detector) |
| stop_moved_away | validated with caveat (low recall) | flag |

A constantly high frequency, which the burst-based overtrading detector does not measure, is
described by `trades_per_day_mean` and `trades_per_day_max`.

**Limitation.** The detectors are calibrated against our own generator's definitions of each
behaviour. Their real-world validity is checked later, on the demo persona accounts. Overtrading
and tilt measure something different from how the generator produces those behaviours (bursts
against the trader's own usual rate, not a high mean rate or a larger risk after losses), and their
calibrated F1 is low (step E3b results in generator.md).

## Layer A score (guide 8.1, decision 72)

Layer A is the rule-based part of the score, not the final score (decision 77 combines it with
Layer B later).

1. **Feature points.** Each scored feature maps to 0-100 by its piecewise-linear anchors, held at
   the end anchors beyond them.
2. **Axis sub-score.** The weighted mean of the axis's available features (all weights 1). An axis
   whose scored features are all unavailable is "not available", and its weight is spread over the
   others in proportion (decision 70).
3. **Total.** The weighted mean of the available axes: Risk 30, Discipline 20, Psychology 20,
   Entry quality 15, Performance 15.
4. **Caps,** applied after the total: martingale flagged → at most 40; no_sl_rate above 0.5 → at
   most 50.
5. **Points lost.** feature's effective weight × (100 - its points), where effective weight =
   axis share × feature share. The points lost sum to 100 - the total before caps. A cap adds its
   own line for the points it removes.
6. **Minimum trades.** Fewer than 10 closed trades: no score, with the reason. 10-29: low
   confidence. 30+: full confidence.

## v2 -> v3 changes (step E3b)

**Integrity statement.** Pre-registered as E3b-detectors-v1 (`preregistration_E3b.toml`, registry.md)
before any detector ran on the E3a3 dataset. The thresholds were chosen on the synthetic TRAINING
split only; validation was evaluated once, afterwards. The real trader and the demo fixtures were
never used. The v2 provisional flag rates per archetype on E3a3 training had been seen (disclosed).

- **Hashes:** `score_v2.toml` is unchanged (`1f1828380880525641d07ea5f3106e790b15456152d585a969f2a3554366dfcf`);
  `score_v3.toml`: `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e`.
- **Engine version:** `trader-eval/0.4`. The report schema's engine version constant moves with it.
- **Unchanged:** every feature setting, anchor, axis weight, cap and minimum; the v1 part of the
  report (milestone 1) and the golden snapshots.
- **The dataset build** (`tools/trader_synth/build_dataset.py`) pins `score_v2.toml`: every dataset
  so far was built with it and its manifest records that hash.

| Id | Change | Reason |
| --- | --- | --- |
| A2 | Martingale: an episode is a run of ≥ s consecutive escalations inside one losing streak, each ≥ m × the volume of the losing trade before it; the escalation rate counts streaks of ≥ s losses. v2's "also ≥ m × the history's median volume" is removed. | It hid the textbook doubling trader (0.5 → 1 → 2 → 4 lots), as found in E2c (tested: v2 misses it, v3 flags it). |
| A2 | No-stop: flag when the share of trades without an initial stop is ≥ q (at least 10 trades with a known stop at entry). | Rate based, not count based: two forgotten stops in 300 trades are not a no-stop behaviour (tested). |
| A3 | `return_concentration` is descriptive. | A trend-following gold trader normally earns most of the profit from a few large winners: it describes style, not quality (the reason planned_rr_median became descriptive in v2). |
| B2 | Detector thresholds (training F1 / FPR): revenge gap 5 min, risk 2 ×, scale 0.4, 5 episodes (0.369 / 0.049); martingale m 2.0, s 3, E 1, r 0.25 (0.372 / 0.047); grid 2 unprotected, risk 3 ×, 3 groups (0.567 / 0.042); bursts 2 h, 8 × (overtrading 0.259 / 0.049); tilt 1% daily loss, 4 h (0.047 / 0.038); no-stop q 0.7 (0.695 / 0.028); stop moved away 0.2 (0.283 / 0.027). | The pre-registered selection rule on training (generator.md, "Detector calibration (step E3b results)"). |

## v1 -> v2 changes (step E2c)

**Integrity statement.** The v1 results on the demo fixtures and on the real trader were seen
before this change. They are **not** a criterion for any v2 value.

- **How each change is justified:** by definition alone, as a measurement bias (across years,
  history lengths or trading styles) or as trading logic. The reason is in the table.
- **Detector thresholds that depend on data:** chosen later, in step E3, on synthetic training
  data only. Never on the real trader or the demo fixtures. Until then they are marked
  "provisional, calibrated in E3" in `score_v2.toml`.
- **Hashes:**
  - `score_v1.toml` is unchanged: `5caadde64ddb37c4acc415802dbf52932ed28d77c456f4f9278778aa277136b1`.
  - `score_v2.toml`: `1f1828380880525641d07ea5f3106e790b15456152d585a969f2a3554366dfcf`.
- **Engine version:** `trader-eval/0.3`.
- **Unchanged:** the v1 part of the report (milestone 1). The golden snapshots are unchanged.

| Id | Change | Reason |
| --- | --- | --- |
| A1 | Spread recording measured: per-bar median and 90th percentile by year and month (data_sources.md) | Decision 83: a 2018 and a 2023 history must be measured the same way. The export's recorded spread falls in October 2023 (median $0.25-0.27 before, $0.10-0.15 after), so any feature reading it would measure the two periods differently. |
| A2 | `spread_cost_r` and the ask side of sell excursions (`mae_r`, `mfe_r`, `entry_efficiency`, `exit_efficiency`) use one reference spread, $0.26: the median per-bar spread of 2016-01-19 to 2022-12-31 (the training price period, decision 74), rounded to $0.01, from 2,461,827 bars. `spread_cost_r` no longer needs candles. | The same trade costs the same in any year. The per-bar spread stays only where the engine features do not use it: the clock-offset check, the milestone-1 quotes, and the generator's cost model later. |
| A3 | `news_entry_rate` counts only NFP, CPI, FOMC statement, GDP advance and PCE (High). The FOMC press conference is left out. | These series exist on the same terms in every year 2016-2026 (tested). Press conferences were held at only four meetings a year before 2019, and their times are estimated. |
| A4 | Sessions on local exchange time with daylight saving: Europe/London for London, America/New_York for New York. | Fixed UTC hours put the same exchange hour into different sessions in summer and winter, and in the weeks between the US and UK clock changes. |
| B1 | `edge_pvalue` is descriptive. | A p-value grows with fewer trades even for a skilled trader, so it scores sample size, not quality. `expectancy_r` still scores the edge. |
| B2 | `planned_rr_median` and `tp_hit_rate` are descriptive. | They describe style: scalpers often plan R:R below 1 with a high win rate, and manual exits rarely hit the target. `profit_factor` already scores the combined result, the reason v1 gave for `win_rate` and `realised_payoff`. |
| B3 | `lot_cv` is replaced by `risk_cv`: the cv of risk per trade as a share of the balance, over trades with an initial stop, with no fallback to the volume. Anchors stay 0.2 / 0.6 / 1.5. | A trader who risks a fixed 1% has varying lots because stop distances vary; `lot_cv` punished that (tested: such a trader gets `risk_cv` 0 and 100 points). |
| B4 | `leverage_used_p95` anchors 10 / 40 / 150 (v1: 5 / 20 / 100). | On gold, a small account cannot open the minimum 0.01 lot below about 18x, so the v1 anchors scored account size, not behaviour. |
| B5 | Minimum qualifying observations per feature: 10 (v1: 5). `edge_pvalue` keeps its 4-week rule. | The same as the engine's minimum of 10 closed trades. With 5, a share or a median moves in steps of 20%. |
| B6 | `hour_entropy` anchors 0.6 / 0.8 / 0.95 (v1: 0.5 / 0.75 / 0.95). | A trader who trades only the London and New York hours (about 13 hours evenly, entropy 0.81) was punished. |
| B7 | `return_concentration`: share of gross profit from the top 10% of winning trades (the count rounded up); unavailable with fewer than 20 winners. Anchors 0.35 / 0.6 / 0.9 (v1: 0.2 / 0.5 / 0.9 on the best 3 trades). | The best 3 trades are a larger share of a short history than of a long one. The new anchors are set by definition (see the open choices below). |
| C1 | Martingale: a step also needs ≥ m × the history's median volume. The flag needs ≥ E episodes **and** an escalation rate (episodes / losing streaks of 2+ losses) ≥ r. Provisional m = 1.5, s = 2, E = 3, r = 0.25. The cap of 40 still applies on the flag. | One doubled trade after a small loss, or one episode in a long history, is not a martingale strategy. Calibrated in E3. |
| C2 | Grid: a group also needs averaging down without protection: ≥ 2 positions without an initial stop, or the group's combined initial-stop risk > 2 × the history's median per-trade risk. Flag at ≥ G groups, provisional G = 2. | Scaling in with stops inside normal risk is not a grid (tested). Calibrated in E3. |
| C3 | Revenge, tilt, overtrading, no-stop and stop-moved-away keep their v1 structure; their thresholds are marked provisional. | Calibrated in E3. |

Effect of C1 on the score tests: the hand-made "worst trader" doubled 0.5 → 1 → 2 → 4 lots. Its
median volume is 2 lots, so only the 4-lot trade cleared 1.5 × the median, and no streak had two
steps. Its streaks now run to 8 lots. This follows from the C1 rule as written, and is a point for
the E3 calibration of m.

## Open choices (for the project owner)

Version 1 was set before the engine ran on any report. Its hash at that moment was
`5caadde64ddb37c4acc415802dbf52932ed28d77c456f4f9278778aa277136b1`, and the file is kept unchanged.
The values below are those of score_v2, unchanged in score_v3. Each change from v1 has its reason in the table above.
Changing any value is a new file with a new hash.

**Anchors from the guide (8.1), unchanged:**

| Feature | Anchors |
| --- | --- |
| no_sl_rate | 0 / 15% / 50% |
| risk_pct_median | 1% / 3% / 8% |
| size_after_loss | 1.0 / 1.4 / 2.0 |
| disposition_ratio | 1.0 / 1.6 / 3.0 |
| max_drawdown | 5% / 15% / 40% |

**Anchors chosen for features the guide gives none (100 / 50 / 0 points):**

| Feature | 100 / 50 / 0 points at |
| --- | --- |
| risk_pct_p95 | 2% / 5% / 15% |
| max_loss_pct | 2% / 5% / 20% |
| loss_beyond_sl_rate | 0 / 10% / 30% |
| exposure_peak | 2% / 6% / 20% |
| leverage_used_p95 | 10 / 40 / 150 (v2, B4) |
| risk_cv | 0.2 / 0.6 / 1.5 (v2, B3; lot_cv's anchors) |
| trades_per_day_cv | 0.5 / 1.0 / 2.0 |
| hour_entropy | 0.6 / 0.8 / 0.95 (v2, B6) |
| early_close_rate | 10% / 30% / 60% |
| weekend_hold_rate | 0 / 10% / 30% |
| reentry_gap_after_loss | 1.0 / 0.5 / 0.2 |
| martingale_index | 0 / 0.3 / 0.7 |
| tilt_score | 1.0 / 1.5 / 3.0 |
| overconfidence | 1.0 / 1.5 / 3.0 |
| pnl_after_loss | 0 / -0.25 / -1.0 R |
| same_side_reentry | 0.5 / 0.7 / 0.9 |
| mae_r | 0.3 / 0.6 / 1.0 |
| entry_efficiency | 0.7 / 0.5 / 0.3 |
| exit_efficiency | 0.7 / 0.4 / 0.1 |
| news_entry_rate | 2% / 10% / 30% |
| spread_cost_r | 0.05 / 0.15 / 0.40 |
| chase_rate | 5% / 15% / 40% |
| profit_factor | 1.8 / 1.1 / 0.6 |
| expectancy_r | 0.3 / 0 / -0.5 |
| sharpe_trade | 0.2 / 0 / -0.2 |
| skill_vs_random | 0.9 / 0.5 / 0.2 |
| return_concentration | 35% / 60% / 90% (v2, B7) |

**Other choices:**

- **Scored or descriptive.** Descriptive features are reported, never scored.
  - realised_payoff and win_rate: their meaning depends on each other; profit_factor scores the
    combination.
  - planned_rr_median and tp_hit_rate (v2, B2): they describe style, for the same reason.
  - edge_pvalue (v2, B1): it scores sample size.
  - trend_alignment: the guide says it is not good or bad alone.
  - trades_per_day mean and max: the guide says the limit depends on style.
  - mfe_r: it is the mirror of mae_r.
- **Weights within an axis.** All features have weight 1.
- **Minimum sample.** 10 qualifying observations per feature (v2, B5). Two exceptions:
  edge_pvalue also needs 4 trading weeks; return_concentration needs 20 winning trades.
- **Detector thresholds.** All provisional, calibrated in E3.
  - Flag at strength 0.5 with 2 episodes: revenge, no-stop.
  - Martingale: 3 episodes and an escalation rate of 0.25.
  - Grid: 2 unprotected groups.
  - Full strength at 3 episodes (martingale, grid, tilt) or at 20% of trades (bursts, stop moved
    away).
- **return_concentration anchors (B7), chosen by definition.**
  - Equal winners give 0.10.
  - An exponential spread of winners gives about 0.33, since the top-p share is p(1 - ln p).
  - Hence 100 points at 0.35, 50 points at 0.6 (most of the profit from a tenth of the winners),
    and 0 at 0.9.
- **Definitions the guide leaves open:**
  - tilt_score is a product of the rate ratio and the size ratio;
  - same_side_reentry uses the 30-minute window;
  - the chase window is 75 minutes of M1 (15 M5 bars) against ATR(14, H1);
  - return_concentration divides by gross profit, not net;
  - the weekend probe is Saturday 12:00 on the history clock;
  - sessions use each exchange's local clock with daylight saving (v2, A4);
  - ATR uses a simple mean, not Wilder's smoothing;
  - the reference spread is the median of the training price period (v2, A2).
- **Conventions:**
  - the balance, not equity with floating P&L, is the base of every share;
  - an equal-volume Close By pair closes at the midpoint of its two opens;
  - profit_factor is unavailable, not infinite, without a losing trade;
  - martingale_index is 0 when every volume is equal.
