# Model card: trader-type classifier (`trader-type-v1`, step E4a)

Decision 75. From a trader's engine features it gives calibrated probabilities for the eight
archetypes, or "Mixed / unclear profile". Code: `app/trader/classifier.py` (run time) and
`tools/trader_synth/classifier.py` (training). Pre-registration: E4a-classifier-v1
(`tools/trader_synth/config/preregistration_E4a.toml`, SHA-256 in registry.md), frozen before
any model was fitted. Figures: `docs/trader/figures/E4a/` (notebooks `03_unsupervised_check` and
`04_classifier`).

## Data

- **Dataset:** e3a3-b39bbd64962b (generator v1.3), synthetic traders on FxPro GOLD prices.
- **Features:** score configuration v3 (SHA-256 `20631eba…e565e`, unchanged), engine
  `trader-eval/0.4`.
- **Rebuild check:** the features were rebuilt from the stored histories with the same engine
  code. They equal E3b's stored tables in every cell (0 differences).

  | Rebuilt table | SHA-256 |
  | --- | --- |
  | training | `1b6142d30566cba45e06043e7071dde32fd7d29ce5db0f854d4e3a2f97911e14` |
  | validation | `19f6475ad709dc9c4ca000e80c63ea7cf56ed972759bc975e946d482345a9cd2` |

- **Traders:**

  | Part | Traders | Used for |
  | --- | --- | --- |
  | Training, classifiable (10+ trades) | 8,517 | split into the two parts below; 107 have fewer than 10 trades and get "insufficient history" |
  | Fitting part (80%) | 6,813 | cross-validation and the refit |
  | Calibration hold-out (20%, stratified, seed 41001) | 1,704 | calibration only |
  | Validation, classifiable | 1,818 (1,191 pure, 627 blends) | evaluated once, after every choice; 26 are insufficient |

- **Test split:** not read. The loader refuses it, and a test checks this.
- **Labels:** a pure trader is one row with weight 1. A blend is two rows, its two archetypes,
  with weights w and 1 − w, always in the same fold. Folds and the hold-out are stratified by the
  archetype, or by the larger-weight archetype for a blend.

## Inputs (94)

The inputs are 42 engine features and a missing indicator for each, plus one-hot `style` and
`main_session` with their missing indicators. The input list's SHA-256 is `d426f67f…3c3745`
(`app.trader.classifier.inputs_sha256()`). Excluded:

| Excluded | Why |
| --- | --- |
| Generator settings: archetype parameters, skill, sizing mode, session preference, regime, start year, account size, target or actual trade count, history dates, seed | a real report cannot give them; the classifier reads only engine features |
| ea_share | an MT5 History Report does not say who placed a trade; it is 0 for every synthetic trader |
| symbol_count, symbol_hhi | always unavailable (gold only) |
| edge_pvalue, skill_vs_random | significance levels: for the same behaviour they move as trades are added. Edge is measured by expectancy_r and sharpe_trade |
| Strategy-profile count fields | the profile has none among the engine features |
| Every detector flag, strength and episode count, and the Layer A score | their thresholds were chosen in E3b on this same training split against the generator's ground truth, so as inputs they would make cross-validation and calibration optimistic. The raw features measure the same behaviours without data-chosen thresholds. Detectors keep their roles outside the classifier: evidence with trade ids, the martingale cap, weak points and the explanation. |

Kept but disclosed: a few extremes grow slowly with history length (max_loss_pct, max_drawdown,
risk_pct_p95, leverage_used_p95, exposure_peak, trades_per_day_max). The metrics by length are
below.

## Selection (5-fold CV on the fitting part, weighted log loss)

| Family | Configurations | Chosen | CV log loss (± 1 SE) |
| --- | --- | --- | --- |
| LightGBM | 12 | num_leaves 31, min_child_samples 60, feature_fraction 0.7; 111 rounds (the mean best iteration of the folds) | **0.727 ± 0.008** |
| Random forest | 6 | max_features 0.3, min_samples_leaf 5 | 0.816 ± 0.005 |
| Logistic regression | 6 | C 0.1 | 0.865 ± 0.010 |

