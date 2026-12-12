# Result: an AI filter on the trader-version pullback baskets (2026-12-12)

**Plan:** `gold_ai/plans/PULLBACK_AI_FILTER_PLAN.md` (frozen, sha 7df63fa9…). **Code:** `gold_ai/experiments/pullback_ai.py`.
**Output:** `gold_ai/reports/pullback_ai.txt`, `pullback_ai.csv`.

## Setup
- **Candidates:** 97,087 baskets (2016 → 2026-11), 54 features.
- **Leak test:** 1,056 baskets, no change.
- **Model:** monthly LightGBM, 12-month window, 3 seeds.
- **Main rule:** trade if the prediction > the 90th percentile of its training window. That gives ~2.5–2.7 baskets a day, out of 35.

## Results 2024-01 → 2026-11 (main rule)
| | All baskets | AI filter | Random, same count (50 draws) |
|---|---|---|---|
| **A: E1+E2 (2× at 38.2%)** | −0.115 | **−0.087** | −0.119 (26% of draws ≥ the model) |
| **B: E1 only** | −0.038 | **−0.003** | −0.040 (0% of draws ≥ the model) |

- **B by year:** 2024 −0.029, 2025 −0.011, 2026 +0.05 (512 baskets, part of a year). Daily Sharpe −0.10. Worst month −16.5R.
- **2018–23:** A −0.252, B −0.092. Both negative.
- **Monthly IC 2024–26:** A 0.009, B 0.014. In 2018–23: 0.06 and 0.14.
- **Ceiling (5-fold by weeks) 2024–26:** A 0.004, B 0.002. Almost no information.
- **The improvement isn't only from avoiding expensive baskets:** inside each cost quintile, the selected baskets are better than the rest in 4 of 5.

## Verdict (by the plan's rule: R > 0 after costs + beats 95% of random + 2018–23 not negative)
**It didn't pass.**
- **E1 only:** the filter clearly beats random selection (better than all 50 draws). It raises R from −0.038 to about zero (−0.003). But it doesn't reach a profit, and 2018–23 is negative.
- **E1+E2:** the filter isn't better than random (26%). The 2× double stays harmful.
- **Conclusion:** there's real but small information. It's enough to cancel most of the loss, not enough to make a profit after costs. 2026 alone is positive, but it's part of a year and not selected in advance, so it isn't counted.
