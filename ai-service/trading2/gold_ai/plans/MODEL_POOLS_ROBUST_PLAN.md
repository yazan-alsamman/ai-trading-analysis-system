# Plan: how solid is the v1 result? (2026-12-12)

**The question:** v1 (2024–26 +0.030R/trade, beats random selection) dropped to +0.006 when COMPRESS was added.
**Is v1's gain real, or luck in choosing the family list?**

## What we rerun (everything as in v1, only one thing changing each time)
1. **Seeds:** 5 different sets of 3 seeds each.
   - The first set (1,2,3) must reproduce v1 exactly. That's a code check.
2. **Removing one pool each time:** POOL16, DIP8, X6, STRONG (4 runs).
3. **Removing one family each time:** each of the 32 families (32 runs).
- **When a family or pool is removed,** the features that depend on the other candidates (crowding, number of agreeing families, the pool's recent performance) are rebuilt without it.
- **Training:** W12 monthly, 3 seeds, the same settings and the same selection rule (top 20%, at most 5 open).
  - Predictions only for the months 2024-01 → 2026-11 (the evaluation period), to cut the time.
- **For each run:** R/trade of the model, and the mean of 10 random selections at the same rate from the same candidates.

## What counts as solid (written now)
- **Lift** = the model's R/trade − the random mean in the same run.
- **v1 counts as solid if all of these hold:**
  1. the lift is positive in **all 5 seed runs**;
  2. the lift is positive in **at least 3 of the 4 pool-removal runs**;
  3. the lift is positive in **at least 90% of the family-removal runs** (29 of 32);
  4. the median lift across the family-removal runs is **≥ +0.02**.
- **If one of these fails:** v1's gain counts as fragile, and we don't build on it as it is.
