# Robustness on human-like synthetic traders (step E4d)

Preregistration: `tools/trader_synth/config/preregistration_E4d.toml` (E4d-robustness-v1, SHA-256
`2d1c6c89...e77b`, frozen before any trader was generated). Code: `tools/trader_synth/human.py` (the
human layer h), `tools/trader_synth/robustness.py` (generation and evaluation),
`tools/trader_synth/e4d_figures.py` (metrics). Notebook: `tools/trader_synth/notebooks/06_robustness.ipynb`.
Figures: `docs/trader/figures/E4d/`. Manifest with the seed list:
`docs/trader/datasets/e4d-4df167cf6716/manifest.json`.

**Evaluation only.** No model, threshold, cap, calibration or offset was fitted or changed, whatever
the results. Frozen artifacts, hash-checked by tests: score_v3, the detectors, the E4a classifier with
the 0.005 floor, Layer B v1.1 with the E4c offset, the E4c band rule. The test split is not read.

## Why

Generator v1.3 traders follow their archetype's parameters with a regularity no person has. A real
trader drifts between styles, tilts after losses, forgets or moves a stop, skips days, types round or
wrong lot sizes, and a careful trader sometimes breaks their own rules. E4d asks how the frozen models
behave when those imperfections are added, and whether they fail gracefully (more "unclear", wider
bands) rather than confidently wrong.

## What was perturbed

The human layer h (`generator.md`, section "The human layer h") adds six behaviours from its own
random stream; the trader's own v1.3 decisions are unchanged until h first intervenes (tested). Each
of the 480 base traders (8 archetypes x 60, seed 74401, validation price window 2023-01-01 to
2024-06-30, strata as the E3a3 validation split) was simulated four times on the same seed: clean
(h off), light, medium, heavy. Pairs are therefore twins: any difference comes from h.

Realised (all traders, history trades):

| | clean | light | medium | heavy |
| --- | --- | --- | --- | --- |
| Variants / classifiable (10+ trades) | 480 / 475 | 480 / 472 | 480 / 475 | 480 / 472 |
| Drift traders (switched in the history) / drawn | 0 | 0 | 110 / 124 | 219 / 244 |
| History trades | 45,961 | 44,994 | 43,825 | 43,394 |
| Trades touched by H3, H4 or H5 | 0 | 3.2% | 9.5% | 18.0% |
| Trades touched by any h code | 0 | 12.2% | 24.8% | 36.4% |
| H2 burst trades | 0 | 8.1% | 14.6% | 19.3% |
| Traders with an H2 burst in the history | 0 | 281 | 370 | 415 |
| Share with a good future outcome | 41.9% | 33.3% | 29.0% | 24.4% |

The guide in the preregistration (5% / 15% / 30% of trades touched) sits between the two touched
rows: per-trade codes alone fall below it, all codes (with the H2 bursts, which depend on losing
streaks and so are not a fixed share) lie a little above it. Drift switches: medium 57 by drawdown,
53 at the drawn point; heavy 116 and 103. The outcome share falls with severity because the human
behaviours mostly cost money (bursts at 1.5-3x size, missing stops, fat fingers).

## Results

### Classifier (non-drift traders unless stated; `classifier_vs_severity`, `confusion_by_severity`)

| | clean | light | medium | heavy |
| --- | --- | --- | --- | --- |
| Non-drift traders | 475 | 472 | 365 | 255 |
| Macro F1 (top class) | 0.947 | 0.934 | 0.908 | 0.876 |
| Accuracy of confident predictions | 0.952 (461) | 0.951 (451) | 0.929 (336) | 0.905 (231) |
| Unclear rate, all classifiable | 2.9% | 4.5% | 10.1% | 17.0% |
| of which low probability / OOD only | 1.5% / 1.5% | 2.3% / 2.1% | 6.3% / 3.8% | 14.4% / 2.7% |
| Unclear rate, non-drift | 2.9% | 4.5% | 8.0% | 9.4% |

