# Plan v1.1: the pools model + COMPRESS (2026-12-12)

**Everything is exactly as in `MODEL_POOLS_PLAN.md` (sha 330b0f22…). Only one thing changes:**

## The change
- **Added to the candidates:** the `compress` family (pool STRONG), **rebuilt through 2026-11-05**.
- **The rule** (trial 10's COMPRESS family, rewritten in `cand_families5.py`):
  - the range of the previous 60 minutes is ≤ 0.6 × ATR_H1(24);
  - the first close above its high = buy, below its low = sell;
  - a 60-minute cool-down per side;
  - the same allowed minutes as the old rule.
- **Match check against `t10_rows.parquet`** (2016-06 → 2026-06): **all 20,092 old minutes are present** in the new build (100%), and 99.9% of the new ones are in the old file.
- **Same exit, same duplicate rules, same features, same training, same selection rule, same success conditions.**
- **The evaluation reports COMPRESS's contribution separately.**

## Why
- The owner approved adding it.
- The exclusion reason in v1 ("small gain") wasn't consistent: we included DIP8 and X6 even though they were negative raw, while COMPRESS was positive in both windows (+0.021 and +0.013).
- The only real obstacle was its data stopping at 2026-06, and that's now solved.

## Note for honesty
- This version is written **after** the v1 result was known (2024–26: +0.030, beats random selection).
- The change touches only the candidate list. No setting is chosen based on the v1 result.
- **v1 stays the reference result.** v1.1 is judged by the same conditions, and both are reported side by side.
