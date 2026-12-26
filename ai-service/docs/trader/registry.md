# Pre-registration registry (decision 82)

Each pre-registration is frozen and hashed before the run it governs. Hashes are SHA-256 of the
file with LF line ends (`app.trader.engine.config.file_hash`), so they are the same on every
checkout. A changed file needs a new entry; an entry is never edited after its run.

| Id | Date | File | SHA-256 | Governs | Status |
|---|---|---|---|---|---|
| E3a-dataset-v1 | 2026-12-22 | `tools/trader_synth/config/preregistration_E3.toml` | `d31e7605a2cb621f88fe8e263f3d85d0a09ae4be954fecc3fb57d9ba82d659c5` | the synthetic trader dataset (step E3a) | frozen before generation |
| (generator) | 2026-12-22 | `tools/trader_synth/config/generator_v1.toml` | `afbd787c9b92f29aacf3bf147dfb7a7d945928c523e7cf646e06d700e6f57346` | named by E3a-dataset-v1 | frozen before generation; superseded by v1.1 |
| (generator v1.1) | 2026-12-22 | `tools/trader_synth/config/generator_v1_1.toml` | `67da4df7dff515b95dab81eae83faccedc25581737d3636de3c0be7a6fccabcb` | the E3a dataset (correction allowed by E3a-dataset-v1) | written after a training-split sanity check, before any validation or test trader |
| E3a2-dataset-v1 | 2026-12-22 | `tools/trader_synth/config/preregistration_E3a2.toml` | `e32823fd93d4cf96ed919a99e3b3b9b435fcdee9a5608ce1f8027d1161edff5d` | generator v1.2 and the regenerated balanced dataset (step E3a2) | frozen before generation (only the training skill pilot ran before it) |
| (generator v1.2) | 2026-12-22 | `tools/trader_synth/config/generator_v1_2.toml` | `863d81bf83689c1af7ee0bae715636d40d200a56cbca42b2b1a542f789e2d524` | named by E3a2-dataset-v1 | frozen before generation; skill centres from the training pilot |
| E3a3-dataset-v1 | 2026-12-23 | `tools/trader_synth/config/preregistration_E3a3.toml` | `91976a40ed327c0e1d10ee2b32baf49cbb9d64e50481607278e693742f4ad137` | generator v1.3 and the regenerated dataset (step E3a3) | frozen before generation (no trader generated before it) |
| (generator v1.3) | 2026-12-23 | `tools/trader_synth/config/generator_v1_3.toml` | `1d58b2176ec471b6d27f8c927dcfc904ba6601408c0d1e628724ac18ff576c57` | named by E3a3-dataset-v1 | frozen before generation; skill never below 0, novice skill 0 |
| E3b-detectors-v1 | 2026-12-23 | `tools/trader_synth/config/preregistration_E3b.toml` | `5994127292d947a605f756bdafc07e158d8775f30d8bad243fa05e6195606cb4` | detector ground truth, v3 structure, candidate grids and selection rule; score configuration v3 (step E3b) | frozen before any detector was computed on dataset e3a3-b39bbd64962b |
| (score_v3) | 2026-12-23 | `app/trader/config/score_v3.toml` | `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e` | the result of E3b-detectors-v1 (engine `trader-eval/0.4`) | written after selection on training, before validation was evaluated |
| E4a-classifier-v1 | 2026-12-23 | `tools/trader_synth/config/preregistration_E4a.toml` | `8e70128581c61260d8e8c548c5750d71814c284d5c555491f3080c312a98bf5b` | the trader-type classifier: inputs and exclusions, labels, calibration hold-out, model grids, selection, calibration, the unclear and OOD rules, metrics, the unsupervised check and the ablation (step E4a) | frozen before any model was fitted; the test split is not read |
| E4b-final-v1 | 2026-12-23 | `tools/trader_synth/config/preregistration_E4b.toml` | `45cebe46df6842c740f4de25ee40c20fb159682e10128fa1359384ff0302876c` | the classifier's probability floor, the Layer B outcome model (target, inputs and exclusions, logistic grid and CV, the LightGBM comparison), the final score with its grades and bootstrap band, the metrics (step E4b) | frozen before Layer B was fitted; the test split is not read |
| E4c-corrections-v1 | 2026-12-23 | `tools/trader_synth/config/preregistration_E4c.toml` | `e81b3080827a45a6233b8853064b69e49868334303e101cfec9e23dfd413713b` | a Layer B intercept offset for the October 2023 cost shift and the bootstrap band rule for short histories (step E4c) | frozen before the offset was fitted and before any band was computed with the new rule; the test split is not read |
| E4d-robustness-v1 | 2026-12-23 | `tools/trader_synth/config/preregistration_E4d.toml` | `2d1c6c897ffc6c29a237579cad584fc5cbaffc48f396aaab0329d42dd914e77b` | the human layer h of the generator (behaviours H1-H6 with probabilities per severity), the robustness set (8 x 60 pure traders x clean / light / medium / heavy, paired twins, new seeds, validation window), the metrics and four expectations (step E4d) | frozen before any robustness trader was generated; evaluation only, nothing is fitted; the test split is not read |
| E4e-style-change-v1 | 2026-12-23 | `tools/trader_synth/config/preregistration_E4e.toml` | `3d71a746c88404c12108515f8d91e7be12cf14fed8df244c0b004c0d6689934a` | the style-change check on the frozen classifier (early and recent halves, the detection rule, the report field), its evaluation on the E4d robustness set and the validation split, one expectation, and the Layer B gap breakdown (step E4e) | frozen before the check was computed on any data; the E4d drift result was seen and motivates it; the rule is fixed without trying alternatives; evaluation only; the test split is not read |
| E5-weak-points-v1 | 2026-12-23 | `tools/trader_synth/config/preregistration_E5.toml` | `193767f5d24f65ae9d0ee921528407c27962d95b96e23a121b0044a8cc9dd6c0` | weak points and what-if: the candidate segments and their edges, eligibility, the permutation test with Benjamini-Hochberg, the stability rule, money impact, detector weak points and their merging, Layer A weak points and the feature mapping, the what-if, the evaluation on planted behaviours and the validation split, two expectations (step E5) | frozen before weak points were computed on any data; weak points never change the score, type, band or grade; the test split is not read |
| E5c-weak-points-v2 | 2026-12-24 | `tools/trader_synth/config/preregistration_E5c.toml` | `157181848da0e09b0a35ec222c155e7eb4aadf23448be6c6a09b49e6c6fd1b3d` | weak points and what-if aligned with decision 78 and the guide (E5b audit): segments with trend and without hour blocks, 15 trades, mean R with a bootstrap test, BH q = 0.05, own money total with the -1% rule, behavioural tier first, Layer B contributions, the two decided what-if replays, advice keys, the evaluation (step E5c) | frozen before any new rule was computed on data; E5 results were seen and no change is chosen from them; the test split is not read |
| E5d-model-explanations-v1 | 2026-12-24 | `tools/trader_synth/config/preregistration_E5d.toml` | `a040ee3df02570e84efd22db8c07ba6640463916b471b529cf4fa9b4de2a83eb` | selection of model-explanation weak points: descriptive feature groups (features.md) excluded; a group needs c < 0 and at least 5 Score_B points of gain (E5 A7's 5 points), ordered by that gain; delta added to the contributions (step E5d) | frozen before the new rule was computed on data; E5c's result that model explanations filled the list was seen; no target share, no alternative threshold; the test split is not read |
| E8a-final-test-v1 | 2026-12-24 | `tools/trader_synth/config/preregistration_E8a.toml` | `c7e5d32eb9ad052c2a5327b9391aa5e90f4ac968a5cd7c5219bf5e68b56d4408` | the frozen engine (freeze_E8.md, manifest `c032904a…`) on the test split once; the no-price check; the real trader with verification; the revenge persona (R1-R3) and the disciplined persona's expectations (D1-D3, step E8b) | frozen before the test split was opened and before any real or persona report was computed with the frozen engine |
| E8a2-price-guard-v1 | 2026-12-24 | `tools/trader_synth/config/preregistration_E8a2.toml` | `bdd24fdf00c5541ecfeca8ccd22a86e9a2c0bc97d71e04640a8c2522703144d8` | **after the test**: the outcome and final scores are withheld when price coverage is below 0.90 or there is no price source (10+ trades); nothing changes with coverage >= 0.90 | frozen before the guard was written; coverage measured on train and validation only, the test split not opened again |
| E6-narrative-v1 | 2026-12-24 | `app/trader/config/narrative_v1.toml` | `82ae0d42a9e8f2ef7c881efcec6fdc4d9d6c54eab08ba31825ac525878e5c1db` | **after the test**: the written explanation (payload, structure, wording rules, advice texts in English and Arabic, number check, LLM settings, prompt); changes no score, type, band, grade, weak point, what-if or guard output | fixed before any language-model call; design in `docs/trader/narrative.md` |
| E6b-narrative-v1.1 | 2026-12-24 | `app/trader/config/narrative_v1.toml` | `a464d0273ec2feb2d624210f3138dac6188726dd1622c0de15a311f3cfd5693d` | **after the test**: the narrative's time limits only (20 s a call, 30 s language-model budget a request, the regeneration only with at least 10 s of it left, no call with less than 30 s of the report's time budget left); wording, rules, template and number check unchanged | registered before the live evaluation (step E6b); the diagnostic call took 11.8 s against 10 s |
| Q2-calibration-comparison-v1 | 2026-12-24 | `tools/trader_synth/config/preregistration_Q2.toml` | `b72dbe7aca768fbbbeb11ed801d416cb182411fb56b5e6e68e9ad1d2fde6ab12` | **after the test**: supervisor-requested calibration comparison as a separate experimental engine (none / isotonic / sigmoid, all with the 0.005 floor, fitted on the E4a hold-out), decided on validation by a fixed rule; the served engine stays isotonic + floor; a candidate goes to a fresh test (Q2b) only | committed alone (617634d) before any Q2 number was computed; Q1's no-floor numbers were seen; the test split not opened again |
| Q2b-fresh-test-v1 | 2026-12-24 | `tools/trader_synth/config/preregistration_Q2b.toml` | `85f2fad515a2ef699f6e718eebf626b2ae931ddb6ea609a351658027c369e67b` | **after the test**: the fresh final check of Q2: 1,844 new synthetic traders (generator v1.3 unchanged, seed 20261224, 2025-07-01 to 2026-11-30, the newest pinned FxPro export); the served engine and the Q2a candidate evaluated once each; no decision rule, reported to the owner | committed alone (5c7eaa0) before any fresh trader was generated; the original test split not used |
| T4-supplementary-v1 | 2026-12-27 | `tools/trader_synth/config/preregistration_T4.toml` | `d49723d4634af56cbf1712f3187747de93628630698bf3e9e5a3a7359f8f1e78` | **supplementary, post-freeze, supervisor-requested**: (A) an MLP trader-type classifier against the T3 classifiers on exactly their data; (B) the served pipeline on each trader's first N trades; both evaluated once on a new sealed test set (test4, seed 20261227, 2024-07-01 to 2025-06-30, the price period shared with the original and third tests); no decision rule; the engine unchanged | committed alone (14a562c) before any test4 trader was generated or any T4 model trained; test4 opened once at 2026-12-26T21:37:39+00:00 |

