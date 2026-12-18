# Result: searching for a new engine by what it adds to the portfolio (2026-12-12)

- **The plan:** `gold_ai/plans/NEW_ENGINE_SCREEN_PLAN.md` (sha 31563400…).
- **Code:** `new_engine_screen.py`. **Numbers:** `gold_ai/reports/new_engine_screen.csv`.
- **The test:** 69 raw families (exit S2_T2_HEOD, 1R each). Each one added as an extra sleeve to the portfolio with the equal-risk rule.
- **The base portfolio's Sharpe:** A (2019–23) 0.56; B (2025-07 → 2026-11) 3.38.

## The overall picture
- **In A, only 4 out of 69 raised the Sharpe. In B, 21 of them.**
- **What raises the Sharpe in B and hurts in A is momentum near extremes** (20/60-day extremes: +0.28 to +0.36 in B, −0.16 in A). That's riding gold's current trend.
- **Only one family passed:** `n_composite_macd` (EMA + MACD + RSI + VWAP + trend together).

| | Trades a day | R/trade | Its own Sharpe | Correlation with the portfolio | ΔSharpe |
|---|---|---|---|---|---|
| A 2019–23 | 1.1 | +0.031 | 0.34 | 0.19 | **+0.05** |
| B 2025-07 → 2026-11 | 1.2 | +0.199 | 2.26 | 0.32 | **+0.22** |

## By year (R/trade compared with random entries, same exit)
| | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| composite | −0.005 | +0.020 | −0.194 | −0.105 | −0.073 | +0.055 | +0.130 | +0.129 | +0.018 | +0.083 | +0.234 |
| random | −0.075 | −0.112 | −0.076 | −0.075 | −0.047 | −0.046 | −0.027 | −0.065 | −0.017 | −0.016 | +0.023 |

- **Positive six years in a row (2021–2026), and better than random in 8 out of 11 years.**
- Weak in 2018–2020.
- Buys and sells both, with no fixed lean to one side.

## Caution
- **One pass out of 69 is close to what luck can give.**
- But this family came out earlier as the only positive raw composite strategy (round seven of the candidates), before this test.
- **Its candidates are already part of the model's inputs** (the STRONG pool). As a raw engine on its own it's something different, but its correlation with the portfolio is 0.32, higher than the rest.
- **Adopting it needs a new portfolio version (BOOK5).** BOOK4 is locked and isn't touched.
