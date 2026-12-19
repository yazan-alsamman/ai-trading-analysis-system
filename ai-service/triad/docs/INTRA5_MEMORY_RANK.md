# TREND (INTRA-5 C+D TP2): model memory and in-day ranking (registered 2026-12-01, before any run)

User request 2026-12-01 ("is there a better way we missed for making these models" → "try"). Research only, new files;
the live stack (run_intra5.py, intra5_train_live.py, model files, EAs) is not touched.

## Fixed parts (same as live)
Rows, features (intra5.FEAT), label = net R clipped −1.2…4, LightGBM PARAMS (tsr.pipeline), 3 seeds 0/1/2 mean score,
monthly walk-forward (train before month M, score M), threshold = 5/day quantile of the previous 3 months' OOS scores,
one side per entry minute, no cap, outcome = TP2 net R (intra5_dev_tp2_r.npy), book from 2017-04.

## Variants
- REF  = live rule rebuilt: 12-month window, equal weights (parity check vs intra5_scores_regens.npy and the stored TP2 book).
- W6   = 6-month window.
- W24  = 24-month window, equal weights.
- HL3  = 24-month window, sample weight 0.5^(age in months / 3) (age 1 = last month).
- HL6  = 24-month window, sample weight 0.5^(age / 6).
- RANK = 12-month window, LGBMRanker (lambdarank), query = NY trading day, relevance = clipped R binned
         ≤0 → 0, (0,1] → 1, (1,2] → 2, (2,3] → 3, >3 → 4.
Data start 2016-01 → W24/HL variants equal REF's window until 2018 (noted, not corrected).

## Decision rule (fixed now)
A variant replaces REF only if it beats REF on ret/DD AND daily Sharpe in BOTH 2017-04→2023 and 2024→end (TP2 R).
Five variants are tried at once → a single narrow pass is weak evidence; it then needs the same test on SWARM before any
live change, and the user's yes. 2024→2026 has been seen many times (no lockbox left for TREND).