**Result: LightGBM is the final model.** A baseline would replace it only with a CV log loss
lower by more than one standard error of the fold-wise difference. Here both baselines have a
higher CV log loss (LightGBM is lower by 0.089 against the random forest and by 0.138 against
logistic regression), so neither qualifies.

LightGBM settings:
- deterministic, row-wise, 4 threads, seed 41003;
- early stopping on an inner 15% of each fold's training traders only, never on validation or on
  the hold-out.

## Validation (evaluated once)

| Model | Macro F1, pure | Log loss | Blend log loss | Blend top-2 exact |
| --- | --- | --- | --- | --- |
| LightGBM, uncalibrated | 0.943 | 0.701 | 1.578 | 0.437 |
| **LightGBM, calibrated (the committed model)** | **0.942** | **0.752** | 1.732 | 0.412 |
| Random forest | 0.925 | 0.791 | 1.567 | 0.353 |
| Logistic regression | 0.897 | 0.845 | 1.680 | 0.389 |

- **Chance levels:** macro F1 0.125; the chance of a blend's top-2 being exactly its pair is
  1/28.
- **Per archetype F1, calibrated:**

  | conservative | disciplined | aggressive | gambler | revenge | martingale | overtrader | novice |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | 0.93 | 0.92 | 0.98 | 0.91 | 0.96 | 0.99 | 0.98 | 0.87 |

- **Main confusions:** conservative ↔ disciplined, and novice → gambler.

**By history length (calibrated):**

| Trades | Pure / blends | Macro F1 | Log loss | Blend top-2 | Coverage | Confident accuracy, pure |
| --- | --- | --- | --- | --- | --- | --- |
| 10-29 | 364 / 180 | 0.905 | 0.899 | 0.26 | 0.92 | 0.92 |
| 30-99 | 378 / 193 | 0.948 | 0.737 | 0.40 | 0.96 | 0.95 |
| 100-299 | 284 / 163 | 0.964 | 0.663 | 0.50 | 0.97 | 0.97 |
| 300+ | 165 / 91 | 0.865 | 0.625 | 0.58 | 0.98 | 0.99 |

The 300+ macro F1 is low because of one trader. That bucket holds a single conservative trader,
predicted disciplined, so the conservative F1 there is 0; every other class is 0.96 to 1.0. Log
loss and blend recovery improve steadily with length.

## Calibration

| | Validation log loss | Top-label ECE |
| --- | --- | --- |
| Before isotonic | 0.701 | 0.019 |
| After isotonic | 0.752 | 0.022 |

**The pre-registered isotonic calibration did not help on validation.** The cause:
- LightGBM trained on soft-label log loss was already well calibrated (hold-out log loss 0.698
  before calibration).
- The step-shaped isotonic maps give 7 of the 1,818 validation traders a probability of exactly 0
  for one of their true archetypes, and those few traders cause most of the increase.
- Without them, the log loss is 0.695 before and 0.701 after.

It is reported, not changed, because changing the calibration because of a validation result
would be selection on validation. Reliability diagrams: `figures/E4a/reliability`.

### Probability floor (step E4b, post-hoc)

Since E4b (preregistration E4b-final-v1, A1), each calibrated class probability is floored at
0.005 and the vector renormalised before it is shown and before the unclear rule. An isotonic
step function fitted on a finite hold-out can return exactly 0, which claims an archetype is
impossible and makes log loss unbounded. This was noticed on the E4a validation result, so the
figures below are **post-hoc**; the committed calibrator is unchanged, and the test split gives
the honest number.

| Validation (1,818) | Log loss | Blend log loss | Macro F1, pure | Top-label ECE | Unclear |
| --- | --- | --- | --- | --- | --- |
| Without the floor (as in E4a) | 0.752 | 1.732 | 0.942 | 0.022 | 4.7% |
| With the 0.005 floor (post-hoc) | 0.715 | 1.603 | 0.942 | 0.016 | 4.8% |

