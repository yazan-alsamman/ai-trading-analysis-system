# Model card: Layer B outcome model (`layer-b-v1.1`) and the final score (steps E4b and E4c)

Decisions 76 and 77. Layer B estimates the probability that a trader's next 6 months are "good";
the final score combines it with the rule-based Layer A. Code: `tools/trader_synth/layer_b.py`
(training), `app/trader/final_score.py` and `app/trader/engine/bootstrap.py` (run time).
Pre-registration: E4b-final-v1 (`tools/trader_synth/config/preregistration_E4b.toml`, SHA-256
`45cebe46…876c`, in registry.md), frozen before Layer B was fitted; the intercept offset and the
short-history band rule: E4c-corrections-v1 (`preregistration_E4c.toml`, `e81b3080…713b`), frozen
before either was applied. Figures: `figures/E4b/`
(notebook `05_layer_b_and_final_score`).

## Target

good = 1 when, over the hidden 6-month window after the history, the closed-balance maximum
drawdown stays at or below 30% and the net return is above 0. A blown account (balance at or below
10% of the start) is good = 0. The outcome is simulated by the generator (v1.3); one row per
trader, blends included.

| | Traders | Share good |
| --- | --- | --- |
| Training, classifiable | 8,517 | 0.313 |
| Fitting part (E4a split) | 6,813 | 0.311 |
| E4a hold-out (calibration report only) | 1,704 | 0.322 |
| Validation (evaluated once) | 1,818 | 0.397 |

The validation share is higher because more validation histories end after the FxPro spread
break of October 2023 (0.506 good on or after it, 0.346 before).

## Inputs

Exactly the classifier's 94 input columns (input list SHA-256 `d426f67f…3c3745`), so its
exclusions apply too (generator settings, ea_share, the symbol features, edge_pvalue,
skill_vs_random). Also excluded, with reasons:

| Excluded | Why |
| --- | --- |
| Detector flags, strengths and episode counts | their thresholds and the martingale cap were selected on this training split against the generator's ground truth |
| The Layer A score and its axes | the same reason; Layer A enters the final score separately |
| The classifier's probabilities and label | no stacking, so the two models stay independent |

## Model and selection

L2 logistic regression, no class reweighting. Inside each fold: median imputation, clipping to the
1st and 99th percentiles and standardisation, fitted on the fold's training rows only. 5-fold CV
on the fitting part, stratified by label and archetype; log loss.

| C | 0.001 | 0.003 | 0.01 | 0.03 | **0.1** | 0.3 | 1 | 3 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CV log loss | 0.363 | 0.342 | 0.331 | 0.327 | **0.325** | 0.325 | 0.325 | 0.326 |

C = 0.1 was refitted on the whole fitting part.

**Largest standardised coefficients** (log-odds of good per standard deviation of the input):

| Input | Coefficient | Input | Coefficient |
| --- | --- | --- | --- |
| leverage_used_p95 | -1.22 | no_sl_rate | -0.51 |
| win_rate | +0.81 | risk_pct_median | -0.43 |
| entry_efficiency | +0.70 | sharpe_trade | +0.39 |
| max_drawdown | -0.65 | exposure_peak | +0.38 |
| risk_pct_p95 | -0.54 | martingale_index | +0.29 |

The inputs are correlated, so a single coefficient is not an effect on its own (exposure_peak and
martingale_index come out positive next to the strongly negative leverage and risk inputs). All 94
are in `figures/E4b/layer_b_coefficients.csv`.

## Metrics

| | AUC | Brier | Log loss | Mean P(good) | Share good |
| --- | --- | --- | --- | --- | --- |
| CV (fitting part) | | | 0.325 | | 0.311 |
| E4a hold-out | 0.918 | 0.108 | 0.338 | 0.321 | 0.322 |
| **Validation** | **0.891** | **0.134** | **0.423** | 0.344 | 0.397 |
| Validation, LightGBM comparison | 0.895 | 0.133 | 0.415 | 0.341 | 0.397 |

- **Calibration:** on the hold-out the predictions match the observed shares (mean 0.321 vs
  0.322). On validation they are too low, by about 0.05 on average and in the middle bins (for
  example 0.31 predicted vs 0.43 observed), following the base-rate shift. As registered, nothing
  is recalibrated on validation.
- **LightGBM comparison (reported only):** the best of 8 configurations (15 leaves, 60 minimum
  samples, feature fraction 0.7, 117 rounds) has CV log loss 0.320 against 0.325, and on validation
  is slightly better (log loss 0.415 vs 0.423). Layer B stays logistic regression (decision 76).

**By archetype** (validation; larger-weight archetype for blends):

