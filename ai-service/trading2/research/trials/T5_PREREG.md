# Pre-registration, trial 5: LEVELS with a rebuilt selection brain (level-story features x monthly retrain)

- Version 1.0, written 2026-12-07 BEFORE any new feature or model was computed. Frozen by SHA-256 in
  `research/trials/T5_PREREG.sha256`. Trial 5 of 15.
- Why: trial 4 showed LEVELS is real but trades on only ~21% of days. The diagnostic `research/levels2/diag_selection.py`
  showed the top-5% cut is not the problem: on days LEVELS skips, even the best-scored break of the day loses
  (-0.04..-0.07R). Hypothesis: the model lacks information about the LEVEL ITSELF (how it was approached and tested),
  so it cannot recognise good breaks on ordinary days. Second lever: monthly instead of yearly retraining.
- Honest status: 2016-2026H1 is already seen (LEVELS was developed on 2019-2025). Only the NEW features are untested.

## 1. What stays fixed (the LEVELS engine, `D:/trading_senior/src/tsr`, unchanged)
Same events (first M1 close through PD/PW/ASIA/H4/$25 round, 30 min..22 h after the reopen), same orders (market next open,
SL 1.5 x H1 ATR(24), no TP, exit 5 min before USD high news / 16:55 NY), same costs (GOLD_FXPRO_RAW), same label (r > 0),
same LightGBM PARAMS, same v1.2 features, same book (top 5% -> 1R, top 2% -> 2R, max 3 open, same-bar highest score first).
Data cut 2026-06-30 21:00 UTC (our HOLDOUT >= 2026-07-01 server is not used).

## 2. New features (computed at the signal bar i, the closed break bar; A = H1 ATR at i; s = side; L = level)
1. `touch240`: bars j in [i-240, i-1] where price reached L from the approach side without closing through:
   s*(ext_j - L) >= -0.1A and s*(close_j - L) <= 0, ext = high for buys, low for sells.
2. `touch_day`: the same count from the first bar of the trading day to i-1.
3. `held`: log(1 + bars since the last close beyond L in the break direction before bar i), searched back up to 10,080 bars
   (10,080 if none).
4. `cross_day`: number of consecutive-close sign changes of (close - L) from the first bar of the day to i-1.
5. `rng30`, 6. `rng120`: (max high - min low) over [i-30, i-1] / A, and over [i-120, i-1] / A.
7. `dwell60`: bars in [i-60, i-1] with |close - L| <= 0.25A.
8. `room_behind`: distance from close_i to the nearest known level behind the trade (s*(close_i - level) > 0, level != L),
   in A, capped at 5.
Unit tests on synthetic bars check each feature and that no feature reads bar i+1 or later.

## 3. Arms (2 x 2)
- A0 = old features, yearly retrain (= trial 4 main; must reproduce it).
- A1 = old features, monthly retrain.
- A2 = old + new features, yearly retrain.
- A3 = old + new features, monthly retrain.
Yearly: the model for year Y is trained on trades with entry before Y-01-01 (as v1.2). Monthly: the model for month M is
trained on trades that EXITED before the first day of M. Scored 2018-01 .. 2026-06.
Thresholds (causal, all arms): for each scoring period (year or month), the 95th / 98th percentile of all out-of-sample scores
of the same arm from 2018-01 up to the start of that period. Evaluated sample: 2019-01-01 .. 2026-06-30.
Windows: OLD 2019-2023, RECENT 2024-01 .. 2026-06, ALL.

## 4. Pass / fail (fixed now). An arm A1..A3 "IMPROVES LEVELS" if ALL hold:
- P1 coverage: days with >= 1 trade >= 35% of trading days (ALL).
- P2 R per unit risk >= +0.15 on ALL, and > 0 in OLD and in RECENT.
- P3 better than A0 in BOTH OLD and RECENT: total R >= A0's and positive months % >= A0's.
- P4 R per unit risk on ALL > 95th percentile of the random-pick placebo (200 runs; same yearly counts and 2R/1R mix as the
  arm, picked from the same filled breaks, same 3-position book).
- P5 cost x2 (spread x2, buffer x2, slips x2, commission x2): R per unit risk on ALL > 0.
- P6 day-clustered t >= 2.0 on ALL.
"MEETS OUR BAR" additionally needs, on ALL and on RECENT: positive months >= 70% and R without the best 10% of days > 0.
If several arms pass, the one with the higher R without the best 10% of days (ALL) is preferred. 3 arms are compared,
so a pass is reported with that multiplicity noted. No parameter, feature or threshold may change after the run.
Also reported (not gated): gain importance of the new features; the diagnostic of trial 4 (best break of each day on
days A0 skips) repeated for the best arm.