The errors are where they were in E4a: novice is the weakest class (row share 0.83 clean, 0.68
heavy; it leaks into gambler and revenge), and at heavy the disciplined row falls to 0.70 (to
conservative and aggressive: H2 bursts and H6 rule breaks make a disciplined trader look less
disciplined). Martingale and aggressive stay at 0.96-1.00.

### Drift traders (`drift_traders`)

| | medium (110) | heavy (217 classifiable) |
| --- | --- | --- |
| Top two contain both archetypes | 29.1% | 33.6% |
| Top one is the later archetype | 33.6% | 31.8% |
| Top one is the first archetype | 49.1% | 43.3% |
| Unclear | 17.3% | 25.8% |

The classifier was trained on single-style traders (and blends mixed throughout, not switched), so a
switched history usually reads as one archetype, most often the first. It names both in its top two
for only about a third. Drift traders are more often unclear than others (17-26% against 8-9%).

### Layer B (`layer_b_by_severity`; all classifiable traders, drift included)

| | clean | light | medium | heavy |
| --- | --- | --- | --- | --- |
| AUC | 0.931 | 0.889 | 0.853 | 0.837 |
| Brier | 0.106 | 0.142 | 0.158 | 0.154 |
| Log loss | 0.342 | 0.445 | 0.499 | 0.495 |
| Mean predicted P(good) | 0.466 | 0.427 | 0.375 | 0.317 |
| Observed share good | 0.423 | 0.339 | 0.293 | 0.248 |

Ranking stays good; Layer B over-predicts by 4 points clean and by 7-9 points with h. It follows the
fall in outcomes, but only part of it.

### Final score (`final_score_shift`; paired, perturbed minus clean twin, points)

| | pairs | mean | p10 | p25 | median | p75 | p90 | share lower |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| light | 472 | -4.9 | -22.3 | -9.1 | -1.2 | +1.1 | +5.8 | 58% |
| medium | 474 | -9.9 | -32.8 | -19.9 | -6.0 | +0.1 | +5.0 | 73% |
| heavy | 471 | -14.6 | -42.3 | -25.9 | -11.2 | -1.3 | +4.5 | 79% |

By archetype (mean, heavy): disciplined -28.5, conservative -23.1, aggressive -22.8, revenge -16.3,
overtrader -11.4, martingale -6.9, novice -4.0, gambler -2.5. The score falls most for the careful
types, which have most to lose; the reckless types were already scored low. Median band width
(E4c rule) grows from 19.1 (clean) to 22.5 / 25.8 / 26.7 points; null bands 7.6% / 8.1% / 10.7% /
9.5%.

### Detectors (`detectors_by_severity`; non-drift traders with 10+ trades)

| Recall | clean | light | medium | heavy | | FPR | clean | light | medium | heavy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| grid | 0.45 | 0.46 | 0.48 | 0.46 | | | 0.021 | 0.030 | 0.062 | 0.071 |
| martingale | 0.30 | 0.55 | 0.72 | 0.76 | | | 0.041 | 0.141 | 0.248 | 0.313 |
| no_stop | 0.68 | 0.74 | 0.74 | 0.81 | | | 0.003 | 0.006 | 0.008 | 0.006 |
| overtrading | 0.16 | 0.33 | 0.24 | 0.25 | | | 0.024 | 0.151 | 0.218 | 0.256 |
| revenge | 0.28 | 0.25 | 0.29 | 0.27 | | | 0.029 | 0.043 | 0.034 | 0.118 |
| stop_moved_away | 0.25 | 0.22 | 0.23 | 0.27 | | | 0.015 | 0.029 | 0.041 | 0.026 |
| tilt | 0.02 | 0.14 | 0.16 | 0.13 | | | 0.017 | 0.000 | 0.000 | 0.000 |
| tilt, H2 bursts only | - | 0.18 | 0.17 | 0.14 | | | | | | |

