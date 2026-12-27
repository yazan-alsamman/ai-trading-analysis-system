# Pre-registration, trial 11: LEVELS with a different training (monthly retraining, R label)

- Version 1.0, written 2026-12-08 BEFORE the run. Frozen by SHA-256 in `research/trials/T11_PREREG.sha256`. Trial 11 of 15.
- **Agreed with the user:**
  - same LEVELS candidates, same LightGBM PARAMS, same features;
  - only the retraining scheme and the label change;
  - four arms; one arm is judged against the current way.
- **Honest status:**
  - TRIAD chose the LEVELS features, stop and top 5%/2% bands on 2019–2025.
  - So this trial compares two training methods on the same, already-seen candidates. It is not a clean proof of the edge.
  - The clean test stays HOLDOUT (only with the user's OK) or forward.

## 1. Candidates, trades, costs (as trial 4, unchanged)
- **Engine code:** `D:/trading_senior/src/tsr`, imported read-only.
- **Trades:** `pipeline.build_trades(bars, cal, GOLD_FXPRO_RAW, 25.0)`.
  - First M1 close through a PD / PW / ASIA / H4 / $25 level, 30 min .. 22 h after the 18:00 NY reopen.
  - Entry at the next bar open; stop 1.5 × H1 ATR(24); no TP.
  - Exit 5 min before a USD high-importance release, or at 16:55 NY.
- **Features:** `X` from the same call (v1.2 `event_features`).
- **Stress:** the same trades re-simulated with `STRESS` from `run_t4.py`.
- **Data:**
  - Gold M1 from 2016-01 to 2026-06-30 21:00 UTC.
  - HOLDOUT (2026-07-01 .. 2026-11-05) is not read.

## 2. The four arms
- **Model:** LightGBM with `tsr.pipeline.PARAMS`, unchanged, one model per fit.
- **Classifier (C).** `LGBMClassifier`, label r > 0, score = P(win). This is the current LEVELS label.
- **Regressor (R).** `LGBMRegressor`, label = r clipped to [−1.5, 4], score = predicted R.
- **Yearly (Y).**
  - One model per calendar year 2018 .. 2026.
  - It scores that year's trades.
- **Monthly (M).**
  - One model per calendar month 2018-01 .. 2026-06.
  - It scores that month's trades.
- **Training rows, all arms:** every trade with entry before the start of the scored period AND exit before it, from 2016 on.
  - The exit condition is the only difference from trial 4's yearly fit.

| Arm | Retraining | Label | Role |
|---|---|---|---|
| Y_C | yearly | win / loss | **Reference** (the current way) |
| M_R | monthly | clipped R | **Judged** |
| Y_R | yearly | clipped R | Info: effect of the label alone |
| M_C | monthly | win / loss | Info: effect of the retraining alone |

## 3. Selection and book (identical for the four arms)
- **Thresholds for month M:**
  - the 95th and 98th percentiles of that arm's out-of-sample scores in the 12 months before M.
  - Score ≥ the 98th → weight 2. Score ≥ the 95th → weight 1. Otherwise not traded.
- **Book:** `tsr.portfolio.run_portfolio`, max 3 open positions, any direction; pnl = w × r.
- **Evaluated period:** 2019-01-01 .. 2026-06-30. 2018 is only the threshold reference.
  - OLD = 2019–2023.
  - RECENT = 2024-01 .. 2026-06.
  - ALL = both.

## 4. Measures
- **As trial 4:** R per unit risk, total R, max DD, day-clustered t, positive days and months, and R without the best 10% of days.
- **Return / |max DD|.**
- **Paired daily difference:**
  - D_d = daily pnl(M_R) − daily pnl(Y_C), over days on which at least one of the two traded.
  - t = mean / (sd / √n).
- **Independence:**
  - Daily-pnl correlation, RECENT, by trading day (NY time + 6 h).
  - It is computed with TRIAD's SWARM book (`regime_gate_swarm_books`, stop "$15", stop/ATR ≥ 0.6), TRIAD's TREND book (`intra5_cd_tp2_book`) and our T10 main book.
  - Asia share = pnl of trades entered 18:00–03:00 NY ÷ total pnl, on ALL.

## 5. Pass / fail (judged arm M_R vs reference Y_C)
- **G1.** R per unit risk higher than Y_C in OLD and in RECENT, each separately.
- **G2.** Paired daily difference on ALL: t ≥ 2.
- **G3.** Return / |max DD| on ALL ≥ Y_C's.
- **G4.** Cost × 2: R per unit risk on ALL > 0.
- **G5.** Independence kept:
  - daily correlation < 0.20 with each of SWARM, TREND and T10;
  - Asia share ≤ 30%.
- **Verdict:** PASS if G1–G5 all hold, otherwise FAIL.
- **Rules after the run:**
  - The info arms are reported, never chosen from.
  - Nothing may change after the run.
  - After a PASS: one HOLDOUT test only with the user's OK, then forward.