The floor changes the label of 2 validation traders. Figure: `figures/E4b/classifier_floor`.

## Output rule ("Mixed / unclear profile")

The rule is fixed and was not tuned. A trader is unclear when the top calibrated probability is
below 0.40, or when it is out of distribution. Out of distribution means an isolation forest
(fitted on the fitting part's median-imputed inputs) scores the trader below that forest's 1st
percentile on the fitting part.

On validation:
- unclear in total: **4.7%** (3.6% for low probability, 1.2% out of distribution);
- coverage: 95.3%;
- accuracy of confident predictions: 0.951 for pure traders; for confident blends the top class
  is one of their two archetypes 0.940 of the time.

## Unsupervised check (pure traders of the fitting part, 4,420)

| Measure | Value |
| --- | --- |
| k-means (k = 8) adjusted Rand index against the archetype | **0.262** |
| Silhouette | **0.118** |
| Variance explained by two PCA components | 14% and 11% |

- **Own clusters:** martingale and overtrader form clusters of their own.
- **Mixed together:** conservative, disciplined and aggressive share two clusters; gambler,
  revenge and novice mix.

The archetypes are structured in the inputs but do not form well-separated natural groups. The
supervised model separates them far better than the clusters do.

## Bias check (macro F1, pure traders; evaluation groups, never inputs)

| Check | Groups (macro F1) |
| --- | --- |
| Start year (2016-22 out-of-fold CV; 2023 validation) | 0.93-0.95 in every year |
| Regime | 0.91 (up/low) to 0.96 (range/high) |
| Account size | 0.92 (≥ 20,000) to 0.96 (1,000-4,999) |
| Sizing mode | erratic 0.89, percent 0.93, fixed lot 0.95 |
| History end vs the FxPro spread break (2023-10-01) | 0.95 before, 0.94 after |

The widest gap is erratic sizing, whose risk features are noisier by construction.

## Ablation (reported only)

The same LightGBM configuration was refitted with the 7 detector strengths and 7 flags added, and
calibrated the same way.

| Model | CV log loss | Validation log loss | Validation macro F1 |
| --- | --- | --- | --- |
| Main (no detector inputs) | 0.727 | 0.752 | 0.942 |
| With detector inputs | 0.719 (optimistic) | 0.752 | 0.937 |

- **Result:** the lower CV log loss does not carry over to validation. The detector inputs add
  nothing there (per archetype, ±0.02).
- **Why the CV figure is optimistic:** the detector thresholds were chosen on this training split.
- **Decision:** the main model stays the one without detector inputs, as pre-registered. The
  ablation model is kept only in the private folder.

Learning curve (CV log loss against training traders per fold, `figures/E4a/learning_curve`):

| Traders per fold | 545 | 1,363 | 2,725 | 4,088 | 5,450 |
| --- | --- | --- | --- | --- | --- |
| CV log loss | 0.906 | 0.808 | 0.766 | 0.747 | 0.727 |

It is still falling at the full size.

Most important inputs (LightGBM gain and mean |SHAP|, `figures/E4a/importance_shap`):
- no_sl_rate
- planned_rr_median
- median_hold_minutes
- trades_per_day_mean
- early_close_rate
- martingale_index

## Committed files (`app/trader/models/`)

| File | Bytes | Role |
| --- | --- | --- |
| model_lightgbm.txt | 3,067,951 | the final LightGBM model, text format |
| calibrator.joblib | 5,607 | eight isotonic regressions (scikit-learn) |
| ood.joblib | 676,351 | isolation forest (scikit-learn) |
| preprocessing.json | 836 | imputation medians (fitting part) |
| manifest.json | 3,964 | input list, threshold, library versions, and the SHA-256 of every file |

- **Hash checks:** `manifest.json` has SHA-256
  `a904cdaa217cbdccc331d7133aefdfa74376d9cefdeb9a464e7416f3b8732b90`, held in the code. Every hash
  is verified before a file is read. `.gitattributes` keeps git from changing line endings.
- **Library versions:** Python 3.12, LightGBM 4.7.0, scikit-learn 1.10.0, joblib 1.6.0, NumPy
  2.5.5.
- **Kept only under `TRADER_ANALYSIS_PRIVATE_DIR`:** the baselines, the ablation model and the
  predictions.

## Run time (pure numpy, step E4b)

The library files above stay unchanged as the record. The service reads only their JSON exports,
made by `tools/trader_synth/export_runtime.py`:

| File | Bytes | Exported from |
| --- | --- | --- |
| classifier_gbdt.json | 1,948,475 | model_lightgbm.txt: 888 trees (111 rounds x 8 classes), split rules and leaf values |
| classifier_isotonic.json | 16,122 | calibrator.joblib: the eight isotonic maps' thresholds |
| classifier_ood.json | 768,023 | ood.joblib: 200 trees and the path length at each leaf |
| preprocessing.json | 836 | used as it is |
| classifier_runtime.json | 1,910 | the runtime manifest: the files' SHA-256, the E4a hashes they came from, the proof |

`classifier_runtime.json` has SHA-256
`48ebe245892faf54bf9d91c3d10bb891c0131cc33e05abe132fd91f40af8472b`, held in the code; every file
it lists is verified before it is read.

**Equivalence proof** (numpy against LightGBM 4.7.0 and scikit-learn 1.10.0, largest absolute
difference):

| Output | Training (8,517) | Validation (1,818) |
| --- | --- | --- |
| Raw scores | 0 | 0 |
| Probabilities | 5.6e-16 | 5.6e-16 |
| Calibrated probabilities | 3.9e-14 | 2.0e-14 |
| OOD scores | 0 | 0 |
| Unclear and OOD decisions | identical | identical |

The isolation forest needs one detail to match exactly: scikit-learn casts the inputs to float32
before comparing them with its float64 thresholds, and the numpy version does the same.

## Robustness on human-like traders (step E4d)

Evaluated once, frozen, on 480 base traders simulated clean and with the human layer at light,
medium and heavy (validation window; [robustness.md](robustness.md)). Non-drift traders:

| | clean | light | medium | heavy |
| --- | --- | --- | --- | --- |
| Macro F1 (top class) | 0.947 | 0.934 | 0.908 | 0.876 |
| Accuracy of confident predictions | 0.952 | 0.951 | 0.929 | 0.905 |
| Unclear rate (all classifiable) | 2.9% | 4.5% | 10.1% | 17.0% |
| Out of distribution | 1.5% | 2.1% | 3.8% | 2.8% |

The model degrades gracefully: accuracy of confident answers stays above 0.90 and more traders
are called unclear, mostly by low probability. Novice is still the weakest row; at heavy the
disciplined row falls to 0.70 (to conservative and aggressive). Traders who switch archetype
(drift) are read mostly as one style: both archetypes are in the top two for about a third, the
first one is the top class for 43-49%, and 17-26% are unclear. All four pre-registered
expectations were met.

## Style change (step E4e)

`trader_type.style_change` (preregistration E4e-style-change-v1, `app/trader/style_change.py`,
engine `trader-eval/0.5.2`): with 60 or more closed trades, the frozen classifier runs on the early
and the recent half of the history (equal counts; each half keeps every trade's real balance, the
other half's results entering as balance adjustments; per-trade price facts reused). A change is
reported only when neither half is unclear, both top probabilities are at least 0.5, the types
differ and the pair is not conservative/disciplined or novice/gambler. It changes no other field.
Evaluated once ([robustness.md](robustness.md)), Wilson 95% intervals:

| | Rate |
| --- | --- |
| Recall, E4d drift traders (medium + heavy), all drifts | 29.0% [22.6, 36.4] (47 / 162) |
| Recall, excluding similar-pair drifts | 31.5% [24.6, 39.4] (47 / 149) |
| Recall when the switch is at 40-60% / 0-40% / 60-100% of the history | 44.2% / 19.5% / 32.4% |
| Order right (early = first archetype, recent = later one), of those detected | 83.0% (39 / 47) |
| False positives, validation pure / blends | 0.8% (4 / 492) / 7.4% (20 / 272) |
| False positives, E4d non-drift, clean to heavy | 1.0-1.4% |

Pre-registered expectation (validation pure at most 10%): met.

## Test split (step E8a, opened once)

The frozen classifier (with the floor) was run once on the test split (2024-07-01 to 2025-06-30, 1,800 traders
with 10+ trades), next to validation (seen during development). Details: [final_test.md](final_test.md).

| Metric | Validation (seen) | Test |
|---|---|---|
| Macro F1, pure traders | 0.942 | 0.934 |
| Log loss (soft labels, floor) | 0.715 | 0.714 |
| Blend top-two match | 0.413 | 0.409 |
| Top-label ECE | 0.016 | 0.015 |
| Unclear rate (of which out of distribution) | 4.8% (1.2%) | 4.2% (1.1%) |
| Confident accuracy, pure / blend | 95.0% / 94.0% | 94.1% / 94.8% |
| Macro F1 without prices | 0.915 | 0.921 |

- **By history length (test macro F1):** 10-29 trades 0.883, 30-99 0.953, 100-299 0.927, 300+ 0.858.
- **Bias checks:** erratic sizing is again the weakest group (0.908).
- **Style change:** false-positive rate 0.4% on pure traders and 5.5% on blends with 60+ trades.

## Per class and calibration comparison (step Q2a, after the test)

**Per-class F1, pure traders, served model (with the floor).** From
[results/E8a_aggregates.json](results/E8a_aggregates.json).

| Archetype | Validation | Test |
| --- | --- | --- |
| conservative | 0.928 | 0.916 |
| disciplined | 0.923 | 0.908 |
| aggressive | 0.977 | 0.987 |
| gambler | 0.906 | 0.904 |
| revenge | 0.960 | 0.940 |
| martingale | 0.990 | 0.980 |
| overtrader | 0.983 | 0.980 |
| novice | 0.867 | 0.856 |

**Main confusions (share of the true archetype's pure traders, validation / test):**
- novice predicted as gambler: 10.1% / 8.2%;
- novice predicted as revenge: 2.7% / 7.5%;
- disciplined predicted as conservative: 8.0% / 10.1%;
- conservative predicted as disciplined: 6.0% / 6.1%.

The next largest is gambler predicted as novice (4.9% / 6.7%). Every other cell is below 3.5%.

**Calibration comparison (Q2a).** The project supervisor asked for this comparison. It runs as a
separate experimental engine, and the served engine is unchanged.
- **Pre-registration:** `Q2-calibration-comparison-v1`, committed alone before any number was
  computed.
- **Method:** the classifier was retrained exactly as frozen. Its raw validation probabilities
  match the frozen model's within 5.6e-16, and the refitted isotonic matches the frozen one
  exactly. Each variant was fitted on the same E4a hold-out (1,704 traders) and floored at
  0.005.
- **Decided on:** validation only. The test split was not read.

| Variant (all with the 0.005 floor) | Hold-out log loss | Validation log loss | Brier | Top-label ECE | Mean per-class ECE | Macro F1, pure | Coverage | Confident accuracy, pure / blend |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none (raw LightGBM) | 0.703 | 0.707 | 0.159 | 0.022 | 0.0101 | 0.942 | 94.5% | 95.1% / 93.2% |
| isotonic (served) | 0.674 | 0.715 | 0.160 | 0.016 | 0.0096 | 0.942 | 95.2% | 95.0% / 94.0% |
| sigmoid (Platt) | 0.700 | 0.707 | 0.159 | 0.019 | 0.0100 | 0.939 | 94.4% | 95.1% / 93.2% |

The hold-out is in-sample for the calibrators. Brier and the columns after it are validation
numbers, reported only. The unclear thresholds were set on isotonic outputs.

**Result: the candidate is "none" (the raw probabilities with the floor).**
- Both other variants beat isotonic's validation log loss by at least 0.005 (by 0.0083 and
  0.0084), so both qualify.
- They are within 0.002 of each other, so the rule picks the one with fewer parameters.

The candidate is not served. It is saved only under `tools/trader_synth/experimental/q2/`, for
the fresh test of step Q2b. Any switch of the served engine needs a later decision by the owner.
- Notebook: [11_calibration_experiment.ipynb](../../tools/trader_synth/notebooks/11_calibration_experiment.ipynb)
- Numbers: [results/Q2_calibration_comparison.json](results/Q2_calibration_comparison.json)
- Reliability diagrams: `figures/Q2/`

## Fresh test (step Q2b, after the test)

Q2a named a candidate, so Q2's pre-registered final check ran (`Q2b-fresh-test-v1`, committed
alone before any trader was generated).
- **Traders:** 1,844 new synthetic traders, the original test split's counts (150 pure per
  archetype, 23 blends per pair).
