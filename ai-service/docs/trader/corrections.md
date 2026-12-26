# Corrections made during the trader scoring engine project

One entry per correction, in the order they were made. Each entry says what changed, in which
step, why, the effect on any reported number, and the commit(s). Facts come only from the
committed docs, results, pre-registrations and the git log; where a fact was not found there it
says **not found**. The hashes of the pre-registrations are in [registry.md](registry.md).

| # | Correction | Step | Commit(s) |
|---|---|---|---|
| 1 | Generator v1 -> v1.1 (holding times, overtrader stop) | E3a | 5497f97 |
| 2 | Spread recording break (October 2023) and the reference spread | E2c | a4f6f53 |
| 3 | Commission | E3a2 | 0834b3e, 356e630 |
| 4 | Swap | E3a2 | 0834b3e, 356e630 |
| 5 | Generator v1.2 -> v1.3 (skill never below 0) | E3a3 | caa8c56, 9fccfbc |
| 6 | Detector calibration and validation statuses | E3b, E3c | e32f066, 39e9776, 1959b4f |
| 7 | Layer B intercept offset for the October 2023 break, and the band rule | E4c | 7e34cc6, 2f2e958 |
| 8 | Weak points: E5 -> E5b audit -> E5c, aligned with decision 78 | E5, E5b, E5c | b2c741a, 7b666f5, eb4e9a6, 9457ca7 |
| 9 | The E5d delta sign and the model-explanation rule | E5d | 40efe13, 6757f7b |
| 10 | The missing-price guard | E8a2 | 9cee855, 597eef9, faf1b44 |
| 11 | Language-model time limits (20 s a call, 30 s a request) | E6b | 3f20280, e841bd9 |
| 12 | Live-run figures | E9 | d826061 |
| 13 | Removal of the stopped entry-quality model | R1, R2 | 58d1ec3, 881480e |
| 14 | Packaging of the trader data files (Docker) | E10, E11 | this step's commit |
| 15 | Supplementary experiments after the freeze: MLP classifier and trade-count robustness (no engine change) | T4 | 14a562c, 6ee57db, this step's commit |

## 1. Generator v1 -> v1.1

- **What changed:** three behaviour ranges: disciplined `hold_minutes` 30-720 -> 240-2880,
  martingale `hold_minutes` 30-1440 -> 1440-10080, overtrader `stop_atr` 0.1-0.5 -> 0.5-1.2.
  Nothing else (skill, costs, counts) changed.
- **Step:** E3a, under the one correction the pre-registration `preregistration_E3.toml` allows.
- **Why:** a sanity check on 40 pure TRAINING traders of each archetype showed three archetypes
  failing their own definitions (guide 6.1): disciplined 60% of trades closed on the time limit,
  martingale win rate 52% (definition 70-90%), overtrader median -0.44 R with spread 0.35 R a trade.
- **Effect on reported numbers:** measured on the same training traders: disciplined 19% on time,
  martingale win rate 66%, overtrader -0.15 R with spread 0.13 R ([generator.md](generator.md),
  "v1 -> v1.1"). No validation or test trader had been generated, so no earlier reported number
  changed. Dataset `e3a-22100375c9d9` was built with v1.1.
- **Commit:** 5497f97.

## 2. Spread recording break (October 2023) and the reference spread

- **What changed:** `score_v2.toml` (engine trader-eval/0.3) prices `spread_cost_r` and the ask side
  of sell excursions with one reference spread, **$0.26**, instead of the export's per-bar spread.
  `score_v1.toml` stays unchanged as the record.
- **Step:** E2c (changes A1/A2 of the "v1 -> v2 changes" table in [features.md](features.md)).
- **Why:** decision 83 says a 2018 history and a 2023 history must be measured the same way. The
  export's recorded spread falls in October 2023 (least-squares change point on the monthly
  medians): median $0.20-0.30 before, $0.10-0.15 from October 2023 ([data_sources.md](data_sources.md)).
  $0.26 is the median of the 2,461,827 bars from 2016-01-19 to 2022-12-31, all before the break.
