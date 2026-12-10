# Pre-registration, trial 10: many near-zero candidates + per-family models (current-regime engine)

- Version 1.0, written 2026-12-07 BEFORE the run. The design was agreed with the user point by point (9 decisions). Frozen by
  SHA-256 in `research/trials/T10_PREREG.sha256`. Trial 10 of 15.
- **Idea (user):** many candidates a day from setups with a real basis whose net result is near zero. Models per family pick the
  few with the best expected R. The stated target is the CURRENT regime (2024 on), as a partner to LEVELS.
- **Evidence before the run:** `research/cands/SCREEN_RESULT.md`.
  - In 2024–26H1 every family nets between −0.013 and +0.019R.
  - Random entries gain +0.03..+0.04R gross with this geometry, so the main control is a model on random minutes.
  - Same architecture before: our trial 1/H1 REFUTED; TRIAD E2/INTRA-POOL failed; TRIAD SWARM worked in 2024–26 only.

## 1. Data, costs, periods
- **Data.** Gold M1 2016-06 .. 2026-06-30 21:00 UTC. HOLDOUT 2026-07-01..11-05 is not read.
- **Costs.** GOLD_FXPRO_RAW; stress = STRESS from run_t4.
- **Calendar.** USD importance-3 releases.
- **Periods.** MAIN (judged) 2024-01-01 .. 2026-06-30. INFO 2019-01-01 .. 2023-12-31, reported and not judged.

## 2. Candidate families (allowed minutes: 30 min .. 22 h after the 18:00 NY reopen, H1 ATR(24) finite)
- **SWARM six** (`tsr.intraf.families`, unchanged): PULLBACK, LEVEL, DAYEXT, COMPRESS, IMPULSE, PREVBAR.
- **REJECT.** The first touch of a PD/PW/ASIA/H4/$25 level that closes back on its side in the same bar.
- **STRETCH and USDLEAD.** Exactly as in `research/cands/screen_new_families.py`.
- **Excluded after the screen:** ORB and POSTNEWS (about 72% overlap with existing candidates); FIX and RETEST (≤ 2 a day, ~50% overlap).
- **CONTROL (reference only).**
  - Random allowed minutes; in each calendar month as many as the unique real candidate minutes; seed 20261207.
  - Never traded by the main book.

## 3. Rows and geometry
- **Rows.**
  - Every (minute, family) candidate gives two rows, side +1 and −1.
  - `with_trigger` = 1 if the side equals the family's own direction.
  - A row is dropped if a USD importance-3 release is ≤ 5 min after the signal close.
- **Entry and stop.** Market at the next M1 open. SL = 1.0 × H1 ATR(24) at the signal bar.
- **Exit.**
  - Half the position is closed at +1.5R. The rest has no target.
  - Everything is closed at 16:55 NY, or 5 min before the next USD importance-3 release if that comes earlier.
- **Label.** Net R (GOLD_FXPRO_RAW), clipped to [−1.5, 4].

## 4. Features (identical for all families and CONTROL)
- **Context.** `tsr.intra5.CTX` (24 context features), side, with_trigger.
- **Cost.** cost_r = (effective spread + commission) / stop.
- **Consensus.** Over bars i−29..i, counting real-family candidates, each family once per minute:
  - same30 / opp30 = number of candidates with trigger = / ≠ the row side;
  - fams_same30 / fams_opp30 = number of distinct families.

## 5. Models (first stage)
- **One model per family** (9), plus one for CONTROL.
- **Model.** LightGBM regressor, `tsr.pipeline.PARAMS`, mean of seeds 0/1/2.
- **Retraining.**
  - Retrained every calendar month M from 2018-01 to 2026-06.
  - Trained on that family's rows with entry in the 12 months before M and exit before the start of M.
- **Minute score.**
  - The score of a (minute, side) is the highest prediction among the families firing at that minute.
  - One side per minute (the higher score).

## 6. Selection and book (second stage = a fixed rule)
- **Threshold.**
  - τ_M is the quantile of the previous 3 months' out-of-sample minute scores that gives 5 picks per trading day on average.
  - Trade a minute if its score is ≥ τ_M.
- **Risk.** 0.5R per trade (pnl = 0.5 × r).
- **Caps.**
  - At most 3 open positions.
  - At most 4 entries per side per trading day (2R).
  - Same-bar signals: highest score first.
- **Kill switch** (part of the main book). No new entries on a trading day if the median cost_r of all candidate rows over the
  previous 20 trading days is > 0.08.
- **CONTROL book.** The same procedure on CONTROL rows only (own model, own τ for 5 a day, same caps and switch).

## 7. Pass / fail (MAIN period 2024-01 .. 2026-06)
- **CORE** = LEVELS (trial 4 main book) + 0.5 × COMPRESS (trial 6).
- **COMBINED** = CORE + this book.
- **Criteria:**
  - **G1.** R per unit risk > 0 and day-clustered t ≥ 2.
  - **G2 (key).** R per unit risk ≥ the CONTROL book's + 0.03.
  - **G3.** R per unit risk > the 95th percentile of a random-pick placebo:
    - 200 runs;
    - picks drawn from all real rows of the same month (random side);
    - the same number as the main book took in that month;
    - the same caps.
  - **G4.** Cost × 2 (STRESS): R per unit risk > 0.
  - **G5.** Daily-PnL correlation with LEVELS ≤ 0.30.
  - **G6.** COMBINED vs CORE: positive months % ≥ CORE's AND return / |max drawdown| higher.
- **Info only, reported:**
  - INFO period 2019–23, with and without the kill switch.
  - Each family's share of picks and its R.
  - Per-family calibration (deciles of prediction vs real R).
  - Our stability bar on COMBINED: positive months ≥ 70% and R without the best 10% of days > 0.
  - A learned second stage (LightGBM on the per-family predictions + consensus + CTX, monthly, previous 12 months of
    first-stage out-of-sample rows), same 5/day rule.
  - Sensitivity table (MAIN period, not judged, nothing chosen from it):
    - training window 6 / 12 / 18 months × 3 / 5 / 8 picks a day, 9 cells;
    - the 6- and 18-month models use seed 0 only;
    - R per unit risk, t, total R and positive months per cell.
- **Verdict:** PASS (G1–G6), otherwise FAIL.
- **After a PASS:** one test on HOLDOUT (needs the user's OK), then forward.
- Nothing may change after the run.
