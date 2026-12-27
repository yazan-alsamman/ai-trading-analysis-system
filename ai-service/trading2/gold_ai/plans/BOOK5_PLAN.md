# Plan: BOOK5 = BOOK4 + the composite strategy as a fifth engine (2026-12-12)

**The reason:** the composite strategy is the only one that raised the Sharpe in both windows in `NEW_ENGINE_SCREEN_PLAN.md`.
- **BOOK4 stays locked as it is.** This is a new version.

## The engines
- **The four** exactly as in `BOOK4_LOCKED.md` (LEVELS through 2026-11).
- **The fifth (COMP):**
  - the `n_composite_macd` trades with the exit `S2_T2_HEOD` (stop 2 × ATR_H1, target 2R, until the end of the day), raw, 1R per trade;
  - **a trade the model already took (same minute and direction) isn't counted twice.**

## The weights
- The same rule: every month, 1 / the standard deviation of each engine's daily R over the 12 months before. Fewer than 120 days → weight 1.
- **The five weights sum to 5.**

## The windows
- **Main: 2024-07 → 2026-11** (the window of BOOK4's reference result: Sharpe 1.705, best 10 days 52%, max drawdown −72.3R).
- **Information:** 2019-01 → 2023-12 (MODEL, $50, LEVELS with and without COMP; ZONES doesn't exist there).

## How we read it
**BOOK5 is better if:**
1. its daily Sharpe over 2024-07 → 2026-11 beats 1.705;
2. the best 10 days' share isn't higher than 52%;
3. in 2019–23, adding COMP doesn't lower the Sharpe.

**Also reported:**
- the total, max drawdown, winning months, by year, COMP's weights;
- the correlation of COMP with each engine.