- **Generation:** generator v1.3 unchanged, seed 20261224, period 2025-07-01 to 2026-11-30,
  prices from the newest pinned FxPro export. Dataset `q2b-3fd556d23a7b`; 1,809 traders have
  10+ trades.
- **Evaluation:** each variant once, on the same traders. The original test split was not used.
  Its numbers are shown as reference only.

| Classifier (traders with 10+ trades) | Traders | Macro F1, pure | Log loss | Brier | Top-label ECE | Coverage | Confident accuracy, pure / blend |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (a) served: isotonic + floor | 1,809 | 0.933 | 0.752 | 0.174 | 0.016 | 94.6% | 94.4% / 89.8% |
| (b) candidate: none + floor | 1,809 | 0.934 | 0.749 | 0.174 | 0.013 | 93.4% | 94.8% / 90.3% |
| Original test (E8a, served; reference) | 1,800 | 0.934 | 0.714 | not recorded | 0.015 | 95.8% | 94.1% / 94.8% |

| Per-class F1, pure | (a) served | (b) candidate | Original test (reference) |
| --- | --- | --- | --- |
| conservative | 0.940 | 0.948 | 0.916 |
| disciplined | 0.939 | 0.949 | 0.908 |
| aggressive | 0.967 | 0.970 | 0.987 |
| gambler | 0.897 | 0.896 | 0.904 |
| revenge | 0.938 | 0.929 | 0.940 |
| martingale | 0.963 | 0.963 | 0.980 |
| overtrader | 0.990 | 0.983 | 0.980 |
| novice | 0.828 | 0.832 | 0.856 |