- **Effect on reported numbers:** the v1 report part and the golden snapshots are unchanged. A
  before/after comparison of `spread_cost_r` values: **not found**.
- **Commit:** a4f6f53.

## 3. Commission

- **What changed:** generator commission "$8 per lot per round trip" -> **$3.50 per lot per deal**,
  charged on the entry and the exit deal, each deal rounded to the cent half up (FxPro MT5 GOLD
  specification read on 22 December 2026).
- **Step:** E3a2 (generator v1.2).
- **Why:** the $8 was inferred in E3a from one 0.01-lot trade on 21 December 2026. The specification
  explains that trade exactly: $3.50 x 0.01 = $0.035 -> $0.04 a deal, $0.08 in all.
- **Effect on reported numbers:** none at 0.01 lot ($0.08 either way). E3a numbers keep the $8:
  `generator_v1.toml`, `generator_v1_1.toml` and dataset `e3a-22100375c9d9` are kept as records.
  From E3a2 on, commission is 5.3% of summed absolute gross P&L in training (E3a2) and 5.4% (E3a3).
  A quantified E3a-vs-E3a2 effect of the commission alone: **not found**. The engine never used the
  constant: it reads each trade's own commission from the report.
- **Commits:** 0834b3e (pre-registration and the correction record in data_sources.md and
  generator.md), 356e630 (code).

## 4. Swap

- **What changed:** swap was not modelled in v1 and v1.1. v1.2 charges long -$69.25 and short
  +$17.15 per lot per night at the server-time day change, triple on Wednesday night.
- **Step:** E3a2 (generator v1.2).
- **Why:** the broker specification (A3); a generator without swap understates the cost of holding
  overnight, and swap is asymmetric between long and short.
- **Effect on reported numbers:** swap is 2.3% of summed absolute gross P&L in training (E3a2),
  4.2% (E3a3), martingale 10.9% / 10.5%. The swap is a constant for every year (stated limitation:
  historical swaps were much smaller in 2016-2021), so E3a2 also reports P(good) with zero swap:
  all pure 0.353 with swap vs 0.363 without, in training ([generator.md](generator.md)). The label
  keeps the swap.
- **Commits:** 0834b3e, 356e630.

## 5. Generator v1.2 -> v1.3

- **What changed:** skill is never below 0: `max(0, centre + 0.3 x U(-1, 1))`; the Random novice's
  skill is exactly 0 (also its share in a blend). Every other v1.2 value unchanged; v1.2 still
  reproduces.
- **Step:** E3a3.
- **Why:** a negative skill means the generator looks at the future and takes the wrong side on
  purpose, which no human does; it contradicts the guide's "Random novice" and makes
  `skill_vs_random` behave as it cannot in real traders (decision 83). The brief asked for a redraw;
  clipping was chosen before anything was written, because a redraw would move martingale's mean.
- **Effect on reported numbers:** a new dataset, `e3a3-b39bbd64962b` (12,312 traders); shortcut
  check macro F1 0.162 (E3a2: 0.147; threshold 0.20). The E3a2 validation and test aggregates were
  seen (including the overtrader test P(good) 0.80) and are disclosed; nothing was changed on them.
- **Commits:** caa8c56, 9fccfbc.

## 6. Detector calibration and validation statuses

- **What changed:** E3b replaced the provisional v2 detector thresholds with values chosen on the
  synthetic training split (highest F1 with FPR <= 5%, ties to the stricter), a v3 martingale chain
  (no median-volume condition), rate-based no-stop structures, and `return_concentration`
  descriptive: `score_v3.toml` (SHA-256 20631eba...), engine trader-eval/0.4. E3c then gave each
  detector a validation status in [model_card_detectors.md](model_card_detectors.md).
- **Steps:** E3b (calibration), E3c (statuses, figures and docs only).
- **Why:** E2c marked all detector thresholds provisional until E3; E3c documents how far the
  synthetic check supports each one.
