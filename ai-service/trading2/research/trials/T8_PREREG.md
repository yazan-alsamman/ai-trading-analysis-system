# Pre-registration, trial 8: LEVELS breaks selected by a model of expected R with an absolute threshold

- Version 1.0, written 2026-12-07 BEFORE this run (design agreed with the user). Frozen by SHA-256 in
  `research/trials/T8_PREREG.sha256`. Trial 8 of 15.
- Idea (user): instead of "will it win" (r > 0) + top 5%, the model predicts the R of each break trade and we trade every
  break whose predicted R clears a fixed bar, so the number of trades follows the opportunities of the day.
- Known evidence against: TRIAD's Phase 3 tried regression on R for v1.2 (OOS 2019-22 ~0, VALID strong -> rejected).
  New here: clipped label + Huber loss, the 8 level-story features, monthly retraining, absolute threshold.

## 1. Fixed parts (as trials 4/5)
Same filled LEVELS breaks (D:/trading_senior/src/tsr, unchanged), same orders and exits (SL 1.5 x H1 ATR, no TP, 5 min before
USD high news / 16:55 NY), same costs GOLD_FXPRO_RAW, data cut 2026-06-30 21:00 UTC (HOLDOUT not read).
Features: v1.2 event_features + the 8 level-story features of trial 5 (`research/trials/level_story.py`).

## 2. Model
- LightGBM REGRESSION, objective "huber" (alpha = 1.0), other parameters = v1.2 PARAMS (400 trees, lr 0.02, 15 leaves,
  min_child_samples 300, subsample 0.8, colsample 0.7, reg_lambda 10).
- Label = net r of the break trade clipped to [-1.5, +4.0] (the trade itself is booked at its real r).
- Monthly walk-forward: the model for month M is trained on trades that EXITED before the first day of M; scores 2018-01 .. 2026-06.

## 3. Selection and book
- MAIN: trade a break if predicted R >= +0.10. Reported only (not gated): +0.05 and +0.15.
- 1R per trade (no 2R band); max 3 open; same-bar signals highest prediction first.
- Evaluated 2019-01-01 .. 2026-06-30; windows OLD 2019-2023, RECENT 2024-01 .. 2026-06, ALL.

## 4. Pass / fail (MAIN threshold; reference A0 = LEVELS, the trial 4 main book)
- P1 days with >= 1 trade >= 35% of trading days (ALL).
- P2 R per unit risk >= +0.15 on ALL, and > 0 in OLD and in RECENT.
- P3 better than A0 in BOTH OLD and RECENT: total R >= A0's and positive months % >= A0's.
- P4 R per unit risk on ALL > 95th percentile of the random-pick placebo (200 runs, same yearly counts from the same filled
  breaks, same 3-position book).
- P5 cost x2: R per unit risk on ALL > 0.
- P6 day-clustered t >= 2.0 on ALL.
Verdict: PASS if P1-P6; MEETS OUR BAR if also, on ALL and RECENT, positive months >= 70% and R without the best 10% of days > 0.
Also reported: calibration (predicted vs realised R by decile of prediction, 2019+), trades per day, share of days traded.
Nothing may change after the run.
