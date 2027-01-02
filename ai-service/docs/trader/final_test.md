# Trader analysis: the final test (step E8a)

Preregistration `E8a-final-test-v1` (`tools/trader_synth/config/preregistration_E8a.toml`,
SHA-256 `c7e5d32eb9ad052c2a5327b9391aa5e90f4ac968a5cd7c5219bf5e68b56d4408`). The frozen artifacts of
[freeze_E8.md](freeze_E8.md) (manifest `c032904a…`, code `6e7f8b8`) were run once on the test split
of dataset `e3a3-b39bbd64962b` (2024-07-01 to 2025-06-30). Validation went through the same code, with
`python -m tools.trader_synth.e8 run`.

- **Test split opened:** 2026-12-24 11:28:05 UTC, at commit `b005d45`, with the E8 tool
  (`tools/trader_synth/e8.py`, SHA-256 `fa5d9850…`, committed unchanged with this file). It was opened
  once; the private opening log has one entry.
- **All numbers:** in [results/E8a_aggregates.json](results/E8a_aggregates.json).
- **Figures:** [figures/E8](figures/README.md#e8), from notebook `09_final_test.ipynb`.

**Labels.**
- **Validation** was seen during development (thresholds, the E4c offset, the E5 decisions).
- **Layer B on validation** is in-sample for the E4c offset, which was fitted on validation after
  the October 2023 break.
- **Test** was opened once with the frozen artifacts; nothing was fitted or changed afterwards.

## Trader-type classifier (traders with 10+ trades)

| Metric | Validation (seen) | Test |
|---|---|---|
| Traders (pure / blend) | 1191 / 627 | 1171 / 629 |
| Macro F1, pure traders | 0.942 | 0.934 |
| Log loss (soft labels, floor 0.005) | 0.715 | 0.714 |
| Blend log loss | 1.603 | 1.582 |
| Blend top-two match | 0.413 | 0.409 |
| Top-label ECE | 0.016 | 0.015 |
| Unclear rate | 4.8% | 4.2% |
| Out of distribution | 1.2% | 1.1% |
| Low probability (< 0.40) | 3.7% | 3.1% |
| Confident accuracy, pure | 95.0% | 94.1% |
| Confident accuracy, blend (either archetype) | 94.0% | 94.8% |

By history length (macro F1, pure traders; log loss in brackets):

| Trades | Validation (seen) | Test |
|---|---|---|
| 10-29 | 0.905 (0.871), n 544 | 0.883 (0.824), n 554 |
| 30-99 | 0.948 (0.673), n 571 | 0.953 (0.668), n 613 |
| 100-299 | 0.964 (0.649), n 447 | 0.927 (0.680), n 444 |
| 300+ | 0.865 (0.596), n 256 | 0.858 (0.618), n 189 |

**Bias checks on the test split** (macro F1, pure traders):
- **Regime:** down/high 0.931, range/high 0.949, up/high 0.932, up/low 0.927.
- **Account size:** < 1,000 0.948, 1,000-4,999 0.922, 5,000-19,999 0.922, >= 20,000 0.951.
- **Sizing:** erratic 0.908, fixed_lot 0.940, percent 0.930.
- **Start year:** every test trader starts in 2024, so the start-year check has one group (2024: 0.934). The test split has no low-volatility down or range regime.

**Reading.** The test split matches validation: macro F1 0.934 (validation 0.942), log loss 0.714 (0.715),
unclear 4.2% (4.8%). Erratic sizing stays the weakest group, as in E4a.

## Layer B v1.1 (outcome model, with the E4c offset)

| Metric | Validation (in-sample for the offset) | Test |
|---|---|---|
| AUC | 0.891 | 0.869 |
| Brier | 0.132 | 0.148 |
| Log loss | 0.413 | 0.455 |
| Mean predicted P(good) | 0.417 | 0.528 |
| Observed share good | 0.397 | 0.551 |

By archetype on the test split (mean predicted / observed / AUC):

| Archetype | Test |
|---|---|
| conservative | 0.740 / 0.715 / 0.781 |
| disciplined | 0.792 / 0.860 / 0.805 |
| aggressive | 0.757 / 0.724 / 0.873 |
| gambler | 0.197 / 0.282 / 0.868 |
| revenge | 0.638 / 0.643 / 0.846 |
| martingale | 0.361 / 0.274 / 0.607 |
| overtrader | 0.548 / 0.805 / 0.860 |
| novice | 0.171 / 0.078 / 0.813 |

By history length on the test split (mean predicted / observed / AUC): 10-29 0.497 / 0.527 / 0.820; 30-99 0.551 / 0.561 / 0.896; 100-299 0.529 / 0.550 / 0.864; 300+ 0.549 / 0.587 / 0.920.

**The honest check of the E4c offset.**
- **Overall:** on the test split (all after the October 2023 break) the mean prediction is 0.528 against 0.551 observed.
  The offset holds within 2.2 points, and the calibration curve follows the diagonal above 0.4.
- **Discrimination:** AUC falls from 0.891 to 0.869.
- **Per archetype:** the largest gaps are overtraders (predicted 0.548, observed 0.805; under-predicted), martingale
  (0.361 vs 0.274; over-predicted) and novices (0.171 vs 0.078). Martingale's AUC is 0.607.

## Detectors (every trader of the split; truth = the generator's drawn parameters)

| Detector | Validation P / R / F1 / FPR | Test P / R / F1 / FPR |
|---|---|---|
| revenge | 0.63 / 0.29 / 0.40 / 0.043 | 0.58 / 0.25 / 0.35 / 0.049 |
| martingale | 0.45 / 0.27 / 0.34 / 0.048 | 0.42 / 0.22 / 0.29 / 0.043 |
| grid | 0.76 / 0.46 / 0.57 / 0.039 | 0.73 / 0.37 / 0.49 / 0.039 |
| overtrading | 0.35 / 0.16 / 0.22 / 0.069 | 0.42 / 0.18 / 0.25 / 0.054 |
| tilt | 0.27 / 0.04 / 0.08 / 0.039 | 0.15 / 0.01 / 0.03 / 0.024 |
| no_stop | 0.92 / 0.58 / 0.71 / 0.023 | 0.92 / 0.57 / 0.71 / 0.023 |
| stop_moved_away | 0.80 / 0.17 / 0.28 / 0.035 | 0.81 / 0.16 / 0.27 / 0.030 |

Every false-positive rate stays at or below the E3b target of 5%, except overtrading (5.4% on test, 6.9% on validation).
Recall is low, as in E3b and E4d: the detectors are conservative flags, not a census.

## Final score and band

| Metric | Validation (seen) | Test |
|---|---|---|
| Mean Score_A | 61.01 | 64.13 |
| Mean Score_B | 41.68 | 52.85 |
| Pearson Score_A vs Score_B | 0.714 | 0.741 |
| Spearman | 0.724 | 0.745 |
| Share with abs(Score_A - Score_B) > 20 | 58.7% | 48.8% |
| Point score inside its band | 98.5% | 98.7% |
| Traders with a band | 1640 of 1818 | 1645 of 1800 |

Final score by archetype, test (mean; grade counts A/B/C/D/E):

| Archetype | Validation mean | Test mean | Test grades A/B/C/D/E |
|---|---|---|---|
| conservative | 72.6 | 75.1 | 132/43/19/13/21 |
| disciplined | 73.6 | 80.1 | 145/47/18/14/5 |
| aggressive | 62.9 | 72.2 | 103/64/33/16/12 |
| gambler | 29.7 | 34.4 | 3/7/25/40/138 |
| revenge | 54.1 | 63.3 | 55/78/35/23/36 |
| martingale | 37.8 | 42.2 | 1/12/55/80/71 |
| overtrader | 47.8 | 64.6 | 47/78/45/42/14 |
| novice | 31.4 | 34.0 | 0/8/33/37/152 |

Band width (median, quartiles) by history length, test: 10-29 29.0 (16.6-39.2); 30-99 19.7 (10.3-30.1); 100-299 19.9 (11.0-28.2); 300+ 16.3 (7.2-26.6) points.
Without a band: fewer than 3 trading days (155 test traders).

## Style change

| Group | Validation (seen) | Test |
|---|---|---|
| Pure traders, 10+ trades (pre-registered) | 0.3% (4/1191; 95% 0.1%-0.9%) | 0.4% (5/1171; 95% 0.2%-1.0%) |
| Blends, 60+ trades (pre-registered) | 7.4% (20/272; 95% 4.8%-11.1%) | 5.5% (15/272; 95% 3.4%-8.9%) |
| Pure traders, 60+ trades (not pre-registered; as E4e) | 0.8% (4/492; 95% 0.3%-2.1%) | 1.1% (5/452; 95% 0.5%-2.6%) |

## Weak points (E5d rules)

| Metric | Validation (seen) | Test |
|---|---|---|
| No weak point | 30.0% | 35.6% |
| A money weak point | 38.1% | 31.7% |
| A model-explanation weak point | 48.9% | 47.2% |

Share with no weak point by archetype (test): conservative 61.0%, disciplined 55.9%, aggressive 52.2%, gambler 16.0%, revenge 30.0%, martingale 4.1%, overtrader 40.3%, novice 22.6%.

Segment funnel, test (validation): 1246 (1274) traders tested, 15,568 (16,485) eligible segments, 7,931 (8,394) below the rest, 1,038 (1,182) significant before BH, 433 (447) after BH, 375 (396) stable and 215 (279) after the -1% rule.

## Without prices (price source removed; price features missing and imputed)

| Metric | Validation with / without prices | Test with / without prices |
|---|---|---|
| Macro F1, pure | 0.942 / 0.915 | 0.934 / 0.921 |
| Classifier log loss | 0.715 / 0.782 | 0.714 / 0.769 |
| Unclear rate | 0.048 / 0.057 | 0.042 / 0.057 |
| Confident accuracy, pure | 0.950 / 0.926 | 0.941 / 0.933 |
| Layer B AUC | 0.891 / 0.887 | 0.869 / 0.862 |
| Layer B Brier | 0.132 / 0.332 | 0.148 / 0.271 |
| Layer B log loss | 0.413 / 1.157 | 0.455 / 0.976 |
| Mean predicted P(good) (observed: val 0.397, test 0.551) | 0.417 / 0.772 | 0.528 / 0.842 |

**Reading.**
- **Classifier without prices:** it keeps most of its accuracy (macro F1 0.921 against 0.934 on test).
- **Layer B without prices:** it still ranks traders (AUC 0.862), but it is badly miscalibrated. Its mean P(good) is
  0.842 against 0.551 observed, and its Brier score nearly doubles.
- **What this means:** without candles, the outcome score (and so the final score) is not reliable as a level. This is
  a limit of the served model, reported here; nothing was changed in E8a. Step E8a2 later added a guard for it,
  after the test: see "After the test" below.

## Real trader and revenge persona

Both ran through the frozen engine (`python -m tools.trader_synth.e8 reports`, decision 84). The real trader's file
went through the portal mapper; the revenge persona used `<demo-persona-file>.html.html`.

- **Where the results are:** their reports, figures and verification tables are only in
  `TRADER_ANALYSIS_PRIVATE_DIR/results/E8a/` and `<private>/figures/E8/`. By the rule of step E8a, no real or
  demo result is committed.
- **Verification, as pre-registered:** money weak points and fired detectors are checked against the parsed rows.
  - Real trader: no money weak point and no detector fired, so there was nothing to check.
  - Revenge persona: 5 of 6 checks passed. The failure is the share-of-start check: the report rounds the share to
    4 decimals, and the pre-registered tolerance (1e-6) is tighter than that rounding. The gap is within the rounding.
    Nothing was changed.
- **Disciplined persona (E8b, 31 December 2026):** run locally in hybrid price mode, its expectations D1-D3 are all met: top type disciplined (0.902), none of martingale, grid or no_stop fired, final score 71.89 (grade B, band 55.5-84.8) above the revenge persona's 39.61. Aggregates only: `docs/trader/results/E8b_aggregates.json`, committee notebook 15.

## Validation reproduced

The recomputed validation numbers match the stored ones:
- **Macro F1:** 0.942, equal to E4a.
- **Log loss:** 0.715 against E4a's 0.752. E4a's figure is from before the E4b floor, and the floored figure is the
  one served.
- **Unclear rate:** 4.8% against 4.7%, again the floor.

## After the test (step E8a2, 2026-12-24)

**This is a change after the test.** Every number above comes from the frozen E8a engine
(`trader-eval/0.6.2`) and stands as it was. The test split was not opened again: the opening log
still has one entry, and the E8 tool now refuses to open it because two frozen files changed.

**Finding.** Without prices, Layer B still ranks traders (test AUC 0.862) but is badly
miscalibrated: mean P(good) 0.842 against 0.551 observed. The classifier holds (macro F1 0.921).
A deployment without the price file would publish wrong outcome and final scores.

**Guard** (preregistration `E8a2-price-guard-v1`, `app/trader/price_guard.py`, engine
`trader-eval/0.6.3`):
- **Price coverage:** the share of a history's closed trades for which the engine computes
  per-trade price facts. It is 0 when there is no price source.
- **When it withholds:** with 10 or more closed trades and coverage below 0.90, or no price
  source. Then the report withholds the outcome score, the final score with its band and grade,
  the confidence, and the model-explanation weak points. Each withheld score carries reason
  `prices_unavailable` and the coverage.
- **What stays:** the rule score, the trader type (with a note that price features were
  unavailable), the detectors, the segment and detector weak points, the Layer A list and the
  what-if list.
- **Short histories:** under 10 trades nothing changes.

**Coverage before the guard** (measured on train and validation only):

| Group | Traders | Median | 1st pct | 5th pct | Below 0.90 |
|---|---|---|---|---|---|
| Training, 10+ trades | 8,517 | 1.0 | 1.0 | 1.0 | 0% |
| Validation, 10+ trades | 1,818 | 1.0 | 1.0 | 1.0 | 0% |
| Real trader, revenge persona | 2 | 1.0 | | | 0% |

Every trader had coverage 1.0 (the minimum too). So the guard withholds 0% of validation
traders. It fires only when the price file is missing or does not cover the history.

**Equality check (with prices).** The full report is identical to E8a apart from
`engine.version` in each of these groups:
- 40 fixed synthetic validation histories: yes;
- the real trader: yes;
- the revenge persona: yes.

The comparison was made in the private folder.

**Guard check (no price source).** The same 40 synthetic histories had their price source
removed:
- all 40 withheld the outcome and final scores, with reason `prices_unavailable`;
- all 40 had band, grade and contributions null, and no model weak point;
- all 40 still had a trader type and a rule total.