Changes to the generator (`generator_v1.1` and later) are allowed only for the reason the
pre-registration gives (a training-split sanity figure); each is listed here with its reason.

**generator_v1.1 (2026-12-22).**
- **Check:** a training-split sanity check, using the first 40 pure training traders of each
  archetype (figure `E3a/definition_check`).
- **Finding:** three archetypes did not behave as their own definitions say:
  - disciplined: "TP hits", but 60% of trades ended on the time limit;
  - martingale / grid: "win rate 70-90%", but 52% was measured;
  - overtrader: "small - after costs", but -0.44 R a trade, with the spread alone 0.35 R.
- **Changes:** three ranges (docs/trader/generator.md, "v1 -> v1.1"). Skill, costs, counts and
  every other value are unchanged.
- **Not seen:** no validation or test trader was generated before the change.

**generator_v1.2 (2026-12-22, step E3a2).**
- **Why:** the E3a review found problems visible on the TRAINING split and against the guide's own
  definitions:
  - the commission was inferred from one trade;
  - there was no swap;
  - every archetype had the same skill, against the guide's "Edge" column;
  - every trader sized by percent risk, so real traders fell outside the synthetic `risk_cv`
    range;
  - fast traders had no regime;
  - the regime came out as planned only 37-42% of the time.
- **Disclosure:** the E3a validation and test aggregates (P(good)) were seen in that review. No
  model has been trained. Every v1.2 change is justified by the training split, the guide or the
  broker's specification (FxPro MT5 GOLD symbol specification, read 22 December 2026), never by
  validation or test results.
