# Plan: how solid is the model with no target? (2026-12-12)

**Same method and the same conditions as `MODEL_POOLS_ROBUST_PLAN.md`.** The only difference: the exit and the label with no target (as in `MODEL_POOLS_NOTARGET_PLAN.md`).
- The features that depend on outcomes (`fam_recent20`, `pool_recent50`) are rebuilt with the no-target outcomes in every run.
- **41 retrains on 2024-01 → 2026-11:**
  - 5 seed sets; the first (1,2,3) must reproduce +0.079;
  - removing each pool on its own (4);
  - removing each family on its own (32).
- **For each run:** the model's R/trade, and the mean of 10 random selections at the same rate with no target.

## What counts as solid (the same conditions)
1. The lift over random is positive in all 5 seed runs.
2. Positive in at least 3 of the 4 pool-removal runs.
3. Positive in at least 29 of the 32 family-removal runs.
4. The median lift across the family-removal runs ≥ +0.02.

**Also reported:**
- the daily Sharpe and each year in every run;
- how many runs have 2024 positive.