Truth is the E3b rule on each trader's drawn parameters; for tilt it also counts H2 bursts. The
martingale and overtrading detectors gain recall but their false-positive rates rise to 25-31%:
an H2 burst (several trades within an hour at 1.5-3x size after a losing streak) is, to them,
exactly martingale-like and overtrading-like behaviour. That is not wrong as behaviour, but the
truth rule (the trader's parameters) does not count it, so it shows as false positives. Tilt
catches 14-18% of the burst traders. The no-stop detector stays clean.

### Features and out-of-distribution (`feature_shift`, `ood_by_severity`)

Heavy minus clean twin, in clean standard deviations (median / mean): no_sl_rate +0.32 / +0.31,
leverage_used_p95 +0.29 / +0.81, trades_per_day_mean +0.11 / +0.17, martingale_index +0.11 / +0.26;
the others near 0 (planned_rr_median, median_hold_minutes, early_close_rate, exit_efficiency).
OOD rate: 1.5% / 2.1% / 3.8% / 2.8%, almost all martingale (8% clean, 18-23% with h): the
perturbed traders mostly stay inside the training distribution, so the isolation forest is not the
main source of "unclear"; low probability is.

## Pre-registered expectations (descriptive; nothing depends on them)

| | Expectation | Result | Met |
| --- | --- | --- | --- |
| E1 | Light macro F1 drop at most 0.05 vs clean | 0.012 | yes |
| E2 | Medium accuracy of confident predictions at least 0.85 | 0.929 | yes |
| E3 | Unclear rate non-decreasing with severity | 2.9% <= 4.5% <= 10.1% <= 17.0% | yes |
| E4 | Layer B AUC at least 0.80 at medium | 0.853 | yes |

## Run

`python -m tools.trader_synth.robustness generate --processes 12`: 1,920 variants, 178,174 history
trades, 23.8 min wall on 12 processes (4.7 CPU hours; per variant 0.6-0.9 s simulation, 1.0-1.2 s
evaluation, 6.8-7.2 s for the 500-resample band). Timing pilot: 0.25 h projected, under the 3 h
limit, so 60 traders a cell were kept. `check-v13` re-simulated 24 stored E3a3 validation traders
with h off: 32,240 trade fields identical.

## Limits

- h is our own model of human imperfection, written by us; real traders may err in other ways.
  E4d says how the models degrade under these perturbations, not under real people.
- Detector truth comes from the drawn parameters, plus H2 for tilt. Behaviour h creates (bursts that
  look like martingale or overtrading) counts against the detectors as false positives; another
  truth rule would read those rates differently.
- One window (validation, 2023-01 to 2024-06), one seed, 60 traders a cell; differences of a few
  points between severities are within noise for a single archetype.
- Drift is a single switch, so the drift result covers one kind of change; gradual change is untested.
- The outcome labels come from the same simulator, so Layer B's AUC is measured on simulated
  futures.

## Style-change check (step E4e)

Preregistration `tools/trader_synth/config/preregistration_E4e.toml` (E4e-style-change-v1, SHA-256
`3d71a746...934a`), frozen before the check was computed on any data. The E4d drift result above
motivates it; the rule was fixed without trying alternatives. Run time: `app/trader/style_change.py`
(report field `trader_type.style_change`, engine `trader-eval/0.5.2`). Evaluation:
`python -m tools.trader_synth.e4e run` on the stored E4d set (manifest and file hashes checked,
nothing regenerated; all 846 rebuilt histories reproduced the stored classifier features exactly)
and on the validation split. Figures: `docs/trader/figures/E4e/`. Nothing fitted or changed.

**Rule.** With 60 or more closed trades, the frozen classifier runs on the early and the recent half
(equal counts, the middle trade to the recent half). A change is "detected" only when neither half
is unclear, both top probabilities are at least 0.5, the types differ and the pair is not
conservative/disciplined or novice/gambler.

Rates with Wilson 95% intervals (k / n):

| Recall on drift traders, 60+ trades | All drifts | Excluding similar pairs |
| --- | --- | --- |
| medium | 31.6% [21.0, 44.5] (18 / 57) | 34.0% [22.7, 47.4] (18 / 53) |
| heavy | 27.6% [20.0, 36.8] (29 / 105) | 30.2% [21.9, 40.0] (29 / 96) |
| medium + heavy | 29.0% [22.6, 36.4] (47 / 162) | 31.5% [24.6, 39.4] (47 / 149) |
| switch at 0-40% of the history | 19.5% [12.4, 29.4] (16 / 82) | 21.3% [13.6, 31.9] (16 / 75) |
| switch at 40-60% | 44.2% [30.4, 58.9] (19 / 43) | 48.7% [33.9, 63.8] (19 / 39) |
| switch at 60-100% | 32.4% [19.6, 48.5] (12 / 37) | 34.3% [20.8, 50.8] (12 / 35) |

- **Order:** of the 47 detected drift traders, 39 have the first archetype as the early type and the
  later archetype as the recent type: 83.0% [69.9, 91.1].
- **Why the rest are missed** (162 drift traders): detected 47, a half unclear 43, a top below 0.5
  31, the same type in both halves 37, a similar pair 4. Halves split at the middle, so a switch
  far from the middle leaves one half mixed; recall is highest when the switch is near the middle.

| False-positive rate, 60+ trades | Rate |
| --- | --- |
| E4d non-drift, clean | 1.4% [0.5, 3.9] (3 / 220) |
| E4d non-drift, light | 1.4% [0.5, 4.1] (3 / 211) |
| E4d non-drift, medium | 1.3% [0.4, 4.8] (2 / 149) |
| E4d non-drift, heavy | 1.0% [0.2, 5.2] (1 / 104) |
| validation pure | 0.8% [0.3, 2.1] (4 / 492) |
| validation blend (a stable mixture, not a change) | 7.4% [4.8, 11.1] (20 / 272) |

**Expectation** (pre-registered, descriptive): false-positive rate at most 10% on validation pure
traders: 0.8%, **met**.

Assessed shares (60+ trades among those with 10+): E4d non-drift 46.3% / 44.7% / 40.8% / 40.8%
(clean / light / medium / heavy; n 475 / 472 / 365 / 255), drift 51.8% (57 / 110, medium) and
48.4% (105 / 217, heavy); validation pure 41.3% (492 / 1,191), blends 43.4% (272 / 627). The share
follows the strata's history targets (20 / 50 / 100 / 300 trades): only the two longer ones reach 60.

The check is conservative by design: a reported change is rare outside real changes (about 1% on
single-style traders), but it finds about three in ten real switches.

## Layer B gap breakdown (step E4e, report only)

Mean predicted P(good) minus the observed share good, split by the variant's own history end:

| Severity | All | History ends before 2023-10-01 | On or after |
| --- | --- | --- | --- |
| clean (twins) | +0.043 (n 475) | +0.076 (302) | -0.014 (173) |
| light | +0.088 | +0.123 (303) | +0.025 (169) |
| medium | +0.083 | +0.091 (310) | +0.066 (165) |
| heavy | +0.069 | +0.083 (309) | +0.043 (163) |
| added by h (light / medium / heavy) | +0.045 / +0.040 / +0.026 | +0.047 / +0.016 / +0.007 | +0.039 / +0.080 / +0.057 |

- **Clean twins:** after the break Layer B is calibrated (-0.014, where the E4c offset was fitted).
  Before it the single offset over-predicts by 0.076: the known pre-break effect disclosed in E4c.
- **The human layer** adds 0.026-0.045 overall. Before the break it adds little on top of the
  pre-break effect at medium and heavy (0.016, 0.007). After the break it adds 0.039-0.080.
- **Final score:** Score_B enters with weight 0.5, so a gap g moves the mean final score by 50 x g
  points. Clean: +2.2 points (+3.8 before the break, -0.7 after). The human layer adds +2.2 / +2.0 /
  +1.3 points (light / medium / heavy). That is small beside the paired falls of the final score
  above (median -1.2 / -6.0 / -11.2): the score still falls for perturbed traders, a little less
  than the outcomes alone would make it.