- **Changes:** listed in docs/trader/generator.md, "v1.1 -> v1.2".
- **Skill centres:** set on a TRAINING pilot of 40 traders per archetype with its own seed, by a
  rule written before the pilot ("Skill pilot" there).
- **Record:** the E3a dataset (e3a-22100375c9d9) is kept unchanged.

**Performance fix, no behaviour change (2026-12-23, step E3a2).** Not a generator version: the
config `generator_v1_2.toml` and `preregistration_E3a2.toml` and their hashes are unchanged, so
the dataset id stays `e3a2-ff9044b95252` (it is computed from those two hashes only).
- **Problem:** the first full E3a2 run (started 2026-12-22 19:02) was on course for about 12 hours
  against E3a's 64 minutes. A profile of 16 training candidates (2 per archetype) put 84 of 95
  seconds (89%) in one call: the v1.2 direction draw (`_side_v12`) found the bar at the end of the
  planned holding time with `searchsorted(p.t, minute + hold, side="right") - 1`, where `hold` is
  a float and `p.t` an int64 array of whole minutes, so numpy converted the whole minute index to
  float on every call (about 2.4 ms a call). Swap, commission and the 12 worker processes were not
  the cause.
- **Fix:** `last_bar_at_or_before(t, x)` = `searchsorted(t, floor(x), side="right") - 1`. The
  search finds the last bar at or before `x`; because every `t` is a whole minute, `t <= x`
  exactly when `t <= floor(x)`, so the integer form (floor, not ceil) returns the same index for
  every `x`. Only the v1.2 path uses it; the v1.1 line is untouched, so E3a reproduces as before.
- **Evidence:**
  - unit test `test_integer_bar_lookup_matches_the_float_search`: 40,004 values (on a bar,
    between bars, 1e-6 either side, before the first and after the last bar), all equal;
  - 88 TRAINING candidates (the 16 profiled ones, 8 more per archetype spread across the plan,
    8 overtrader blends) run through `run_one` twice, old lookup and new: every trader row
    (labels, both sensitivities, sizing, costs, score), every feature and every history trade
    identical, 88 of 88 (7,400 history trades); in the old run each of the 88,089 lookups was
    also computed the new way, 0 mismatches; SHA-256 of all outputs, old and new:
    `80abf0aea1ef5a9235c8de57e37fa78f601b64ab468cb2ceb8a00f6465f4bc5a`.
