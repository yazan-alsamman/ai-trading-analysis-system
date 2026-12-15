# Gold's reaction to scheduled US news: size forecast (registration)

**Status: revised 2026-11-30; disclosure, Option 1 decision, E2 family rule and power statement
2026-12-01 (end of §13). Approved by Fadi on 2026-12-01 at commit `a9df605` (§13).**
Author: Yazan (with Claude). Reviewer: Fadi. Repository home once approved:
`ai-service/docs/news/PREREG_NEWS.md`. No outcome may be computed before Fadi approves this text
(the date and the approving commit are written in §13). Changes after approval are dated addenda,
written before the run they affect.

This continues `docs/vol/VOL_FORECAST.md` (part 1 passed: the scheduled calendar is the gain in
forecasting gold's daily volatility). That work read only the **time, currency and importance** of
each release and never its values. This registration asks whether the **size** of gold's move in
the minutes after a release can be forecast better, before the release (from what is scheduled) and
after it (from the surprise, actual minus forecast). Direction is not the product: the research
record says gold's direction is not forecastable for trading, and nothing here changes that claim.
No trade is simulated.

## 1. Questions and hypotheses

| Id | Stage | Question | Role |
| --- | --- | --- | --- |
| **E1** | A, before the release | A model of the 60-minute reaction size beats the three baselines (§7) | **primary** |
| **E2** | B, at the release | Adding the surprise (§5.3) to stage A improves the size forecast | **primary** |
| E3 | B | The sign of the USD-signed surprise explains the sign of gold's first 1 and 15 minutes (expected: USD-positive surprise, gold down) | secondary, descriptive; **no trading claim** |
| E4 | C, 5 minutes after | The first 5 minutes' realised move improves the forecast of the rest of the hour | secondary |
| E5 | FOMC only | The tone of the Fed statement (§5.5) adds to the FOMC reaction size | secondary, exploratory (few events) |
| E6 | A and B | E1 and E2 hold on EURUSD (only if Fadi provides the data) | secondary, generalisation |

H0 for every row: no improvement. Primary results decide what is served (§11); secondary results are
reported whatever they show.

## 2. Data

- **Prices:** INZO MT5 XAUUSD M1 history (bid OHLC, spread in points in the raw export and dollars in the processed handoff), read only through
  `app.data.raw.HistoryExport` (stops at the lockbox start, 2026-01-10), or Fadi's research store
  `data/processed/XAUUSD/` built from it. Server clock Europe/Athens, converted to UTC before use.
  Fadi reports no GOLD-style daily summary bars in the INZO data. See G2 for hourly bars recorded as minutes.
- **Calendar (primary):** the MT5 calendar export of `tools/mt5/ExportCalendar.mq5`
  (`calendar_history.csv`, 2010-2026, `time_utc`, importance, actual, forecast, previous, revised),
  read with `app.discovery.calendar.read`.
- **Calendar (comparison only):** ForexFactory history (Kaggle dataset; licence to be checked before
  use, §12). Used only for the forecast-quality comparison (§3, G4) and the robustness rerun (§8.5).
- **Fed statements (E5 only):** the FOMC statement texts from federalreserve.gov, 2012 onward.
- **Splits (D23, `app/config/research.toml`):** development 2012-01-01 to 2018-01-01; walk-forward
  2018-01-01 to 2024-07-01 (thirteen 6-month test windows, expanding train from 2012, purge +
  1-day embargo); secondary holdout 2024-07-01 to 2026-01-10 (prior exposure of gold data disclosed).
- **Final test:** the platform's own XAUUSD 1-minute candles from the cTrader feed (backend
  `candles_1m`), 2026-01-12 onward, with the MT5 calendar. Read **once**, after the models are frozen
  (§9). Fadi's 2026 lockbox files are not used.

## 3. Data gates (run on the development period only, before any model; each must pass)