**What the numbers show:**
- **The candidate against the served engine:** the candidate's log loss is 0.002 lower and its
  top-label ECE is lower. Its coverage is 1.3 points lower, and macro F1 is about the same.
- **Both against the original test:** both have a higher log loss on the fresh traders (0.75
  against 0.71). The confident accuracy on blends is lower (90% against 95%).

**No rule switches the served engine; the result goes to the owner, who decides.** Layer B and
the final score of the served engine: see [results/Q2b_fresh_test.json](results/Q2b_fresh_test.json)
- **Layer B:** AUC 0.881 (original test 0.869); observed share good 0.580, mean P(good) 0.576.
- **Final score:** 98.7% of point scores fall inside their band (original test 98.7%).
- **Price guard:** it withheld none.

Notebook: [12_fresh_test.ipynb](../../tools/trader_synth/notebooks/12_fresh_test.ipynb);
figures: `figures/Q2b/`.

**Owner's decision (step Q2c): the served engine stays isotonic + 0.005 floor; the Q2 candidate
(none + floor) is not adopted.** On the fresh test (`Q2b_fresh_test.json`):

| Fresh test | (a) served | (b) candidate |
| --- | --- | --- |
| Log loss | 0.751539 | 0.749466 |
| Top-label ECE | 0.0158062 | 0.0131816 |
| Coverage | 0.946379 | 0.933665 |