- **Also added:** a progress log (`progress.log` next to the private dataset, flushed to disk:
  traders done per split and stage, rate, time left). The aborted first run was stopped after its
  training candidate stage (old lookup); its partial folder is kept aside in the private folder.
  The restarted run (new lookup) wrote a byte-identical `train_candidates.parquet`: all 13,804
  training candidates, SHA-256 `b85dc95c295ac754ca2dfddeb5e35741797795f255c8d6b056af23450bdc64c7` in both runs.
- **Time:** the restarted run took 2 h 32 min (9,110 s, 12 processes) against about 12 hours
  projected for the first.

**generator_v1.3 (2026-12-23, step E3a3).**
- **Why:** in v1.2 the skill pilot set the Random novice's centre to -0.3, and gambler and
  martingale had negative tails (skill down to -0.1 and -0.2). A negative skill means the generator
  looks at the future and takes the WRONG side on purpose. That is not a human behaviour: a trader
  who is reliably wrong would be profitable by reversing. It also contradicts the guide's name
  "Random novice", and it lets `skill_vs_random` behave in synthetic traders as it cannot in real
  ones (decision 83). The change is justified by the guide's definition, not by any result.
- **Disclosure:** the E3a2 validation and test aggregates were seen, including the overtrader test
  P(good) of 0.80. No change is based on them, and no model has been trained.
- **Change:** skill = max(0, centre + 0.3 x U(-1, 1)), so a draw below 0 is exactly 0 (random
  direction, a real "no skill" trader). The novice's skill is exactly 0 (centre 0, half-width 0):
  every novice trade takes a coin-flip direction; its negative edge comes from costs, risk and
  exits, as the guide describes. In a blend the centre and the half-width are weighted by the
  blend weight, so the novice share contributes 0 skill. Every other centre and every other v1.2
  setting is unchanged; no new skill pilot.
- **Correction to the E3a3 brief, recorded as asked:** the brief first said "truncate by redraw,
  not clip". Redrawing moves each archetype's mean skill away from its pilot-calibrated centre
  (martingale 0.10 to 0.20, gambler 0.20 to 0.25), so the project owner replaced it with clipping
  at 0 before anything was written or hashed. Clipping keeps the means close to the centres
  (gambler about 0.21, martingale about 0.13); the share of traders at exactly 0 is gambler 1/6
  and martingale 1/3.
- **Unchanged:** v1.2 and E3a2 reproduce exactly. The new code path applies only when the config
  has a per-archetype half-width, and 22 of 22 sampled E3a2 training traders re-simulate
  identically. The E3a2 dataset (e3a2-ff9044b95252) is kept unchanged as a record.

**E3b-detectors-v1 (2026-12-23, step E3b).**
- **Governs:** the detector calibration on dataset e3a3-b39bbd64962b and score configuration v3
  (`app/trader/config/score_v3.toml`, engine `trader-eval/0.4`).
- **Frozen before:** any detector was computed on the dataset with any listed value.
- **Disclosure:** the v2 provisional flag rates per archetype on the E3a3 training split were
  seen (figure `E3a3/detector_flags`, stored by the dataset build). Nothing else about the
  detectors on this dataset was seen.
- **Ground truth:** from the generator's per-trader behaviour parameters, not from archetype names
  (mapping table in generator.md, "Detector ground truth (step E3b)"). Blends: present if the
  archetype that carries the behaviour has weight >= 0.5.
- **Structure, by definition:** martingale episodes are geometric chains of at least s
  consecutive escalations inside one losing streak, without v2's median-volume condition (it hid
  the 0.5 -> 1 -> 2 -> 4 doubling trader, found in E2c); no-stop is rate based (share without an
  initial stop >= q); return_concentration becomes descriptive.
- **Selection:** training only; highest F1 among candidates with FPR <= 5% (else the lowest FPR);
  ties to the stricter candidate. Validation evaluated once, after selection.
- **Result:** `score_v3.toml` (hash in the table), written and hashed after the selection on
  training and before validation was evaluated; results in generator.md, "Detector calibration
  (step E3b results)". Every detector reached FPR <= 5% on training; on validation overtrading's
  FPR is 6.9% (reported, nothing changed).

**E4a-classifier-v1 (2026-12-23, step E4a).**
- **Governs:** the trader-type classifier (decision 75) on dataset e3a3-b39bbd64962b with score
  configuration v3 (unchanged).
- **Frozen before:** any model of any kind was fitted on the dataset.
- **Disclosure:** the E3a3 figures and every E3b result were seen, and label-free summaries of the
  training split (missing shares, category values, trade-count buckets, dates) were read to write
  the input list. No classifier result was seen.
- **Inputs:** 94 columns: 42 engine features, a missing indicator for each, and one-hot style and
  main session. Excluded, with reasons in the file: generator settings and anything a real report
  cannot give (ea_share), features that are mainly a function of the number of trades
  (edge_pvalue, skill_vs_random), the always-unavailable symbol features, and every detector output
  and the Layer A score (their thresholds were chosen on this training split).
- **Selection:** 5-fold CV on the fitting part (80% of training), grouped by trader and
  stratified; weighted log loss. LightGBM is final unless a baseline beats it by more than one
  standard error. Isotonic calibration on the 20% hold-out only. Validation evaluated once, after
  every choice. The test split is not read.
