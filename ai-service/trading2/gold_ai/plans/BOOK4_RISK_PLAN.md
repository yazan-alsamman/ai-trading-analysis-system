# Plan: equal-risk weights for the four engines (2026-12-12)

**The question:** if every engine gets a weight so that its daily swing equals the others', does the portfolio's daily Sharpe improve over the fixed weight 1?
- The engines and the windows are as in `BOOK4_WEIGHT_PLAN.md` (LEVELS through 2026-11).

## The rule (fixed in advance, nothing chosen from the result)
- **At the start of every month, for each engine:**
  - weight = 1 / (the standard deviation of its daily R over the 12 months before the month, counting days without trades as zero, completed days only);
  - then all four weights are scaled so they sum to 4 (the same total exposure as weight 1 for each).
- **If an engine has fewer than 120 trading days of history** (the zones at the start of 2024) → all the weights are 1 that month.

## How we read it
- **Equal risk is useful** if its daily Sharpe over 2024-07 → 2026-11 beats the fixed weight 1 (1.49), without raising the best 10 days' share (61%).
- **Also reported:**
  - 2024-01 → 2026-11;
  - every engine's weight by month;
  - the total; max drawdown; by year.
