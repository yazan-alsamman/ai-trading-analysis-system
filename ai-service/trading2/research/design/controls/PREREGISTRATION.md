# Pre-registration: does a structured generator + ML filter beat the same filter on random times?

- Version: 1.0, written 2026-12-06, BEFORE any structured-candidate or filter result exists.
- Owner of this file: controls component (`research/design/controls/`).
- Freeze rule: this file is hashed (SHA-256) and the hash is written into `research/design/controls/out/prereg_hash.txt`
  before the first arm is run. Any later change is a new version with a dated changelog entry at the bottom.
  Results produced under an older version are reported under that version.
- HOLDOUT (>= 2025-07-01) is not loaded by anything in this design until step 9 below.

## 1. The claim being tested

User hypothesis (H-user): "A generator that emits many structured candidates per day, even with a weak
edge, gives the ML filter a base from which it can pick ~5-6 high-confidence trades/day with positive net
expectancy; the edge comes from HOW the filter selects (it learns when conditions suit the setup)."

Competing explanation (H-alt): the filter only re-does direction / regime prediction from context
features (already measured: AUC ~0.53, economically negative, `research/ML_FINDINGS.md`). If H-alt is
true, the same filter applied to candidates at random times with identical geometry will do as well.

## 2. Fixed definitions

| Item | Definition |
|---|---|
| Candidate | shared interface row: `event_id, t, pos, setup, side, entry_kind, entry_price, sl, tp, max_bars, atr_ref, ev_*` |
| Label | shared labeler, first touch on M1, bid/ask, stop wins inside one bar, all costs (recorded Raw spread + 2 pts + $7/lot RT). `r` = net R. `win` = `r > 0` (SPEC section 12 "net win") |
| Day | server calendar date of the decision bar `t` |
| Feature sets | `C` context (computed from bars at `t` only, no setup knowledge), `G` generic geometry (`side`, `entry_kind`, `setup` id, `sl_off`, `tp_off`, `entry_off`, `max_bars`, `cost_r` = cost / R_px), `E` event-specific `ev_*` |
| Filter pipeline | ONE function shared by all arms (owned by the filter component): same model class, same fixed hyper-parameters, same folds, same purge/embargo, same calibration, same threshold rule. Only the input table changes between arms |
| DEV-OOS | walk-forward on DEV: test folds = calendar years 2018..2023, training = everything before the fold (expanding), purge of training events whose label window reaches the fold start, plus 1 trading day embargo |
| Coverage | 5.5 selected trades per day on average |
| Fixed-coverage selection (comparison metric) | inside each test fold, the top `round(5.5 x days)` candidates by `p_win` (`stats.fixed_coverage`). Uses the score distribution only, never labels. Used for every ARM COMPARISON |
| Tradable selection (economic metric) | threshold fixed on the last 20% (time-ordered) of each training window so that it yields 5.5/day there; applied unchanged to the test fold |
| Resampling | stationary bootstrap over days (Politis & Romano 1994), mean block 5 days, 5000 resamples, seed 20261206; all arms resampled on the SAME day indices (paired) |

## 3. Arms

| ID | Candidates | Features | Replicates / seeds |
|---|---|---|---|
| A | structured | C+G+E | 1 |
| A0 | structured, no filter (all candidates) | - | 1 |
| A_CG | structured | C+G | 1 |
| A_EG | structured | E+G | 1 |
| A_-s | structured minus setup family s (one at a time) | C+G+E | 1 per family |
| B | matched random (`matched_random.matched_random`, strata = year-month x weekday x server hour x minute%5, side/kind/setup/geometry copied) | C+G | 10, seeds 9101..9110 |
| B_day | day-matched random (strata = date x hour x minute%5) | C+G | 5, seeds 9201..9205 |
| B_far | as B with `exclude_near = 15` bars | C+G | 3, seeds 9301..9303 |
| D | A with labels permuted inside each training window (test labels true) | C+G+E | 10, seeds 9401..9410 |
| E_k | A events shifted by k M1 bars, k in {-30, -10, +3, +10, +30, +60} | C+G | 1 per k |
| F | A events with side flipped, mirrored geometry | C+G+E | 1 |