| Archetype | n | Share good | Mean P(good) | AUC | Brier |
| --- | --- | --- | --- | --- | --- |
| conservative | 222 | 0.66 | 0.62 | 0.74 | 0.19 |
| disciplined | 229 | 0.76 | 0.62 | 0.87 | 0.14 |
| aggressive | 239 | 0.61 | 0.52 | 0.90 | 0.13 |
| gambler | 218 | 0.13 | 0.09 | 0.90 | 0.09 |
| revenge | 221 | 0.51 | 0.42 | 0.83 | 0.18 |
| martingale | 230 | 0.19 | 0.20 | 0.70 | 0.15 |
| overtrader | 234 | 0.26 | 0.18 | 0.80 | 0.15 |
| novice | 225 | 0.05 | 0.09 | 0.89 | 0.04 |

Within an archetype the ranking is weakest for martingale (0.70) and conservative (0.74) traders.

**By history length and period** (validation):

| Group | n | Share good | AUC | Brier | Log loss |
| --- | --- | --- | --- | --- | --- |
| 10-29 trades | 544 | 0.39 | 0.87 | 0.15 | 0.48 |
| 30-99 trades | 571 | 0.35 | 0.91 | 0.12 | 0.36 |
| 100-299 trades | 447 | 0.45 | 0.90 | 0.14 | 0.43 |
| 300+ trades | 256 | 0.41 | 0.89 | 0.13 | 0.42 |
| History ends before 2023-10-01 | 1,243 | 0.35 | 0.91 | 0.12 | 0.38 |
| History ends on or after 2023-10-01 | 575 | 0.51 | 0.85 | 0.17 | 0.53 |

After the spread break the model ranks worse and under-predicts more (mean 0.43 against 0.51):
cheaper trading makes good outcomes more common than in the training years.

## Intercept offset for the October 2023 cost shift (step E4c)

Every production trader and the whole test split have histories after 2023-10-01, and there
Layer B under-predicted on validation (mean 0.425 against an observed 0.506). E4c-corrections-v1
fixed one remedy in advance: keep every coefficient, the intercept and the preprocessing, and fit
a single additive offset to the log-odds by maximum likelihood on the 575 validation traders whose
history ends on or after 2023-10-01. No other form was tried (no Platt slope, isotonic or refit).