- **Result:** the features were rebuilt with 0 differences from E3b. LightGBM was chosen (CV log
  loss 0.727 against 0.816 for the random forest and 0.865 for logistic regression); no baseline
  qualified. Validation was evaluated once: macro F1 0.942 on pure traders, log loss 0.752
  calibrated. The pre-registered isotonic calibration raised validation log loss from 0.701; this
  is reported and not changed. Unclear 4.7%. The ablation with detector inputs gains nothing on
  validation. Details: docs/trader/model_card_classifier.md. Model files:
  `app/trader/models/` (manifest SHA-256
  `a904cdaa217cbdccc331d7133aefdfa74376d9cefdeb9a464e7416f3b8732b90`).

**E4b-final-v1 (2026-12-23, step E4b).**
- **Governs:** the classifier's probability floor, the Layer B outcome model (decision 76) and the
  final score with its grade and bootstrap band (decision 77), on dataset e3a3-b39bbd64962b with
  score configuration v3 and the E4a classifier files (all unchanged).
- **Frozen before:** any Layer B model was fitted.
- **Disclosure:** every E4a result was seen, including the 7 validation traders with a calibrated
  probability of exactly 0 for a true archetype, which is why the floor exists. The P(good)
  aggregates of the E3a and E3a3 dataset reviews were seen, validation and test included. One
  bootstrap timing was measured on a training history; no outcome was read.
- **Floor:** 0.005 per class after calibration, then renormalised. It was chosen after seeing
  validation, so its validation figures are post-hoc; the committed calibrator is unchanged.
- **Layer B:** good = 1 for drawdown <= 30% and net return > 0 over the hidden 6-month window
  (blown = 0); one row per trader. Inputs are the classifier's 94 columns; detectors, Layer A
  and classifier outputs are excluded. L2 logistic regression, 8 values of C, 5-fold CV on the
  E4a fitting part (stratified by label and archetype), log loss; refit on the fitting part, no
  class reweighting. LightGBM is a reported comparison only.
- **Final score:** 0.5 x Layer A + 0.5 x 100 x P(good). The guide defines no grades, so A >= 80,
  B 65-79.99, C 50-64.99, D 35-49.99, E < 35. Band: 500 weekday-matched day-block resamples, 5th to
  95th percentile.
- **Result (2026-12-23):** C = 0.1 (CV log loss 0.325). Validation, once: AUC 0.891, Brier 0.134,
  log loss 0.423; it under-predicts (mean 0.344 against an observed 0.397, more histories after the
  October 2023 spread break). LightGBM comparison 0.895 / 0.133 / 0.415, reported only. Floor
  (post-hoc): classifier validation log loss 0.752 -> 0.715. Bands: 500 resamples fit in 13.6 s on
  878 trades (above the 10 s target, under 20 s). [model_card_layer_b.md](model_card_layer_b.md).

**E4c-corrections-v1 (2026-12-23, step E4c).**
- **Governs:** two corrections to E4b-final-v1, on dataset e3a3-b39bbd64962b with score
  configuration v3 and the E4a classifier files (all unchanged).
- **Frozen before:** the offset was fitted and any band was computed with the new rule.
- **Disclosure:** both items were noticed on the E4b validation result. No alternative method was
  tried (no Platt slope, isotonic, refit or other resampling scheme). The validation figures after
  the offset are in-sample; the test split gives the honest numbers in E8.
- **Offset:** every production trader and the whole test split are after 2023-10-01, where Layer B
  under-predicts (validation mean 0.425 against an observed 0.506). One additive offset to the
  log-odds, fitted by maximum likelihood on the 575 validation traders whose history ends on or
  after 2023-10-01; coefficients, intercept and preprocessing unchanged. The uncorrected Layer B:
  `layer_b_runtime.json` `cf44fd3642926654be0387847cfc0d6b6b2f7cbb02e08218c05edf39bcb1c791`,
  `layer_b_logistic.json` `922e0ed10c33d23bed412ae15e0a4086bf1b42768080ab1fd2285110e1c929e6`.
- **Band:** weekday-matched resampling only when every weekday present has at least 2 trading
  days; otherwise trading days are drawn from all days pooled. Fewer than 3 trading days: no band
  (reason `too_few_trading_days`). 500 resamples and the seed rule unchanged.
