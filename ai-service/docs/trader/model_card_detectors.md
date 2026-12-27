# Model card: behaviour detectors (score_v3, `trader-eval/0.4`)

The seven behaviour detectors of the Trader Report Scoring Engine (guide Section 5, decision 71).
They are deterministic rules, not trained models: their thresholds were chosen in step E3b on
synthetic TRAINING data only, by a rule pre-registered before any detector ran on the dataset.

- **Configuration:** `app/trader/config/score_v3.toml`, SHA-256
  `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e` (unchanged since E3b).
- **Definitions:** docs/trader/features.md, "Detectors".
- **Calibration:** pre-registration E3b-detectors-v1 (registry.md); results in generator.md,
  "Detector calibration (step E3b results)"; figures in `docs/trader/figures/E3b/`.
- **Data:** dataset e3a3-b39bbd64962b (generator v1.3).
  - Training: 8,624 traders, used to choose.
  - Validation: 1,844 traders, evaluated once after score_v3 was hashed.
  - Pure and blended traders are both included.
  - A detector that does not run counts as not flagged.
- **Ground truth:** the generator's own per-trader behaviour parameters (generator.md, "Detector
  ground truth (step E3b)"), not the archetype names.

## Detector validation status

The status says how far the synthetic check supports each detector. It was written in step E3c and
changes no value, threshold, cap or weight. The criteria:

| Status | Criterion |
| --- | --- |
| validated | false-positive rate <= 0.05 on training and on validation, and F1 >= 0.5 on both |
| validated with caveat | the false-positive rate is within target on training, but recall is low (F1 < 0.5) or the validation false-positive rate is above 0.05; the caveat is named |
| experimental | no matching ground truth in the generator, so the detector cannot be validated against it; reported as information only |

P / R / F1 / FPR = precision, recall, F1 and false-positive rate. Every detector's flag, strength,
episodes and trade ids appear in the report's `detectors` section.

| Detector | Status | Training P / R / F1 / FPR | Validation P / R / F1 / FPR | Used for |
| --- | --- | --- | --- | --- |
| revenge | validated with caveat: low recall | 0.591 / 0.268 / 0.369 / 0.049 | 0.632 / 0.289 / 0.396 / 0.043 | flag in the report |
| martingale | validated with caveat: low recall (0.31) | 0.474 / 0.305 / 0.372 / 0.047 | 0.454 / 0.274 / 0.341 / 0.048 | flag in the report; **Layer A cap 40** when flagged |
| grid | validated | 0.750 / 0.456 / 0.567 / 0.042 | 0.762 / 0.455 / 0.570 / 0.039 | flag in the report |
| overtrading | validated with caveat: validation false-positive rate above target | 0.451 / 0.182 / 0.259 / 0.049 | 0.346 / 0.162 / 0.220 / **0.069** | flag in the report (no cap depends on it) |
| tilt | **experimental: not validated against the generator** | 0.190 / 0.027 / 0.047 / 0.038 | 0.267 / 0.045 / 0.076 / 0.039 | flag in the report, as experimental information (no cap, no weight) |
| no_stop | validated | 0.901 / 0.566 / 0.695 / 0.028 | 0.920 / 0.577 / 0.709 / 0.023 | flag in the report |
| stop_moved_away | validated with caveat: low recall | 0.835 / 0.170 / 0.283 / 0.027 | 0.795 / 0.173 / 0.284 / 0.035 | flag in the report |

Notes on the "Used for" column:
- **Layer A:** only the martingale flag enters it, through the cap of 40. The no-stop cap of 50
  uses the feature `no_sl_rate` (above 0.5), not the no_stop detector.
- **Model input:** no model has been trained yet. Whether detector outputs become model inputs is
  decided in step E4, not here.

## Caveats per detector

**Tilt: not validated against the generator.**
- **Mismatch:** the detector follows the guide: a burst of trades after a daily loss. The generator
  models tilt as a larger risk after losses. There is no matching ground truth, and training F1 is
  0.05.
- **Use:** the detector is reported as experimental information. It has no cap and no weight, and
  nothing about it was changed.
- **Where the behaviour is measured:** a risk increase after losses is measured by the scored
  features `size_after_loss` (volume after a loss against after a win) and `tilt_score` (activity
  and size after a run of 3 losses).