| Gate | Check | Pass rule |
| --- | --- | --- |
| G1 clock | For NFP and CPI m/m release days 2012-2017: the unique largest 1-minute high-low in the 21-minute window occurs on the MT5 release minute or the next minute. Report exact-minute share separately and report departures from 08:30 New York. Incomplete windows and ties are reported and do not count as matches. | ≥ 95% of assessed releases |
| G2 summary bars | Flag top-of-hour bars with a 60-minute next gap, tick volume in the thousands and zero spread. Report counts by year and exclude UTC days whose median within-day gap is ≥ 30 minutes. | reported and excluded |
| G3 gaps | At most one missing minute in [t0 − 60m, t0 + 60m) and all 21 bars in [t0 − 10m, t0 + 10m] present. Apply to event, placebo and final cTrader windows. | count exclusions per year for all three rules. Sensitivity: original outer-window limit plus release bar only. Also report counts for the original limit alone |
| G4 forecast quality | Per event: forecast coverage per year; share of releases with forecast exactly equal to actual; MT5 vs ForexFactory surprise correlation and sign agreement on matched releases | events with coverage < 80% of their releases are dropped from stage B; an equality share far above the event's history is investigated before any model |
| G5 sanity | For NFP and CPI: sign of the USD-signed surprise against the sign of gold's first-minute return | reported; a near-zero association means the forecast does not represent expectations and E2 is run with this stated |

If G1 fails, the work stops until the clock is fixed. Gates read prices only in the development
period and only around releases; they compute no model loss.

## 4. Events and release clusters

- **Scope:** USD releases of MT5 importance 3 (high). If fewer than 1,200 clusters remain in
  2012 to 2024-07 after the gates, importance 2 is added (decided on the count, before any outcome).
- **Cluster:** all in-scope USD releases with the same `time_utc` minute form one row (for example
  NFP, unemployment rate and average hourly earnings at 08:30). t0 = the open of that minute.
- **Lead event:** the first present in this fixed priority list: Fed Interest Rate Decision,
  Nonfarm Payrolls, Core CPI m/m, CPI m/m, Core PCE Price Index m/m, GDP q/q, Retail Sales m/m,
  ISM Manufacturing PMI, ISM Non-Manufacturing PMI, Durable Goods Orders m/m, Initial Jobless Claims, then any other (alphabetical).
- **Overlap:** if another importance-3 USD cluster falls inside (t0, t0 + 60m), the row is kept for
  the 15-minute target and dropped from the 60-minute target. Exception: for an FOMC cluster the
  press conference (t0 + 30m) is part of the event, not an overlap.
- **Unscheduled:** releases or Fed decisions not in the calendar a day before (for example the
  March 2020 emergency cuts) are excluded.
- **Non-USD:** an importance-3 release of EUR, GBP, JPY or CNY inside [t0 − 15m, t0 + 60m) is a
  0/1 feature, not an exclusion.
- Validate exact priority-list and Appendix A names against the MT5 calendar before clustering. Fail with the missing names rather than silently using alphabetical fallback for a configured name. Core PPI m/m, Prelim UoM Consumer Sentiment, Building Permits, Housing Starts and Trade Balance enter only if importance 2 is enabled and the rows qualify.
- **USD sign table (Appendix A):** for each event, whether an actual above forecast is
  USD-positive (+1) or USD-negative (−1). Frozen with this text.

## 5. Targets and features

### 5.1 Targets (scale-free)

For window W in {15, 60} minutes, with P the close of the last bar before t0:

- **Primary target:** y_W = log( (max high − min low over [t0, t0 + W)) / P ).
- Second readout (never decisive): log of |close(t0 + W − 1m) − P| / P (less sensitive to spread
  spikes).
- E3 target: the signed log return over [t0, t0 + 1m) and [t0, t0 + 15m).
- E4 target: log range over [t0 + 5m, t0 + 60m) / P.
- Dollar ranges are computed only for display (§11).

### 5.2 Stage A features (known before t0)

Lead event (categorical), number of releases in the cluster, number of importance-3 releases,
`fomc`, `fomc_sep` (March / June / September / December meeting), `fomc_presser` (a press conference
scheduled), log realised variance of 1-minute returns over [t0 − 60m, t0) and over the previous
New York day, log(ATR(14, 15m) / P), Fadi's M3 daily volatility forecast for the day
(`vol-m3-15m-v1` inputs, no news value read), hour of day (New York), weekday, the lead event's
median past y_60 (expanding, past releases only, at least 8, else a 0/1 "no history" flag), the mean
spread over [t0 − 15m, t0) in units of P, the non-USD flag (§4).

### 5.3 Stage B features (stage A + the release)

For each release, z = (actual − forecast) / sd of that event's past surprises (expanding window,
past releases only, at least 8; otherwise z is missing with a flag). Cluster features: z of the lead
event, max |z|, net USD z = sum of sign × z (Appendix A), |net USD z|.

