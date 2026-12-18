# Result: pools model, hybrid exit (no target with the daily trend, partial target against it) (2026-12-12)

**Plan:** `gold_ai/plans/MODEL_POOLS_HYBRID_PLAN.md` (frozen, sha adda355b…). **Code:** `gold_ai/experiments/mp_hybrid.py`.
**Output:** `gold_ai/reports/model_pools_hybrid.csv`, `model_pools_hybrid_log.txt`.
**Reminder:** the idea came from the 2024–26 split, so **2018–23 is the honest check.**

| Arm | 2024–26 R/trade | 2024–26 Sharpe | 2024 / 2025 / 2026 | **2018–23 R/trade** | **2018–23 Sharpe** |
|---|---|---|---|---|---|
| 1 Hybrid model, retrained (main) | +0.053 | 0.69 | +0.023 / +0.092 / +0.044 | −0.038 | −0.62 |
| 2 No-target picks, hybrid exit | +0.086 | 1.13 | +0.034 / +0.162 / +0.065 | −0.048 | −0.80 |
| 3 No-target picks, with the trend only (~3/day) | **+0.150** | **1.28** | +0.122 / +0.226 / +0.071 | −0.060 | −0.64 |
| REF no-target model | +0.079 | 0.95 | +0.051 / +0.139 / +0.047 | −0.036 | −0.53 |
| REF v1 partial target | +0.030 | 0.50 | −0.019 / +0.078 / +0.046 | −0.036 | −0.72 |
| Random hybrid (mean of 50) | +0.020 | 0.44 | | −0.059 | −1.37 |

- **The main arm (hybrid model):** worse than no-target in both periods (Sharpe 0.69 vs 0.95, and −0.62 vs −0.53). **It didn't pass.**
- **Arm 3 (with the trend only):** it looks very strong in 2024–26.
  - +0.150 per trade, Sharpe 1.28, every year positive, drawdown −60R.
  - But that's the period the idea was drawn from.
  - In 2018–23 it's **worse** than no-target: −0.060 vs −0.036.
  - With-the-trend buys there: −0.101.
- **Conclusion:** the advantage of the trades "with the daily trend" is a feature of gold's rise in 2024–26, not a stable rule.
  - In the earlier years it doesn't help, and makes things slightly worse.
  - **The no-target model stays the reference.** Keeping only the with-trend trades amounts to a bet that the current rally continues.