**Overtrading: validation false-positive rate above target (0.069 against 0.05).**
- **What it measures:** bursts against the trader's own usual rate (a 2-hour window with more than
  8 × the trader's median entries per active 2-hour block).
- **What it does not measure:** a constantly high frequency. That is described by
  `trades_per_day_mean` and `trades_per_day_max`, and scored for its variability by
  `trades_per_day_cv`.
- **Not re-tuned:** choosing a new value because of the validation result would be selection on
  validation. No cap depends on this detector.

**Martingale: recall 0.31.** Every martingale-archetype trader multiplies the volume by 1.5-2.0
after each loss, but the detector finds only about a third. The reasons found in E3b:
- the 0.01-lot step flattens chains at small volumes: from 0.01 lot, a 1.5× chain (0.015, 0.0225,
  0.034) is traded as about 0.01-0.02, 0.02, 0.03, so some steps are not even 1.5×;
- percent sizing shrinks the base lot as the balance falls;
- the chosen m = 2.0 needs a multiplier near the top of the generator's range.

The grid detector flags 78.0% of pure martingale traders on training, because the generator's
martingale archetype also averages down without stops. Its precision is 0.47 on training and 0.45
on validation.

**Revenge and stop moved away: low recall.** Both keep the false-positive rate under 5% at the cost
of recall (0.27 and 0.17 on training).
- Revenge: the generator's re-entry gaps go up to 15-60 minutes, and the detector waits only 5.
- Stop moved away: the generator moves a stop only when the price first touches it, so many traders
  with the parameter rarely show it.

## Robustness on human-like traders (step E4d)

On the robustness set ([robustness.md](robustness.md)), non-drift traders with 10+ trades, truth
from the drawn parameters (tilt also counts H2 bursts):

| Detector | Recall clean / heavy | FPR clean / heavy |
| --- | --- | --- |
| grid | 0.45 / 0.46 | 0.021 / 0.071 |
| martingale | 0.30 / 0.76 | 0.041 / 0.313 |
| no_stop | 0.68 / 0.81 | 0.003 / 0.006 |
| overtrading | 0.16 / 0.25 | 0.024 / 0.256 |
| revenge | 0.28 / 0.27 | 0.029 / 0.118 |
| stop_moved_away | 0.25 / 0.27 | 0.015 / 0.026 |
| tilt | 0.02 / 0.13 | 0.017 / 0.000 |

Tilt bursts (several trades within an hour at 1.5-3x size after a losing streak) set off the
martingale and overtrading detectors: their false-positive rates against the parameter truth rise
to 25-31% at heavy. The behaviour is real in the history, so these flags describe it; the parameter
truth does not count it. The tilt detector catches 14-18% of the burst traders. No status changes:
E4d is evaluation only.

## Test split (step E8a, opened once)

Every trader of the test split (1,844) against the generator's ground truth. Validation was seen during
development. Details: [final_test.md](final_test.md).

| Detector | Validation P / R / FPR | Test P / R / FPR |
|---|---|---|
| revenge | 0.63 / 0.29 / 0.043 | 0.58 / 0.25 / 0.049 |
| martingale | 0.45 / 0.27 / 0.048 | 0.42 / 0.22 / 0.043 |
| grid | 0.76 / 0.46 / 0.039 | 0.73 / 0.37 / 0.039 |
| overtrading | 0.35 / 0.16 / 0.069 | 0.42 / 0.18 / 0.054 |
| tilt | 0.27 / 0.04 / 0.039 | 0.15 / 0.01 / 0.024 |
| no_stop | 0.92 / 0.58 / 0.023 | 0.92 / 0.57 / 0.023 |
| stop_moved_away | 0.80 / 0.17 / 0.035 | 0.81 / 0.16 / 0.030 |

- **False-positive rate:** at or below 5% for every detector except overtrading (5.4%).
- **Recall:** low, as before. Tilt in particular is almost never flagged.

## Layer A note

Overtraders score close to aggressive traders: median Layer A 68.2 against 69.2 (pure training).
Their losses from costs appear only in the performance axis, which has a weight of 15%. Layer B,
trained on outcomes, is the part designed to capture this. The anchors were fixed before any result
and are not changed.

## Limitation

The detectors are calibrated against our own generator's definitions of each behaviour. Their
real-world validity is checked later, on the demo persona accounts. No real trader or demo report
was used to calibrate or to judge them.
