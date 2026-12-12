# Result: momentum filter on the selected trades (2026-12-12)

- **Plan:** `gold_ai/plans/MOMENTUM_FILTER_PLAN.md` (sha f3969a7e…). **Code:** `momentum_filter.py`. **Numbers:** `gold_ai/reports/momentum_filter.csv`, `momentum_filter_removed.csv`.
- **Score:** mean position of slope_h1, slope_h4, pd_behind in the 2019–23 distribution of all book trades. Cuts from 2019–23: 20% = 0.248, 40% = 0.419.
- **Best-case test:** the three features were picked after seeing both windows.

| Arm | Sharpe A 2019–23 | Sharpe B 2025-07 → 2026-11 | best 10 days B | months + B | Sharpe by year B |
|---|---|---|---|---|---|
| BASE | 0.80 | **3.67** | 37% | 16/17 | 3.75 / 3.62 |
| M20 (drop bottom 20%) | 1.08 | 3.42 | 42% | 15/17 | 3.62 / 3.28 |
| M40 (drop bottom 40%) | **1.39** | 3.16 | 46% | 14/17 | 3.97 / 2.63 |
| LOW3 (all three low) | 1.08 | 3.42 | 42% | 15/17 | 3.65 / 3.26 |

**Verdict per the plan: no arm passes.** Each one helps 2019–23 a lot but lowers 2025–26 and raises concentration. No filter; BOOK5 unchanged.

## Why (R of the removed trades, M40)

| engine | A removed: n / mean R | B removed: n / mean R |
|---|---|---|
| MODEL | 3,887 / **−0.067** | 576 / **−0.082** |
| T_TREND | 3,222 / −0.098 | 725 / **+0.077** |
| T_SWARM | 5,490 / −0.063 | 1,080 / **+0.145** |
| $50 | 408 / −0.002 | 522 / +0.054 |
| LEVELS | 247 / −0.115 | 54 / +0.101 |

- In 2025–26 the low-momentum trades of the TRIAD engines (TREND, SWARM) were **winners** (+212R together in M40); cutting them cost more than the gain elsewhere.
- **MODEL is the exception:** its low-momentum trades lose in both windows (M20: −0.17 / −0.14; M40: −0.07 / −0.08). A MODEL-only filter was not an arm; testing it would need a new frozen plan and, since it is chosen after seeing these numbers, a FORWARD check.
- Same pattern as the H4 trend filter (`TREND_FILTER_RESULT.md`): momentum/trend filters fix the old years and hurt the current market.