- **Result (2026-12-23):** offset +0.6382 log-odds (575 traders, Newton's method). Validation
  after the break, in-sample: mean 0.425 -> 0.506 (observed 0.506), Brier 0.171 -> 0.164, log
  loss 0.526 -> 0.500, AUC 0.847 unchanged. Served as `layer-b-v1.1` (runtime manifest
  `af787d371088e5cfbb3fb8f8d0150a34da37d3d78597248f2c16ff1c34f0c96c`). Bands under 1 point
  23.3% -> 0.2% of validation traders; 9.8% get no band (under 3 trading days); 500 resamples
  in 14.0 s on 878 trades. [model_card_layer_b.md](model_card_layer_b.md).

**E4d-robustness-v1 (2026-12-23, step E4d).**
- **Governs:** a robustness test of the frozen models (score_v3 and its detectors, the E4a
  classifier with the floor, Layer B v1.1 with the E4c offset, the E4c band rule) on human-like
  synthetic traders. Evaluation only: nothing is fitted or changed, whatever the results.
- **Frozen before:** any trader with the human layer was simulated.
- **Disclosure:** every result of E3a3 to E4c was seen, validation included.
- **Human layer:** six behaviours (drift to a second archetype, tilt bursts, stop handling,
  irregular activity, human sizing, rule breaks by careful types), with probabilities per
  severity in the file; off by default, and byte-identical to generator v1.3 when off; its own
  random stream.
- **Set:** 480 pure base traders (8 x 60, seed 74401, disjoint from every stored dataset), each
  simulated clean and at three severities on the same seed; validation price window only.
- **Expectations (descriptive):** light macro F1 drop <= 0.05; medium confident accuracy >= 0.85;
  unclear rate non-decreasing with severity; Layer B AUC >= 0.80 at medium.
- **Result (2026-12-23):** 1,920 variants (480 x 4), 178,174 history trades, 23.8 min on 12
  processes; dataset `e4d-4df167cf6716`. All four expectations met: light macro F1 drop 0.012;
  medium confident accuracy 0.929; unclear 2.9% / 4.5% / 10.1% / 17.0%; Layer B AUC at medium
  0.853. Drift traders: both archetypes in the top two for 29% / 34% (medium / heavy). Martingale
  and overtrading false-positive rates reach 31% / 26% at heavy (tilt bursts). Nothing was fitted
  or changed. [robustness.md](robustness.md).

**E4e-style-change-v1 (2026-12-23, step E4e).**
- **Governs:** a style-change check on the frozen trader-type classifier (the classifier on the
  early and the recent half of a history of 60+ trades) and its report field, its evaluation,
  and a breakdown of Layer B's gap on the E4d robustness set. Evaluation and reporting only:
  no model, threshold, cap, calibration, offset or band rule is fitted or changed.
- **Frozen before:** the check was computed on any data.
- **Disclosure:** every result of E3a3 to E4d was seen; the E4d drift result (a switched trader
  is usually read as one style) motivates the check. The rule (60 trades, equal halves, both
  confident at 0.5 or more, different types, not conservative/disciplined or novice/gambler) is
  fixed as written without trying alternatives.
- **Evaluation:** recall on E4d drift traders (medium, heavy) with and without similar-pair
  drifts and by switch position; order; false-positive rates on E4d non-drift traders per
  severity and on validation pure and blend traders; assessed shares; Wilson 95% intervals.
- **Expectation (descriptive):** false-positive rate <= 10% on validation pure traders.
- **Result (2026-12-23):** 846 robustness and 764 validation histories assessed (all 846
  rebuilt E4d histories reproduce the stored features). Recall on drift traders 29.0% [22.6,
  36.4] (47 / 162), 31.5% without similar pairs; 44% when the switch is near the middle; order
  right for 83% of those detected. False positives: validation pure 0.8% (4 / 492, expectation
  met), blends 7.4%, E4d non-drift 1.0-1.4%. Layer B gap: clean twins +0.043 (+0.076 before the
  break, -0.014 after); the human layer adds 0.026-0.045 (+1.3 to +2.2 final-score points).
  Engine `trader-eval/0.5.2`. [robustness.md](robustness.md).

**E5-weak-points-v1 (2026-12-23, step E5).**
- **Governs:** the report's weak points: money weak points (segments of the trader's own trades
  tested by permutation with Benjamini-Hochberg and a stability rule, and flagged detectors,
  merged by trade overlap), Layer A weak points, and the hindsight what-if. They never change the
  score, type, band or grade.
- **Frozen before:** weak points were computed on any data.
- **Disclosure:** every result of E3a3 to E4e was seen. The guide and Amendment 4 are not in the
  repository; the rules are the step brief's, fixed in the file without tuning.
- **Evaluation:** planted behaviours of the E4d set (H2, H3, H4, H6; recall on heavy, false rate
  on clean twins; careful types and all archetypes) and the validation split.
- **Expectations (descriptive):** careful types, each behaviour: false rate on clean twins
  <= 10%, and recall on heavy above the false rate.
- **Result:**
  - Careful-type false rates are 0% for all four behaviours (E1 met).
  - Careful-type recall: H2 10.3% (3/29), H3 27.3% (3/11), H4 0/1, H6 0/21. E2 is met for H2 and
    H3 and not met for H4 and H6.
  - All archetypes: H2 recall 47.4% vs false rate 12.3%.
  - Validation: 0.60 money weak points per trader, 48.4% with none; BH dropped 69% of the raw
    segment hits and stability 22% of the rest.
  - Weak points take 0.48 s on 878 trades.
  - Details: [weak_points.md](weak_points.md).

**E5c-weak-points-v2 (2026-12-24, step E5c).**
- **Governs:** the report's weak points, Layer B contributions and the top-level what-if list,
  replacing E5's run-time rules. They never change the score, type, band, grade or style change.
- **Source:** every change comes from decision 78, Component 3 and the guide (sections 9 and 11),
  as found by the E5b audit (`design_alignment.md`). Documented additions are marked as such.