## 4. Hypotheses, metrics, thresholds (all on DEV-OOS unless stated)

SESOI (smallest effect size of interest): **+0.05 R per selected trade** and **+3 percentage points of win rate**.
Rationale: at 5.5 trades/day, 0.05 R is ~0.27 R/day; below this the difference is inside the cost-model
uncertainty (2 pts safety ~ 0.02-0.05 R on 1xATR(M15) stops) and cannot carry the SPEC +0.10 R bar.

### Confirmatory (alpha = 0.05 one-sided, tested in this order; gatekeeping: stop at the first failure)

**H1 (decisive: structure matters).**
`Delta1 = E[r | selected, A] - mean_r E[r | selected, B_r]` at fixed coverage.
PASS if all: Delta1 >= +0.05 R; day-block bootstrap p < 0.05 (`stats.boot_diff`); paired sign-flip p < 0.05
(`stats.signflip_test`); Delta1 > 0 in at least 4 of the 6 test years.
REFUTED if the 90% bootstrap CI upper bound of Delta1 < +0.05 R (equivalence-style: an economically
useful structure effect is excluded; Lakens 2017).
INCONCLUSIVE otherwise.

**H2 (economic viability, SPEC section 12).** Tradable selection of arm A.
DEV-OOS: mean r >= +0.05 R with bootstrap 95% lower bound > 0, PF >= 1.15, >= 200 trades.
VAL (one run per finalist, model trained on all DEV): mean r >= +0.10 R, PF >= 1.3, >= 200 trades.

**H3 (the filter adds value beyond the generator).**
`lift = E[r | selected, A] - E[r | all, A0]` > 0 with bootstrap p < 0.05, AND lift greater than the
largest lift among the 10 D (shuffled-label) replicates.

### Secondary (reported with Benjamini-Hochberg q = 0.10 across this list; no pass/fail on them alone)