- **Statuses (validation P / R / F1 / FPR):** grid and no_stop validated; revenge, martingale
  (recall 0.305 training, 0.274 validation) and stop_moved_away validated with caveat (low recall);
  overtrading validated with caveat (validation FPR 0.069); tilt experimental (no ground truth in
  the generator; no cap, no weight).
- **Effect on reported numbers:** E3c changed no data, model, configuration, threshold or score;
  re-running notebook 02 reproduced every E3b figure byte for byte.
- **Commits:** e32f066 (pre-registration), 39e9776 (calibration and score_v3), 1959b4f (statuses).

## 7. Layer B intercept offset and the band rule

- **What changed:** Layer B v1.1: one additive log-odds offset, **+0.6382**, fitted by maximum
  likelihood on the 575 validation traders whose history ends on or after 2023-10-01; coefficients,
  intercept and preprocessing byte for byte layer-b-v1. Band: weekday-matched days only when every
  weekday has 2+ trading days, else days pooled; under 3 trading days no band
  (`too_few_trading_days`). Engine trader-eval/0.5.1.
- **Step:** E4c (pre-registered as E4c-corrections-v1 before anything was fitted).
- **Why:** after the October 2023 spread break (correction 2) good outcomes are more common (0.506
  good on or after, 0.346 before), and every production trader and the whole test split are after
  it; Layer B under-predicted there (mean 0.425). The band was under 1 point for 23.3% of traders.
- **Effect on reported numbers:** validation after the break, in-sample: mean 0.425 -> 0.506
  (observed 0.506), Brier 0.171 -> 0.164, log loss 0.526 -> 0.500, AUC unchanged; before the break
  it now over-predicts slightly (0.375 vs 0.346). Bands under 1 point: 23.3% -> 0.2%. On the test
  split (E8a): mean P(good) 0.528 vs 0.551 observed, the honest number.
- **Commits:** 7e34cc6, 2f2e958.

## 8. Weak points: E5 -> E5b -> E5c (decision 78)

- **What changed:** E5 (E5-weak-points-v1) was written from the step brief before the design
  documents were in hand. The E5b audit ([design_alignment.md](design_alignment.md)) compared it
  with the guide and decision 78. E5c (E5c-weak-points-v2) applied the audit: trend segments
  (H1 EMA(50) slope), hour blocks removed, 15 trades per segment (rest 10), mean R with a two-sided
  bootstrap, Benjamini-Hochberg at q = 0.05 (E5: 0.10), one money definition with the -1% rule,
  behavioural tier first, Layer B contributions as model explanations, the two decided what-if
  replays (fixed 1% risk; no trade within 30 minutes after a loss), and advice keys. Engine
  trader-eval/0.6.1. E5's rules stay frozen in `tools/trader_synth/weak_points_e5.py`.
- **Steps:** E5, E5b (docs only), E5c.
- **Why:** where the decisions differ from the guide or the brief, the decisions apply; the E5
  results were seen and no E5c change was chosen from them.
- **Effect on reported numbers:** score, type, band, grade and style change unchanged (tested).
  Planted behaviours, all archetypes, H2: recall 47.4% -> 32.9%, false rate 12.3% -> 8.2%;
  significant segments before BH 1,702 -> 1,182; eligible segments 19,253 -> 16,485
  ([weak_points.md](weak_points.md), section 6).
- **Commits:** b2c741a (E5), 7b666f5 (E5b), eb4e9a6 and 9457ca7 (E5c).

## 9. The E5d delta sign and the model-explanation rule