- **Frozen before:** any new rule was computed on data.
- **Disclosure:** the E5 validation and robustness results were seen. No change is chosen from
  them.
- **Expectations (descriptive, as in E5):** careful types, each behaviour: false rate on clean
  twins <= 10%, and recall on heavy above the false rate.
- **Result (2026-12-24):**
  - Careful-type false rates are 0% for H2, H3 and H6 (E1 met); H4 has no eligible careful
    variant.
  - Careful-type recall: H2 4.0% (1/25), H3 25.0% (1/4), H6 0/9. E2 is met for H2 and H3 and not
    met for H6.
  - All archetypes: H2 recall 32.9% vs false rate 8.2%.
  - Validation: 0.43 money weak points per trader. BH dropped 62% of the raw segment hits,
    stability 11%, and the -1% rule 30% of the stable segments (and 271 detector weak points).
  - Model explanations reach 89.5% of traders (5,011 of 5,790 reported items); 6.7% of traders
    have no weak point.
  - What-if: fixed 1% risk lowers the max drawdown for 69.3% of traders; both rules improve net
    P&L for about half.
  - Weak points take 0.35 s on 878 trades.
  - Details: [weak_points.md](weak_points.md).

**E5d-model-explanations-v1 (2026-12-24, step E5d).**
- **Governs:** only which Layer B feature groups become model-explanation weak points (E5c A7).
  Everything else of E5c stays; the contributions gain a `delta` field.
- **Disclosure:** E5c showed model explanations filling the list (89.5% of validation traders;
  only 23.3% of conservative traders with no weak point). This was seen.
- **Justification:** earlier definitions, not a target share:
  - the descriptive list of `features.md` (14 Layer B groups excluded);
  - E5 A7's 5-point rule for Layer A weak points, applied on the Score_B scale.
- **Sign of delta:** the brief's formula had the sign reversed (it would be negative for every
  c < 0). The file uses the gain the brief describes and says so.
- **No alternative threshold tried.**
- **Frozen before:** the new rule was computed on data. The E5c reference snapshot of the
  unchanged outputs (`tests/trader/e5d_reference.json`, from 9457ca7) is committed with it.
- **Result (2026-12-24):**
  - Traders with a model-explanation weak point: 48.9% (E5c: 89.5%).
  - Traders with no weak point at all: 30.0% (E5c: 6.7%); conservative 73.3% (E5c: 23.3%).
  - Model items: 1,659 (E5c: 5,011); the money weak points are unchanged (779).
  - Planted tables are identical to E5c.
  - Weak points take 0.34 s on 878 trades.
  - Details: [weak_points.md](weak_points.md).

**E8a-final-test-v1 (2026-12-24, step E8a).**
- **Governs:** the one opening of the test split (dataset `e3a3-b39bbd64962b`, 2024-07-01 to
  2025-06-30) with the frozen artifacts of [freeze_E8.md](freeze_E8.md) (manifest
  `c032904abece2e94ca3dfc5a4e6890333514bbaadc680da863ca078eb488f990`, code `6e7f8b8`). Also the
  no-price check on validation and test, the real trader's v3 report with an independent
  verification, the revenge persona (R1-R3) and the disciplined persona's expectations (D1-D3).
- **Price export:** re-pinned before the freeze (step E8a, part A; see
  [data_sources.md](data_sources.md)).
- **Revenge persona file:** `<demo-persona-file>.html.html`. The brief named
  `<demo-persona-file>.html`; the folder holds the file with a double extension, and the user
  chose to use it.
- **Disclosed before the freeze:** PART 0's parse check of that file (parser and History
  conversion only, no scoring): 40 closed trades, 1 trading day, balance reconstruction ok.
- **Labels:** validation numbers are labelled as seen during development. Layer B's validation
  calibration is in-sample for the E4c offset.
- **Test split opened:** 2026-12-24 11:28:05 UTC, once, at commit `b005d45`. The E8 tool
  (`tools/trader_synth/e8.py`, SHA-256
  `fa5d9850f43f557b2d87d36fa9e6a02238b60879313ce57534d45c1fa6a20ac3`) was not committed yet; it
  is committed unchanged in the step's third commit. The private opening log has one entry.
- **Run:** a first start was stopped while it was still on validation, before the test split was
  opened, to add the label columns the figures need. No metric was looked at. No failure was fixed
  after the opening.
- **Added before the run:** one rate that is not pre-registered (style change on pure traders with
  60+ trades, for comparison with E4e). It is labelled as such.
- **Results:** [final_test.md](final_test.md).
  - The real-trader and revenge-persona results are kept private.
  - The revenge persona's verification failed one check as written (share of start against a
    1e-6 tolerance; the report rounds the share to 4 decimals). Nothing was changed.

**E8a2-price-guard-v1 (2026-12-24, step E8a2, after the test).**
- **Why:** E8a showed that without prices Layer B still ranks traders (test AUC 0.862) but its
  probabilities are far too high (mean 0.842 predicted against 0.551 observed), while the
  classifier holds (macro F1 0.921). A deployment without the price file would publish wrong
  outcome and final scores.