S1 win-rate difference A - B at fixed coverage (SESOI +3 pp).
S2 AUC(A) - mean AUC(B) on all OOS candidates, day-block CI.
S3 timing-only effect: A_CG - B (same features both sides).
S4 event-feature effect: A - A_CG.
S5 time profile: E[r|sel, E_k] for each k vs A_CG (does the exact moment matter?).
S6 direction: A - F (does the generator's side carry information?).
S7 family ablations: A - A_-s for each family s (which family carries the result).
S8 robustness: H1 with B_day and B_far instead of B; H1 at coverage 3/day and 8/day.
S9 grades: mean r of grade A > B > C (thirds of selected p_win); if not monotone with A - C >= 0.05 R
(p < 0.10), grade multipliers stay 1 (SPEC section 8).
S10 gross (zero-cost) version of H1 (does the difference come from cost per R?).

## 5. Multiple-testing and trial budget

- Every evaluated configuration (generator version x feature set x model config x coverage) is appended to
  `research/design/controls/out/trials.csv` with its daily-R series (system arm and its own matched B arm).
  Nothing is evaluated on DEV-OOS without a registry row, including failed and aborted runs.
- **Budget: at most 15 configurations** may be evaluated for H1 on DEV-OOS. Derivation (DESIGN.md
  section 3, `power_proxy.py`): proxy SE(Delta) on DEV-OOS = 0.0137-0.0148 R; planning value with a
  x1.25 safety factor for overlapping candidates = 0.0185 R; with that SE the probability that the best of
  K independent null configurations shows Delta >= 0.05 R stays <= 5% up to K = 14.9.
  After the first real run, SE(Delta) is re-measured on the real arms; if it is larger than 0.0185 R the
  budget becomes floor(`stats.max_configs(SE_real, 0.05)`), minimum 5. It never grows above 15.
- The configuration carried to VAL must pass H1 AND Hansen's SPA test (`stats.spa_test`, consistent p < 0.05)
  computed over ALL registered configurations, with d_kt = daily R(system_k) - daily R(B_k).
  White's Reality Check p is reported alongside.
- Its daily R series must have Deflated Sharpe Ratio > 0.95 with N = number of registry rows
  (Bailey & Lopez de Prado 2014).
- At most 3 finalists go to VAL. If VAL is used to choose among them, N = 3 enters the VAL DSR.

## 6. Sequence

1. Freeze this file (hash).
2. Generator + shared labeler + shared feature builder deliver tables for DEV only.
3. Matching diagnostics (section 7) must pass before any filter is trained.
4. Run all arms on DEV-OOS in one batch (same code version, recorded git-less hash of the scripts).
5. Evaluate H1 -> H2 (DEV part) -> H3, then secondary.
6. Decision per section 8.
7. VAL: finalists only, one run each, A and B (10 reps) arms. VAL has ~375 days: the MDE of Delta there is
   ~0.07 R (80% power), so VAL cannot re-confirm a 0.05 R Delta. VAL criteria: H2 VAL thresholds (SPEC) AND
   Delta1 point estimate > 0.
8. Freeze the final configuration (code hash + parameters) in this file's changelog.
9. HOLDOUT: one run of A and B (10 reps), model trained on DEV+VAL. PASS = mean r >= +0.05 R with 90% lower
   bound > 0 AND Delta1 > 0. No change of any kind after this run.

## 7. Matching / leakage diagnostics (must pass before step 4)

- Per stratum counts of B equal those of A (exact) for >= 95% of events at match level 0.
- |SMD| < 0.05 between A and every B replicate for: hour, weekday, month, side, sl_off, tp_off, entry_off,
  max_bars, setup shares (`matched_random.balance_report`).
- Eligibility: share of A events that fail `eligible_mask` must be 0 (or the generator's own mask is used
  for B).
- Truncation leakage test on every `ev_*` and `C` feature (cut the bars at t, recompute, values unchanged).
- A0 gross (zero-cost) mean r > +0.15 R on DEV, or E_{-k} (earlier) beating A, is treated as a leakage
  alarm and investigated before any result is reported.

## 8. Decision rules (what would make us abandon the hypothesis)

| Outcome on DEV-OOS | Decision |
|---|---|
| H1 PASS, H2 PASS, H3 PASS, SPA PASS | carry to VAL |
| H1 PASS, H2 FAIL | structure helps but is not tradable: allowed to continue only inside the remaining budget |
| H1 REFUTED | H-user rejected for these generators: the filter is regime/direction prediction. Stop meta-labeling on them; next step needs new information (other markets), not more configurations |
| H1 INCONCLUSIVE | no claim. Not allowed: changing the metric or the arms to rescue it |
| Budget (15) used without an H1 + SPA pass | abandon H-user on this data |
| VAL fails H2 for all finalists | abandon; HOLDOUT stays closed |
| HOLDOUT fails | abandon the final configuration; no re-tuning on HOLDOUT |

## 9. Planning numbers used above (from `power_proxy.py`, DEV only, random M5 entries)

| Quantity | Value |
|---|---|
| per-trade SD of net r (1xATR(M15) stop, TP = 1xSL, 180 min) | 0.90 R |
| intra-day correlation of r (all entries) | 0.014 |
| SE of a 5.5/day arm mean, DEV-OOS 1540 days (day-block / stationary block 5) | 0.0101-0.0107 / 0.0115-0.0123 R |
| SE(Delta) between two such arms, DEV-OOS | 0.0137 (dispersed) - 0.0148 (clustered) R |
| MDE of Delta (alpha 0.05 one-sided, power 0.8): DEV-OOS / VAL / HOLDOUT | 0.034-0.037 / 0.069-0.075 / 0.072-0.078 R |
| MDE of win-rate difference, DEV-OOS / VAL | 1.8-2.0 / 3.7-4.0 pp |
| Days needed for Delta = 0.05 R / +3 pp | 650-840 / 520-680 |

## 10. Changelog

- 1.0 (2026-12-06): initial version.