The candidate is marginally better on log loss and top-label ECE; the served engine has the
higher coverage. The differences are small. The paired bootstrap (1,000 resamples of the 1,809
traders, seed 20261225, from the saved predictions; `Q2c_paired_bootstrap.json`) gives these 95%
intervals for (b) - (a):

| Metric | (b) - (a) | 95% interval |
| --- | --- | --- |
| Log loss | -0.00207304 | -0.00634453 to 0.00218068 |
| Macro F1 | 0.000997848 | -0.00506335 to 0.00703303 |

Both intervals include 0. Adopting the candidate would mean re-freezing the classifier and
re-validating every downstream result shortly before the deadline, for no practical gain. The
candidate's calibrator stays in `tools/trader_synth/experimental/q2/` as the record.

**Limits seen on the fresh period** (`Q2b_fresh_test.json`, original test from
`E8a_aggregates.json`):
- **Log loss is higher than on the original test:** 0.751539 (served) and 0.749466 (candidate)
  against 0.713897.
- **Confident accuracy on blends is lower:** 0.897785 (served) and 0.903339 (candidate) against
  0.948187.
- **Novice stays the weakest class:** F1 0.827839 (served) and 0.832117 (candidate); on the
  original test 0.856115, also the lowest.

## Intended use

The report shows a trader-type profile with probabilities. It is a description of the trading
style, not a judgement of skill and not advice. It runs only on histories with 10 or more trades.
"Mixed / unclear profile" is a valid answer and should be shown as such.