- **Governs:** a guard in the served report. With 10+ trades and price coverage below 0.90, or no
  price source, the outcome score, final score, band, grade, confidence and model-explanation
  weak points are withheld (reason `prices_unavailable`, with the coverage). Nothing else changes.
- **Coverage before the guard (PART 0.2):** 1.0 for every trader of the training (8,517) and
  validation (1,818) splits and for the real trader and the revenge persona. The guard withholds
  0% of validation traders.
- **Frozen before:** the guard was written. No model or rule changes. The test split is not
  opened again.

- **Run notes (part B):** the guard is in `app/trader/price_guard.py`; the engine is
  `trader-eval/0.6.3`. With prices, the reports are identical to E8a apart from
  `engine.version`: 40 fixed synthetic validation histories (yes), the real trader (yes) and the
  revenge persona (yes). With the price source removed, all 40 synthetic histories withheld the
  outcome and final scores. New freeze manifest `47c3b23e…`, in
  [freeze_E8.md](freeze_E8.md), "After the test". The opening log still has one entry.

**E6-narrative-v1 (2026-12-24, step E6, after the test).**
- **Governs:** the narrative of the v3 report (decision 79, guide section 10). It covers:
  - the facts payload built from the report;
  - the structure (summary, strengths, three weaknesses, three actions);
  - the wording rules, and the advice text for every advice key in English and Arabic;
  - the number check with one regeneration and the template fallback;
  - the language-model settings (temperature 0, 10 s a call, 2 calls, 20 s in total) and the
    prompt.
- **Frozen before:** any language-model call. `GEMINI_API_KEY` is not set on this machine, so
  only the template runs here.
- **Changes nothing else:** no score, type, band, grade, weak point, what-if or guard output.
  The test split is not opened.

- **Run notes (part B):**
  - **Code:** `app/trader/narrative/`, engine `trader-eval/0.7`.
  - **Equality with E8a2:** identical in all four groups (40 synthetic validation histories with
    prices, the same 40 without prices, the real trader, the revenge persona). For the last two
    the narrative was a stub, by B5.
  - **Offline template evaluation:** 200 validation traders, seed 60006, with and without
    prices, English and Arabic. All 800 texts pass the number check, and every A2 and A3 rule
    is reached.
  - **Live evaluation:** skipped, because `GEMINI_API_KEY` is not set.
  - **Timing on 878 trades:** 4.56 s with the template, and 24.37 s when a mocked model times
    out twice.
  - **Freeze:** narrative manifest `80731315…` in [freeze_E8.md](freeze_E8.md). The opening log
    still has one entry.

**E6b-narrative-v1.1 (2026-12-24, step E6b, after the test).**
- **Why:** the first two test calls with `gemini-3.6-flash` timed out at the 10 s limit (504
  `DEADLINE_EXCEEDED`). One diagnostic call with a 60 s limit answered in 11.8 s and passed the
  number check.
- **Reason for the new limits:** the route budget is 60 s and the 878-trade analysis takes about
  20 s, so a 30 s total for the language model keeps the worst case near 50 s.
- **Change** (only `[llm]` of `narrative_v1.toml`, and `id` to `narrative_v1.1`):

  | Setting | v1 | v1.1 |
  |---|---|---|
  | Per call | 10 s | 20 s |
  | Language-model budget a request | 20 s | 30 s |
  | The regeneration only with this much of the budget left | (any) | 10 s |
  | No call when less than this is left of the report's time budget | 25 s | 30 s |

  The last row keeps the 30 s total inside the route's 60 s budget.
- **Code:** `app/trader/narrative/__init__.py` skips the regeneration with under 10 s left. The
  first reason then stands as the fallback reason.
- **Unchanged:** wording, rules, template and number check.
- **Order:** registered before the live evaluation. Frozen hashes: [freeze_E8.md](freeze_E8.md),
  narrative section.
- **Run notes (E6b):**
  - **Equality with E8a2 after the amendment:** identical in all four groups.
  - **Worst case on 878 trades, mocked models:** 34.1 s.
  - **Live evaluation:** `gemini-3.6-flash`, 50 validation traders (seed 60006), English and
    Arabic, 187 calls. The quota ran out after 13 calls: 174 rate-limit errors (429
    `RESOURCE_EXHAUSTED`). Of the 13 calls that reached the model, 6 answered in time and passed
    the check, and 7 timed out. Template share: 92% in English, 96% in Arabic. Results:
    [narrative.md](narrative.md), "Live evaluation".
  - **Opening log:** still one entry.
  - **Answered calls, separate from the quota failures:**
    - English: the model returned 4 texts; all 4 passed the number check at the first attempt.
    - Arabic: it returned 3 texts; all 3 passed at the first attempt, but one came at 20.4 s,
      after the limit, so it was not used.
    - No text was rejected, so no regeneration was needed.
    - Latency median / 95th pct: English 14.7 / 17.8 s, Arabic 18.0 / 20.2 s.
  - **Limit:**
    - The free key's daily quota stopped the pre-registered 50-trader run after 13 of 187 calls,
      so the live pass rate is not established.
    - The template, which passed 800 of 800, carried the rest.
    - Future work: a full live evaluation with a production key and a larger quota.

