# Stage 1: implementation choices (written 2026-12-08 BEFORE the run)

These choices are not spelled out in `research/BUILD_PLAN.md` v1.0 (sha 3399dd69…). They are fixed here before any stage-1 output is seen.

- **Code:** `research/engine/stage1.py`.
- **Outputs:**
  - `out/s1_pairs.parquet`
  - `out/s1_p2_rows.parquet`
  - `out/s1_p3_rows.parquet`
  - `out/s1_result.txt`
- **Data:** gold M1 2016-06 .. CUT (2026-06-30 21:00 UTC). HOLDOUT is not read.

## P1
- P1 has exactly the spec of trial 11 arm Y_C: classifier, win/loss, yearly expanding, top 5% / 2% of the previous 12 months, SL 1.5 ATR.
- So its scores and book are reused, not re-trained:
  - `trials/out/t11_scores.parquet` (`p_Y_C`);
  - `trials/out/t11_book_Y_C.parquet`.

## Candidates
- **P2 families:** PULLBACK, DAYEXT, COMPRESS, IMPULSE, PREVBAR, REJECT, STRETCH. These are the same generators as trial 10.
- **P3 family:** USDLEAD.
- **Both sides** are rows, with `with_trigger` set, as in trial 10.
- **CONTROL:** random allowed minutes and random trigger, as in trial 10. One per real P2 minute per month, seed 20261207. Info only.
- **Consensus features:** identical to trial 10 (`same30`, `opp30`, `fams_same30`, `fams_opp30`).
  - They count all 9 trial-10 families, LEVEL and USDLEAD included.
  - The plan says only "consensus features", so the trial-10 definition is kept unchanged.
- **P3 extra feature:** `eu_z`, the absolute EURUSD 5-min log change ÷ its rolling std. This is the same z that triggers USDLEAD.

## Geometry (every pair simulated twice, at COST and STRESS)
- **Entry and stop:** market at the next M1 open; SL 1 × H1 ATR(24) (`intra5.base` A); no TP; no partial.
- **E1 exit:** the earlier of 16:55 NY and 5 min before the next USD high-importance release. Pairs with that release ≤ 5 min away are dropped (as trial 10).
- **H4 exit:** the earliest of the E1 exit and the signal-bar close + 4 h.
- **Label:** P2's label is the net H4 R (COST), clipped to [−1.5, 4]. P3's label is H4 R > 0.
- **Training rows:** a row trains a model only if its H4 exit is before the start of the predicted period.

## Models
- **P2:**
  - One LGBMRegressor per family, monthly from 2018-01 to 2026-06.
  - Training window: the previous 12 months; at least 1000 rows, else no prediction.
  - Prediction: the average of seeds 0, 1 and 2. `PARAMS` from `tsr.pipeline`.
  - The CONTROL family is modelled the same way (info).
- **P3:**
  - LGBMClassifier, yearly from 2018 to 2026, trained on all earlier rows; at least 1000 rows.
  - One seed (0). `PARAMS` from `tsr.pipeline`.

## Stage-1 report (descriptive; no choice is made from it, since stage 1 is fixed)
- **P2, per family, OLD 2019–23 and RECENT 2024–26:**
  - rows;
  - mean H4 R;
  - monthly rank correlation between prediction and H4 R;
  - H4 R of the top prediction decile.
- **P2 Asia check (info):**
  - Rule: the best family per minute and best side, top 5/day with the trial-10 3-month threshold, no caps.
  - Reported: the session shares of the picks, and their H4 and E1 R by session.
  - This is compared with trial 10's 88% Asia share.
- **P3, per year:**
  - rows;
  - AUC;
  - top 10% (threshold from the previous 12 months of out-of-sample scores): count, win rate, H4 R, and long/short split.
- **P1:** trial-11 Y_C by year, for reference.