## Limits

1. **Uniform prior.** The model was trained on synthetic traders with equal archetype shares, so
   its probabilities assume every archetype is equally common. Real populations are not like that
   (novices are far more common than martingale traders).
2. **Recovery of our own definitions.** The accuracy here measures how well the model recovers
   our own archetype definitions in our own generator. A macro F1 of 0.94 says the definitions are
   separable in engine features, not that real traders fall into these eight types.
3. **Real-world validity is checked in E8**, on the demo persona accounts. No real trader or demo
   report was classified in this step, except one timing test on a demo fixture, which shows no
   output.
4. **Blends are recovered weakly.** The blend's exact pair is in the top two only 41% of the time.
   The model tends to pick the dominant archetype rather than spread its probability.
5. **Calibration gives no gain.** The isotonic step adds no value on validation, as described
   above.
6. **Run-time dependencies: none new.** Since step E4b, run-time inference is pure numpy
   (`app/trader/inference.py`). The LightGBM trees, the isotonic maps and the isolation forest are
   exported to JSON and proven identical to the libraries within 1e-9 on every training and
   validation trader, with identical unclear and out-of-distribution decisions (see "Run time"
   above). The run time imports neither lightgbm nor scikit-learn (a test blocks both and calls
   the route). lightgbm is back in an optional training extra (`trader-train`), so the team's core
   dependencies and Dockerfile are exactly as they were before E4a.

   Note for the later team PR: `app/trader/models/`, `app/trader/config/` and the calendar data
   are not yet listed as package data in `pyproject.toml`. The service works in Docker because
   the image runs from the source tree (`COPY app ./app`), but an installed wheel would not carry
   these files.
7. **Style changes.** A trader who changes style during the history is usually read as one
   archetype (step E4d); the profile describes the history as a whole, not its latest part.
8. **The style-change check is an approximation.** The halves split at the middle trade, not at the
   real switch point, so a switch near either end leaves one half mixed and is usually missed.
   Only confident, non-similar changes are reported: recall is about 3 in 10 (29% with all drifts,
   32% without the similar pairs the rule excludes by design), while false positives stay near 1%
   on single-style traders and 7% on stable blends. "not_detected" is not evidence that the style
   did not change. Measured only on our own generator's switches (one switch, no gradual change).