**Offset: +0.6382 log-odds** (Newton's method, 5 steps). It applies to every trader at run time
(`layer-b-v1.1`). The numbers after it are **in-sample**: the offset is fitted on these validation
traders, so the mean after the break matches by construction. The test split gives the honest
numbers in E8.

| Validation | n | Share good | Mean P before | Mean P after | AUC | Brier before / after | Log loss before / after |
| --- | --- | --- | --- | --- | --- | --- | --- |
| All | 1,818 | 0.397 | 0.344 | 0.417 | 0.891 | 0.134 / 0.132 | 0.423 / 0.413 |
| History ends before 2023-10-01 | 1,243 | 0.346 | 0.306 | 0.375 | 0.907 | 0.117 / 0.118 | 0.376 / 0.373 |
| History ends on or after 2023-10-01 | 575 | 0.506 | 0.425 | 0.506 | 0.847 | 0.171 / 0.164 | 0.526 / 0.500 |

AUC cannot change: a constant shift keeps every trader's rank. Before the break, where no
production trader is, the offset now over-predicts slightly (0.375 against 0.346). After the break
the curve's shape stays: the middle bins are still a little low and the top bins a little high
(figure `figures/E4c/layer_b_calibration_after_break`). The tables in "Metrics" and "Final score"
above are the E4b numbers, before the offset.

## Final score

final = 0.5 x Score_A (Layer A v3, after its caps) + 0.5 x Score_B (100 x P(good)), fixed. The
guide defines no grades, so the pre-registered fallback scale is used: A >= 80, B 65-79.99,
C 50-64.99, D 35-49.99, E < 35. Fewer than 10 closed trades: no score; 10-29: low confidence.

On validation Score_A and Score_B correlate at 0.72. Per archetype (validation):

| Archetype | Mean Score_A | Mean Score_B | Median final | A | B | C | D | E |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| conservative | 74.1 | 62.3 | 75.5 | 79 | 71 | 25 | 19 | 28 |
| disciplined | 76.6 | 62.2 | 76.9 | 102 | 46 | 29 | 25 | 27 |
| aggressive | 65.0 | 52.2 | 62.6 | 50 | 61 | 42 | 38 | 48 |
| gambler | 47.0 | 8.5 | 24.5 | 0 | 1 | 6 | 35 | 176 |
| revenge | 57.8 | 41.8 | 50.6 | 17 | 47 | 48 | 38 | 71 |
| martingale | 46.7 | 19.9 | 32.1 | 0 | 0 | 17 | 71 | 142 |
| overtrader | 69.7 | 18.4 | 39.6 | 4 | 23 | 38 | 98 | 71 |
| novice | 50.2 | 8.7 | 25.3 | 0 | 6 | 13 | 28 | 178 |

Layer B changes the picture most for overtraders: the rules give them 69.7 on average, but their
modelled chance of a good outcome is low (18.4), so the final score puts most of them in D or E.

## Bootstrap band

The report shows the final score with a band: the 5th to 95th percentile of the final score over
500 day-block resamples (seed 20261224; skill_vs_random's copies use seed + 1). Each trading day
of the history is a slot, filled with the trades of one day drawn with replacement; Layer A, the
features and Layer B are recomputed on each resample, and per-trade price facts are reused.
Resamples with fewer than 10 trades are dropped; with fewer than half usable there is no band.

**Which days a slot draws from (E4c-corrections-v1 A2).** E4b drew only from days of the same
weekday. A weekday with a single trading day then cannot vary, and 46% of validation traders with
10-29 trades got a band under 1 point, which overstated certainty. Since E4c:

| History | Resampling | Band `reason` | `method` |
| --- | --- | --- | --- |
| Fewer than 3 trading days | none: no band (low and high null) | `too_few_trading_days` | null |
| Every weekday present has 2 or more trading days | days of the same weekday (moved by whole weeks) | null | `... same weekday` |
| Otherwise | days drawn from all trading days (moved by whole days) | null | `... all trading days` |
| Fewer than half of the resamples usable | (either) no band | `too_few_usable_resamples` | as drawn |

Validation (1,818 traders), E4b rule against E4c rule:

| Trades | Traders | Median width E4b / E4c | Interquartile E4c | Under 1 point E4b / E4c | No band E4c | Pooled days E4c |
| --- | --- | --- | --- | --- | --- | --- |
| 10-29 | 544 | 4.1 / 25.7 | 14.8-37.1 | 46.0% / 0.2% | 22.1% | 59.9% |
| 30-99 | 571 | 14.0 / 19.9 | 11.2-29.8 | 20.3% / 0.0% | 8.4% | 34.3% |
| 100-299 | 447 | 16.4 / 19.8 | 10.0-28.7 | 11.4% / 0.2% | 2.2% | 18.1% |
| 300+ | 256 | 15.2 / 18.2 | 9.2-28.1 | 2.3% / 0.4% | 0.0% | 10.2% |

Short histories now have the widest bands, as they should. 178 validation traders (9.8%) have
fewer than 3 trading days (synthetic traders who place many trades on one or two days) and get no
band. Of the traders with a band, 98.5% have the point score inside it. The E4c bands also use
the offset-corrected Layer B, so their final scores differ slightly from E4b's.

**Time.** On an 878-trade synthetic history with prices: evaluation 2.15 s plus 500 resamples
14.0 s on the development machine (E4b: 2.07 s and 13.6 s). That is above the 10 s target and
under the registered 20 s limit, so the count stays 500. Figures:
`figures/E4b/band_width_by_length` (E4b rule), `figures/E4c/band_width_before_after`.

## Run time and files

Pure numpy (`app.trader.inference.Logistic`): imputation, clipping, standardisation, then the
sigmoid. Against scikit-learn the largest difference in P(good) is 1.1e-16 on training and on
validation.

| File (`app/trader/models/`) | Bytes | Content |
| --- | --- | --- |
| layer_b_logistic.json | 8,970 | coefficients, intercept, medians, clip bounds, means and scales of the 94 inputs; the E4c offset (`intercept_offset`) and its fit record |
| layer_b_runtime.json | 989 | the runtime manifest: the file's SHA-256, the pre-registration hashes, the offset, the uncorrected files' hashes, versions |

`layer_b_runtime.json` has SHA-256
`af787d371088e5cfbb3fb8f8d0150a34da37d3d78597248f2c16ff1c34f0c96c`, held in the code; the model
file's hash is checked before it is read. Without the offset fields the model file is byte for
byte the E4b `layer-b-v1` (`922e0ed1…29e6`; its runtime manifest was `cf44fd36…1c791`), which a
test checks. The LightGBM comparison is kept only in the private
folder.

## Robustness on human-like traders (step E4d)

Frozen, on the robustness set ([robustness.md](robustness.md)), all classifiable traders:

| | clean | light | medium | heavy |
| --- | --- | --- | --- | --- |
| AUC | 0.931 | 0.889 | 0.853 | 0.837 |
| Brier | 0.106 | 0.142 | 0.158 | 0.154 |
| Mean predicted / observed | 0.466 / 0.423 | 0.427 / 0.339 | 0.375 / 0.293 | 0.317 / 0.248 |

Ranking holds (AUC 0.85 at medium, expectation >= 0.80 met); P(good) follows the worse outcomes
only in part and over-predicts by 7-9 points with the human layer. The final score of a perturbed
trader is lower than its clean twin's for 58% / 73% / 79% of pairs (median -1.2 / -6.0 / -11.2
points), most for careful types (heavy, mean: disciplined -28.5, conservative -23.1). Median band
width grows from 19.1 to 26.7 points.

## Gap breakdown on the robustness set (step E4e, report only)

Mean predicted minus observed P(good) on the E4d set, by the variant's own history end
([robustness.md](robustness.md)):

| | All | Before 2023-10-01 | On or after |
| --- | --- | --- | --- |
| clean twins | +0.043 | +0.076 | -0.014 |
| light / medium / heavy | +0.088 / +0.083 / +0.069 | +0.123 / +0.091 / +0.083 | +0.025 / +0.066 / +0.043 |

In the clean twins the gap is the known pre-break effect of the single E4c offset (calibrated after
the break). The human layer adds 0.026-0.045 overall. In final-score points (50 x the gap), clean
+2.2 (pre-break +3.8). The human layer adds +2.2 / +2.0 / +1.3 points at light / medium / heavy,
small beside the score's own paired fall (median -1.2 / -6.0 / -11.2). Nothing was changed.

## Test split (step E8a, opened once)

Layer B v1.1, with the E4c offset, run once on the test split (1,800 traders with 10+ trades; every history ends
after the October 2023 break). Validation is in-sample for the offset. Details: [final_test.md](final_test.md).

| Metric | Validation (in-sample for the offset) | Test |
|---|---|---|
| AUC | 0.891 | 0.869 |
| Brier | 0.132 | 0.148 |
| Log loss | 0.413 | 0.455 |
| Mean predicted P(good) / observed | 0.417 / 0.397 | 0.528 / 0.551 |
| Without prices: mean predicted / Brier | 0.772 / 0.332 | 0.842 / 0.271 |

- **The offset on unseen data:** it holds overall, within 2.2 points.
- **Per archetype:** overtraders are under-predicted (0.548 vs 0.805). Martingale (0.361 vs 0.274) and novices
  (0.171 vs 0.078) are over-predicted. Martingale's AUC is 0.607.
- **Without candles:** P(good) is far too high, so the outcome score is not reliable as a level.
- **Final score:** Score_A and Score_B correlate at 0.741 (validation 0.714). 98.7% of point scores lie inside their band.
  The median band width is 29.0 points at 10-29 trades and 16.3 at 300+.

## Intended use

Score_B and the final score describe how traders with similar measured behaviour fared in the
simulation. They are a behavioural risk summary for the report, not a prediction of a real
account's returns and not advice.

## Limits

1. **Synthetic outcomes.** The target is simulated by our generator. Layer B learns the
   generator's link between behaviour and outcome; real-world validity is checked in E8.
2. **Constant swap.** The simulation charges the 2026 swap rates in every year (long -$69.25,
   short +$17.15 per lot per night), which penalises holding overnight the same way in every year.
3. **The October 2023 cost shift.** FxPro's recorded spread fell in October 2023, and good outcomes
   are more common afterwards (validation 0.51 vs 0.35). The model, trained mostly on earlier years,
   under-predicted there and ranks worse (AUC 0.85 vs 0.91). The E4c offset is **a single shift**:
   it fixes the mean after the break (in-sample) but not the ranking or the curve's shape, and it
   assumes the after-break level of validation holds for production and test.
4. **Uniform archetype mix.** Training has equal archetype shares, so the base rate of good (0.31)
   reflects that mix, not a real population.
5. **Correlated with Layer A.** The two scores correlate at 0.72; the final score is not two
   independent opinions.
6. **Needs prices** (step E8a2, after the test). Without prices, Layer B still ranks traders (test
   AUC 0.862) but its probabilities are far too high: mean 0.842 against 0.551 observed. So with
   10+ trades and price coverage below 0.90, or no price source, the report withholds the outcome
   score, the final score (band and grade) and the model explanations, with reason
   `prices_unavailable` (`app/trader/price_guard.py`). Every training and validation trader had
   coverage 1.0, so the guard fires only when the price file is missing or does not cover the
   history. See [final_test.md](final_test.md), "After the test".