### 5.4 Stage C features (stage B + the first 5 minutes)

Stage C runs at **t0 + 5 minutes**. Use the five completed M1 bars with opens at t0 through t0 + 4m. P is the close at t0 − 1m. Compute log((max high − min low) / P) and log(|close(t0 + 4m) − P| / P). A missing reference close or any missing input bar leaves the features unavailable. Zero range or zero absolute move makes its respective log feature undefined and is counted separately. No imputation is applied in the development audit.

The primary 15- and 60-minute range windows still start at t0. The Stage C E4 target starts at t0 + 5m. The bar opening at t0 + 5m is the first possible E4 bar and is outside the feature window. Neither feature uses the minute at which a maximum occurs.

### 5.5 Fed statement tone (E5)

Hawkish-minus-dovish score of each FOMC statement, sentence-level, with the FOMC-RoBERTa classifier
released with "Trillion Dollar Words" (Shah, Paturi and Chava, ACL 2023), averaged over sentences;
feature = this score minus the previous statement's score. Model and version are pinned in the
addendum that confirms availability, before any run.

## 6. Models (all frozen here)

| Id | Model |
| --- | --- |
| **B1** | Lead event's median past y (expanding), no fit |
| **B2** | OLS of y on B1's value and the pre-event log realised variance |
| **B3** | Volatility only: OLS of y on the stage A volatility terms (pre-event RV, previous day RV, ATR, M3), no event information |
| **QL** | Linear quantile regression, quantiles 0.2 / 0.5 / 0.8, stage features, L1 penalty chosen by inner time-series CV on the train set only |
| **QG** | LightGBM quantile (0.2 / 0.5 / 0.8): num_leaves 7, n_estimators 300, learning_rate 0.03, min_child_samples 50, subsample 0.8, colsample 0.8, seed 20261118, no early stopping |
| QN (secondary) | MLP, two hidden layers of 32, pinball loss, fixed 200 epochs, seed 20261118 |

Each candidate is fitted per stage (A, B, C) on that stage's features. Quantile crossing is fixed by
sorting the three predictions. **Calibration:** split-conformal quantile regression (CQR) on the last
25% of each train set (by time, purged), adjusting the 0.2 and 0.8 quantiles to 60% nominal coverage.

## 7. Evaluation

- Walk-forward as §2: each test window is forecast by models fitted on every earlier cluster whose
  60-minute window ended at least 1 day before the window starts.
- **Loss:** the mean pinball loss over the three quantiles, per cluster, on y_60 (primary) and y_15.
- **Block bootstrap:** 4-week blocks, 10,000 resamples, seed 20261119, one-sided.

### 7.1 E1 (stage A)

The candidate (QL or QG, whichever has the lower development-period loss, chosen on 2012-2017 by
inner walk-forward **before** the walk-forward is read) against each of B1, B2 and B3.
**E1 passes** if all hold:

1. mean pinball loss below each baseline with Holm-adjusted p < 0.05 (three comparisons);
2. below the best baseline in at least 5 of the 7 test years 2018-2024 (2024 = its first half);
3. below the best baseline on the secondary holdout alone (consistency, not fresh evidence);
4. conformal 20-80 coverage on the walk-forward between 55% and 65%.

### 7.2 E2 (stage B)

Stage B of the same model family against its stage A, on clusters with a valid z. **E2 passes** if:

1. mean pinball loss lower, one-sided p < 0.05 (Holm with E1's family);
2. **permutation check:** z shuffled within each lead event type (1,000 permutations, refit each)
   gives a loss gain below the real one in at least 95% of permutations;
3. lower in at least 5 of the 6 years 2019–2024 (2024 is partial). Stage B inherits the Stage A model family, chosen on 2012-2017 only as in §7.1 (see the decision at the end of §13). Build surprise history with eligible prior MT5 observations, with the existing minimum history rule. Fed chair speeches and testimonies without numeric actuals are excluded from E2.

### 7.3 Placebo (both primaries)

The final stage A model is run at placebo times: the same New York clock time and weekday, one and
two weeks before each real cluster, where no importance-2 or -3 USD release falls inside the window,
with the event features set as if the event had occurred. Its gain over B3 on placebo rows must not
be significant (p > 0.05). A significant placebo gain fails E1.

### 7.4 Secondary

- E3: OLS of the signed return on net USD z with weekly block bootstrap intervals; per lead event.
  Reported as association only.
- E4: stage C against stage B on the E4 target; same test as §7.2 point 1.
- E5: on FOMC clusters only, stage A + tone vs stage A; bootstrap by meeting; reported with its
  small sample (about 8 meetings a year).
- E6: §7.1 and §7.2 rerun on EURUSD with its own costs-free targets, if the data arrive.

## 8. Reported with it (decide nothing)

1. Event study: mean and median y_15 / y_60 per lead event and year; average absolute return
   path from t0 − 30m to t0 + 120m for NFP, CPI and FOMC.
2. Gate results G1-G5 in full.
3. Feature importance (SHAP) of the final QG per stage.
4. Calibration: coverage per year and per lead event.
5. Robustness: E1 and E2 rerun with ForexFactory forecasts in place of MT5's (stage B only), with
   targets winsorised at the train set's 0.5% / 99.5%, and on the second-readout target.
6. Counts dropped by every rule, per year.

## 9. Data use

- 2012-2017: gates, feature checks, choosing between QL and QG (§7.1), any debugging. No look at the
  walk-forward or later before §7's code is committed.
- Walk-forward: one run of the registered comparisons. A rerun only after a dated addendum (bug fix),
  logged as a new look.
- Secondary holdout: read once, in the same run.
- Final test (2026 FxPro cTrader, a separate source from INZO MT5; verify bid bars and apply G3): read once, after the frozen models and their code commit are recorded.
  Reported as the out-of-sample figure; decides nothing about the registered pass rules.

## 10. Bookkeeping

Code: `app/research/news_impact.py`, `python -m app research news-impact gates|run|final`, committed
before each run. Reports: `docs/news/gates.md`, `docs/news/result.md`, `docs/news/final_test.md`.
Every run is logged in `docs/phase3/TRIALS.md` as a forecast look: it simulates no trade and adds
nothing to N for the Deflated Sharpe of any strategy.

## 11. Serving (after the result; not part of the test)

Served only for stages that pass. Output per upcoming cluster: expected 15 / 60-minute range in
dollars (p20 / p50 / p80) before t0; updated at the release (stage B) when the actual arrives within
5 minutes, otherwise at t0 + 5m (stage C, if E4 passes); each forecast stored with its stage, model
version, source of the actual and its arrival time. Live actual source: an MQL5 service on the MT5
terminal pushing calendar values to a backend endpoint; official BLS / BEA / Census APIs as backup;
ForexFactory is display only. A frozen model version changes only by a new registration.

## 12. Open before approval

1. Fadi: confirm the data (XAUUSD M1 history, `calendar_history.csv`), and whether XAUUSD has
   summary bars.
2. Fadi: check Appendix A and the lead priority list.
3. Check the ForexFactory Kaggle dataset's licence.
4. Confirm the FOMC-RoBERTa model is available and pin its version (else E5 uses a registered
   alternative in an addendum).
5. Fadi: agree to run the MQL5 calendar service on the MetaTrader VPS (serving only).

## 13. Approval

Fadi’s November 27 review confirmed Appendix A and accepted the draft subject to amendments. The reviewer reported zero USD high-importance forecast coverage through April 2017, around 70% for May–December 2017 and 82–87% from 2018. Verify these on receipt. Stage A is the development track and MT5 stays the primary forecast source. ForexFactory remains a comparison source. FOMC text and live MT5 service details are separate from this development intake. The threshold ‘tick volume in the thousands’ is represented provisionally as at least 1,000 for the diagnostic hourly-bar flag. The daily-gap exclusion does not depend on that threshold.

Approved by: **Fadi** · Date: **2026-12-01** · Commit: **`a9df605b8a18a5d07cd041a82f28a68e52e6deb3`**
(email to Yazan, 2026-12-01 16:52 UTC: "I checked a9df605 and approve both registrations as written
at that commit"). Any later change to this text is a dated addendum written before the run it
affects.

### Post-hoc clock amendment · 2026-11-30

Fadi's follow-up accepts the INZO clock for research with a documented exception to the original clock gate. Preserve the original independent M1 result of 134/144 at zero lag and 8/10 in DST-mismatch weeks. Reassess clock alignment after excluding the release minute and the two minutes on either side. Use common UTC return timestamps across lags −3 to +3 and exclude comparisons if either return is in that interval. Peak timing stays descriptive.

Before model training or evaluation, separately exclude a release if either source lacks the release-minute close or if fewer than 55 of the 61 inclusive ±30-minute close-to-close return pairs are present. Do not impute. Save excluded releases and reasons. Keep the full-window G3 checks documented separately. Fadi advised against a tick investigation and against features or labels based on the exact peak minute. The research choice is fixed at **+5 minutes** on 2026-11-30, using the Stage C horizon already specified in §5.4.

The amended development audit yielded 132/133 eligible releases at zero lag, 9/9 eligible DST-mismatch releases at zero, and median zero-lag correlation 0.9956. On the original 138 assessable releases it yielded 137/138, so Fadi's expected 138/138 is not reproduced with common support and the exclusion applied to both feeds. All eleven coverage exclusions lacked the release close. Five also had fewer than 55 paired returns. The remaining eligible nonzero case is NFP on 2014-09-05 at 12:30 UTC. Its preferred lag is −3 in the trimmed release window (correlation 0.5176 versus 0.3500 at zero), and zero in the preceding and following hour-centered windows (0.9840 and 0.9815). It remains in the eligible denominator without a timestamp correction. The gate analysis used the pinned Dukascopy mirror already documented in the notebook.

### Disclosure of looks before approval · 2026-12-01 (corrected after Fadi's review the same day)

Before this text was signed, exploratory stage A forecasts were scored on development 2012-2017
**and on walk-forward years 2018 to 2023** (`notebooks/news/02`-`08`; logged in
`docs/phase3/TRIALS.md`). The models used there are not the registered ones: NFP and CPI only,
same-event historical quantiles or a 4-feature linear quantile regression, p20-only calibration on
the last 16 settled errors, no M3. Reported coverage fell short of 60% (2022: 9/24 and 8/24;
2023: 12/23 and 13/23).

- **2018 was used for a choice, not only for scoring.** Notebook 02 calibrates the 60-minute
  forecast only. The 15-minute p20 calibration first appears in notebook 03 as an exploratory step,
  after 2018 had shown 6/24 coverage, and notebook 04 keeps it "fixed from 2018".
- **G1.** As first written it failed (90/144 exact, 103/144 within one minute). The clock
  amendment above was written after that result; the amended check gave 132/133 at lag zero.
- **When §5 to §7 were written is unknown.** This text and notebooks 02-08 entered the repository
  in one commit (`50c65fd`), both dated 2026-11-30, and Yazan does not know whether the registered
  models, CQR and the 60% target were written before or after the 2018-2023 looks. They are treated
  as possibly written after seeing those results.
- **Unread data.** The secondary holdout (2024-07 to 2026-01-09) is not fresh: `research.toml`
  already discloses prior exposure, §7.1 point 3 calls it "consistency, not fresh evidence", and
  `docs/vol/VOL_FORECAST.md` read news days to 2024 and on the holdout at the daily level (not the
  minutes after a release). Walk-forward 2024-01 to 2024-06 has not been read at any level for this
  question. **The 2026 cTrader final test is the only data that nobody has read.**

### Decision on the looks · 2026-12-01 (Yazan; Fadi recommended the same in his review)

- **E1 (stage A): Option 1.** 2012-2023 are development for E1. E1 is judged on 2024-01-01 to
  2026-01-09 only (walk-forward window 13 plus the secondary holdout, read once in the same run),
  with the replacement pass rules below. The 2026 cTrader test stays the out-of-sample figure (§9).
- **E2 (stage B): stays on the registered walk-forward and pass rules (§7.2).** No notebook used
  the surprise, so stage B has not been looked at. Every E2 report states that stage A for NFP and
  CPI was read on 2018-2023 by the exploratory models above.
- **E2's model family is chosen on 2012-2017 only**, by §7.1's original rule (lower development
  loss of QL or QG at stage A, inner walk-forward), and not on 2012-2023 as E1 now is. E1 and E2
  may therefore use different families; each is fixed before its own test period is read.
- **E2 disclosure, the power run.** The E1 power run below (2026-12-01, `3dd0708`) fitted the
  registered stage A models, both families, on six-month windows 2015-2023, which include E2's
  test years 2018-2023. On those years QL had lower loss than QG (0.1425 against 0.1490) and than
  every baseline. That is a look at stage A, not at the surprise, on E2's test years; every E2
  report states it, together with the exploratory looks above.

**E1 pass rules under Option 1 (replace §7.1 for E1 only).** E1's candidate (QL or QG) and the
CQR settings are chosen on 2012-2023 by inner
walk-forward before 2024 is read. Window 13 (2024-01 to 2024-06) is forecast by models fitted on
2012-2023 (purge + 1-day embargo, as §7); the secondary holdout by models refitted on all data to
2024-06-30, as registered. **E1 passes** if all hold on the pooled 2024-01-01 to 2026-01-09 clusters:

1. mean pinball loss on y_60 below each of B1, B2 and B3, Holm-adjusted one-sided p < 0.05 (block
   bootstrap as §7, 4-week blocks);
2. below the best baseline in each of the two periods 2024-01-01 to 2024-12-31 and 2025-01-01 to
   2026-01-09 (replaces "5 of 7 years");
3. conformal 20-80 coverage on the pooled period between 55% and 65%;
4. the placebo check of §7.3 on the same period.

**Power statement (counts and development data only).**
`python -m app research news-impact count --start 2024-01-01 --end 2026-01-10` reads only the
calendar and bar timestamps (no price, target or feature); the count of usable E1 clusters (G3 pass,
no 60-minute overlap) is entered here: **n = 551** (counted 2026-12-01 at `5cebe4d` on Yazan's
PC, INZO M1 timestamps only: 643 clusters, 635 pass G3, 551 usable for y_60; they fall in 27
four-week blocks, 20.4 per block; 32 sparse days dropped). The smallest detectable effect is
computed by `python -m app research news-impact power --clusters <build output ending 2023-12-31>`
(`app/research/news_models.py`), which refuses any cluster from 2024-01-01 on. It fits the stage A
models of §6 (B1, B2, B3, QL, QG with CQR; without M3, not yet joined) on six-month walk-forward
windows 2015-01-01 to 2023-12-31, each on all earlier clusters with the §7 purge and embargo; takes
the candidate (QL or QG) with the lower development loss and the best baseline; and computes the
per-cluster loss difference d. With SD_b the standard deviation of four-week block means of d,
MDE = (1.645 + 0.8416) × SD_b / √27 (one-sided 5%, 80% power, 27 E1 blocks), reported in loss units
and relative to the best baseline's development loss: **MDE = 0.0052 (3.6% of B_best) at 80%
power** (run 2026-12-01 at `3dd0708` on Yazan's PC, INZO M1 to 2024-01-01: development mean loss
B1 0.1596, B2 0.1453, B3 0.1676, QL 0.1425, QG 0.1490; candidate QL, best baseline B2; SD_b 0.0108
over 118 development blocks). The development difference QL minus B2 is -0.0028 (2.0% of B2),
about half the MDE: if the E1 effect is the size seen in development, E1 has well under 80% power
to detect it. A negative E1 with an MDE above the effect of interest is reported as
inconclusive, not as no effect. The run also showed that the calendar has no forecast values
before late 2017 (no surprise z for every cluster 2012-2016 and 293 of 343 in 2017; about 55-66 a
year from 2018); this does not touch E1 (stage A has no surprise) and E2 starts in 2018.

Code for the registered run will move from the notebooks into `app/research/news_impact.py`
(§10) before any registered run.

### Addendum 1: E7, market-uncertainty features (secondary) · 2026-12-02, before the registered run

Written by Yazan (with Claude) after approval at `a9df605` and before the registered run at `3eefc6e`
has been executed. Nothing in E1-E6, their models, splits or pass rules changes.
**Approved by Fadi on 2026-12-02** (reported by Yazan at 11:00 UTC; text at `dd14c39`), before the
registered run. Code: `app/research/news_e7.py` (features, no-look-ahead tests in
`tests/test_news_e7.py`) and stage `E7` in `app/research/news_models.py`. Results go in the run's
result file under `E7`; E7's y_15 loss and SHAP are not computed and are reported as not run.

**Question.** E7: adding four pre-release market-uncertainty features to stage A improves the
60-minute reaction-size forecast. Secondary: reported whatever it shows; it decides nothing served.

**Features (stage A + E7).** All known before t0, from free data, as-of the previous completed New York
day (the value dated the day before t0's New York date):

| Name | Definition | Source |
| --- | --- | --- |
| `gvz_log` | log of the CBOE Gold ETF Volatility Index close | FRED `GVZCLS` |
| `gvz_chg5` | log(GVZ) minus log(GVZ) five trading days earlier | FRED `GVZCLS` |
| `ust2y_vol20` | SD of daily changes of the 2-year Treasury yield over the previous 20 trading days | FRED `DGS2` |
| `lead_absz_3` | mean \|z\| (z as §5.3) of the lead event's previous 3 releases with a valid z; missing with a 0/1 flag if fewer than 3 | MT5 calendar |

A FRED value missing on that day takes the last earlier value up to 5 trading days back; otherwise
missing with a 0/1 flag. `lead_absz_3` uses z after the G4 coverage rule (the same z as stage B);
clarified 2026-12-02 before the run. FRED CSVs are downloaded once, stored untracked with their SHA-256 and download
date in the run log; no revised-vintage issue applies (market series, not revised). Each feature gets an
append-future-rows no-look-ahead test before the run.

Considered and left out, decided now: nowcast gaps (Cleveland Fed, GDPNow; archived vintages not
verified), F2 headline sentiment (no point-in-time headline history for 2012-2023), Fed funds futures
probabilities (licensed CME data).

**Model and test.** The family E1 selects (QL or QG) with its registered settings, refitted on stage A
+ E7 features on exactly E1's folds (window 13 and the secondary holdout, §"E1 pass rules under
Option 1"), with the same CQR. E7 is computed **in the same run** as E1, so 2024-01-01 to 2026-01-09 is
read once. Statistic: mean pinball loss on y_60 of (stage A + E7) minus stage A, one-sided 4-week block
bootstrap (10,000 resamples, seed 20261202). E7 is supported if p < 0.05 and the difference is negative
in both periods 2024 and 2025-01-01 to 2026-01-09. Also reported: y_15, SHAP of the four features,
coverage. No E7 feature is chosen, dropped or transformed after this text.

**Power.** E1's MDE (0.0052, 3.6% of B2, 27 blocks) applies to E7 as well; a negative E7 below that
size is reported as inconclusive.

**Use of a pass.** E7 changes nothing in §11 serving. A supported E7 motivates a new registration
whose model is scored once on the 2026 cTrader final test; in this run the final test reports E7's
model beside E1's, decides nothing, as §9.

## Appendix A: USD sign of a positive surprise (actual above forecast)

| Event | Sign | Event | Sign |
| --- | --- | --- | --- |
| Nonfarm Payrolls | +1 | Unemployment Rate | −1 |
| Average Hourly Earnings m/m | +1 | ADP Nonfarm Employment Change | +1 |
| Initial Jobless Claims | −1 | JOLTS Job Openings | +1 |
| CPI m/m, Core CPI m/m, CPI y/y | +1 | PPI m/m, Core PPI m/m | +1 |
| Core PCE Price Index m/m | +1 | GDP q/q | +1 |
| Retail Sales m/m, Core Retail Sales m/m | +1 | Durable Goods Orders m/m | +1 |
| ISM Manufacturing PMI | +1 | ISM Non-Manufacturing PMI | +1 |
| CB Consumer Confidence Index | +1 | Prelim UoM Consumer Sentiment | +1 |
| Building Permits, Housing Starts | +1 | Fed Interest Rate Decision | +1 |
| Trade Balance (less negative = above forecast) | +1 | any event not listed | excluded from net USD z |

### Addendum 2: B2 as a displayed descriptive baseline (§11) · 2026-12-04, before the 2026 read

Written by Yazan (with Claude) on 2026-12-04 after Fadi agreed in principle by email the same day
(subject "Re: News-impact registered run: E7 follow-up registration"); to be signed with
`PREREG_E7_FINAL.md`. §11 serves only stages that pass. This addendum adds one exception, as a product
decision and not as a research result: **B2** (OLS of y_60 on the lead's past median and the hour
RV, residual quantiles) may be shown before each USD importance-3 release as the 20-80 range of the
60-minute move in dollars, labelled as a **descriptive baseline and size estimate (no direction)**,
never as a model that passed. Conditions: it starts only after the single read of the 2026 cTrader
test (`PREREG_E7_FINAL.md`); the coverage shown is B2's coverage measured on that cTrader data, not on
INZO; a lead event whose 2026 coverage is outside 45-65% is hidden or flagged; the shown B2 is a frozen
version whose hash is in `docs/news/final_freeze.json`. No loss of any model is computed on live data
after D (2026-11-10).