- **What changed:** descriptive feature groups of [features.md](features.md) (14) are never
  model-explanation weak points (they stay in the contributions); a group needs c < 0 and a gain of
  at least **5 Score_B points** (E5 A7's 5-point rule), delta = 100 x (sigmoid(z - c) - sigmoid(z)),
  ordered by delta. Engine trader-eval/0.6.2.
- **Sign:** the step brief wrote 100 x (sigmoid(z) - sigmoid(z - c)), which is negative for every
  c < 0, so no group could pass "delta >= 5 and c < 0". The pre-registration uses the gain the brief
  describes in words and records the reversal (`preregistration_E5d.toml`, `sign_note`).
- **Step:** E5d.
- **Why:** E5c showed model explanations filling the weak-point list (seen and disclosed).
- **Effect on reported numbers:** validation traders with a model item 89.5% -> 48.9%; with no weak
  point 6.7% -> 30.0%; reported weak points 5,790 -> 2,438 (model explanations 5,011 -> 1,659; the 779
  money weak points unchanged); mean per trader 3.19 -> 1.34. Everything else byte-identical to the
  E5c reference (tested).
- **Commits:** 40efe13, 6757f7b.

## 10. The missing-price guard

- **What changed:** with 10+ closed trades and price coverage below 0.90, or no price source, the v3
  report withholds the outcome score, the final score with its band and grade, the confidence and
  the model explanations (reason `prices_unavailable`, with the coverage). Rule score, trader type
  (with a note), detectors, money weak points and what-if stay. Engine trader-eval/0.6.3
  (`app/trader/price_guard.py`).
- **Step:** E8a2, **after the test** (pre-registered as E8a2-price-guard-v1).
- **Why:** the final test showed that without prices Layer B is miscalibrated: mean P(good) 0.842
  against 0.551 observed, Brier nearly doubled; the classifier holds (macro F1 0.921).
- **Effect on reported numbers:** none with prices: byte-identical to E8a apart from
  `engine.version` (40/40 synthetic validation histories, the real trader and the revenge persona).
  Coverage was 1.0 for every train and validation trader, so 0% of validation is withheld; without
  prices 40 of 40 withheld. No model, threshold or rule changed; the test split was not opened
  again. [final_test.md](final_test.md); freeze manifest "After the test" (47c3b23e) in
  [freeze_E8.md](freeze_E8.md).
- **Commits:** 9cee855, 597eef9, faf1b44 (check scripts).

## 11. Language-model time limits

- **What changed:** narrative_v1 (E6) allowed 10 s a call, 2 calls and 20 s in total.
  E6b-narrative-v1.1 sets **20 s a call, 30 s of language-model time a request**, the regeneration
  only with at least 10 s of it left, and no call with under 30 s of the report's budget left.
  Wording, rules, template and number check unchanged.
- **Step:** E6b, **after the test**, registered before the live run.
- **Why:** two test calls timed out at the 10 s limit (the diagnostic call took 11.8 s); the route
  budget is 60 s and the 878-trade analysis about 20 s, so a 30 s total keeps the worst case near
  50 s.
- **Effect on reported numbers:** no score or report field changes (B2 equality identical in all
  four groups). Mocked worst case on 878 trades: 34.1 s. Live run (gemini-3.6-flash): the free key's
  quota stopped it after 13 of 187 calls; 6 answered within 20 s and all passed the check, 7 timed
  out (one answer at 20.4 s, not used). The live pass rate is not established; the template
  (800 of 800 offline) carried the rest ([narrative.md](narrative.md)). Freeze manifest 64cb1851.
- **Commits:** 3f20280, e841bd9 (answered calls and the quota limit reported).

## 12. Live-run figures

- **What changed:** `llm_latency` shows every answered call as a point, with n per language, the
  20 s line, and the late answer marked; `llm_rejections` says when no call was rejected instead of
  drawing an empty chart. Per-call rows were added to the CSV from the saved E6b rows (no new call).
- **Step:** E9, part A.
- **Why:** the E6b figures were hard to read with so few answered calls.
- **Effect on reported numbers:** none; a test checks that every value committed at e841bd9 is
  unchanged in these CSVs.
- **Commit:** d826061.

## 13. Removal of the stopped entry-quality model

- **What changed:** `trader-analysis/ml/`, its configs (`model_v1.toml`, `eval_v1.toml`,
  `model_holidays.toml`), `docs/features.md`, its test helpers, its 25 test files and
  `test_calendar_concurrency.py` were removed (97 files, R1); the stale `ml` entries in
  `trader-analysis/pyproject.toml` followed (R2). Its private data (`<private-dir>/ml/`) was deleted
  after the checks passed; it was never in git.
- **Steps:** R1, R2, by the owner's decision; decision 64 had stopped the model.
- **Why:** the model was stopped and nothing that stays used it.
- **Effect on reported numbers:** none. trader-analysis tests 1,035 passed / 41 skipped without the
  private folder and 1,076 passed with it (the E1 milestone-1 counts); ai-service team tests 807.
  Design alignment row 64 reads "stopped; removed 2026-12-24".
- **Commits:** 58d1ec3 (R1), 881480e (R2).

## 14. Packaging of the trader data files (Docker)

- **What changed:** one entry in `[tool.setuptools.package-data]` of `ai-service/pyproject.toml`:
  `"app.trader"` with the report schemas, configs, calendar and model files (and the two
  `.gitattributes` files, which `*` skips). A new test, `tests/trader/test_packaging.py`, builds
  the wheel and checks that every non-.py file of `app/trader` is in it.
- **Steps:** found in E10 (the deployment audit), fixed in E11 with the owner's approval as a
  team-file change beyond decision 68 (recorded for Amendment 5 in
  [design_alignment.md](design_alignment.md)).
- **Why:** the Docker image installs ai-service with `pip install .`; without the entry none of
  the 28 data files of `app/trader` was installed and `POST /v1/trader/evaluate` failed in the
  image. Tests and local runs used the source tree, so they did not show it.
- **Effect on reported numbers:** none. No engine file, model, config or frozen file changed; the
  freeze manifests are unchanged. An installed wheel returned a valid schema-v3 report.
- **Commit:** the E11 commit ("package trader data files so the evaluate route works when
  installed (Docker)").

## 15. Supplementary experiments after the freeze (T4): no engine change

- **What changed:** nothing in the engine. Two **supplementary, post-freeze, supervisor-requested**
  experiments were added, each in its own notebook: (A) a neural-network (MLP) trader-type
  classifier trained on exactly the data of the T3 classifiers
  (`comparisons/15_t4_mlp_deep_learning.ipynb`); (B) the frozen served pipeline on each trader's
  first N closed trades (`comparisons/16_t4_trade_count_robustness.ipynb`). New code:
  `tools/trader_synth/t4.py`, `t4_support.py`, `tests/trader/test_t4.py`.
- **Steps:** T4, pre-registration T4-supplementary-v1 (`preregistration_T4.toml`, committed alone
  before any test4 trader was generated or any T4 model trained).
- **Test4:** a new sealed set of 1,844 synthetic traders (generator v1.3 unchanged, seed
  20261227), generated, checked and **opened once at 2026-12-26T21:37:39+00:00** by `t4.open_test4`
  (opening log `tools/trader_synth/experimental/t4/test4_opening.log`). Its price period
  (2024-07-01 to 2025-06-30) is shared with the original and third tests because no period that
  avoids every earlier test fits inside the price data; it shares no trader, id or seed with any
  earlier split or test. The original test, the fresh test and the third test were not opened again.
- **Why:** the supervisor asked whether a neural network classifies better (Kim et al.,
  arXiv:1812.06175) and how the results depend on the number of trades (arXiv:2505.21662).
- **Effect on reported numbers:** none of the engine's numbers change. Findings: the MLP's test4
  macro F1 is 0.910 calibrated against
  0.942 for the served LightGBM (paired bootstrap delta
  -0.032, 95% CI -0.047 to -0.016);
  the served pipeline's macro F1 is 0.857 with 15 trades and
  0.931 with 30, and the pre-registered reliability threshold is met from
  30 trades. The engine is unchanged whatever the results showed.
- **Commits:** 14a562c (pre-registration), 6ee57db (code and validation results, before the
  opening), and this step's commit (results and notebooks).
