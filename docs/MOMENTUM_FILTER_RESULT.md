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

---

## MODEL only (plan `MOMENTUM_FILTER_MODEL_PLAN.md`, sha 51433da7…)
- Same score and cuts; the filter applies to MODEL trades only, all other engines untouched. Code `momentum_filter_model.py`; numbers `gold_ai/reports/momentum_filter_model.csv`, `momentum_filter_model_removed.csv`.

| Arm | Sharpe A 2019–23 | Sharpe B 2025-07 → 2026-11 | best 10 days B | months + B | Sharpe 2025 / 2026 | MODEL trades removed A / B (mean R) |
|---|---|---|---|---|---|---|
| BASE | 0.80 | 3.67 | 37.3% | 16/17 | 3.75 / 3.62 | |
| MOD_M20 | 0.92 (+0.12) | 3.69 (+0.02) | 37.2% | 15/17 | 3.76 / 3.64 | 1,736 (−0.17) / 181 (−0.14) |
| MOD_M40 | 0.88 (+0.08) | 3.73 (+0.05) | 36.9% | 16/17 | 3.74 / 3.71 | 3,887 (−0.07) / 576 (−0.08) |
| **MOD_LOW3** | 0.90 (+0.10) | **3.71 (+0.04)** | 37.0% | 15/17 | 3.78 / 3.66 | 1,750 (−0.15) / 176 (−0.25) |

**Verdict per the plan:** MOD_M20 and MOD_LOW3 pass (rule a: A +0.10 or more, B not lower, concentration not higher). The higher B Sharpe → **MOD_LOW3 is the candidate.**
- **Small and marginal:** LOW3 clears the A bar by 0.001; B gains +0.04. MOD_M40 misses only on A (+0.08).
- **Not adopted yet:** the idea came from looking at these same windows, so per the plan it stays a candidate until checked on FORWARD (2026-11-06 onward, not opened).
- **The rule (MOD_LOW3):** skip a MODEL trade when slope_h1, slope_h4 and pd_behind (all signed by the trade side) are each below the 40% point of their 2019–23 book distribution.
