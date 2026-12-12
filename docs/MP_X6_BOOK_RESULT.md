# Round $50 raw + a model on X6 only (result, 2026-12-12)

**Code:** `python -m gold_ai.experiments.mp_x6`. **Numbers:** `gold_ai/reports/mp_x6.txt`, `mp_x6.csv`.

## Why this test
- In the pools model, the within-family ranking (IC) was about 0 or negative for the families that already have an edge.
- It was a small positive only inside X6: silver gap, yen/S&P haven, tsmom, M15 impulse.
- **The idea:** trade round $50 raw, and use the model only as a filter on X6.
- Choosing X6 came from looking at that result, so this is a check, not a clean trial.

## Setup
- Same candidates, features, exit and label as the pools model v1.
- A monthly model on X6 only: trained on the previous 12 months, same settings, 3 seeds. A trade is taken when the prediction ≥ the 80th percentile of its training window.
- At most 5 trades open across the whole book.

## Results 2024-01 → 2026-11
| | A day | R/trade | Winning days | Best 10 days of the profit | Daily Sharpe | Total | Max drawdown |
|---|---|---|---|---|---|---|---|
| **Round $50 raw alone** | 1.6 | **+0.078** | 47.3% | 58% | **1.48** | +91R | **−32R** |
| X6 raw | 12.5 | −0.012 | 45.1% | — | −0.61 | −107R | −167R |
| X6 + X6-only model | 2.4 | +0.029 | 45.0% | 182% | 0.48 | +52R | −38R |
| X6 random, same rate (mean of 50) | 2.4 | −0.005 | 46.8% | — | −0.11 | −9R | −56R |
| **Book: $50 + X6 model** | 4.0 | +0.047 | 47.5% | 80% | 1.07 | **+137R** | −61R |
| Book: $50 + all-families model on X6 | 3.0 | +0.061 | 47.6% | 69% | 1.23 | +136R | −50R |
| Book: $50 + random X6 (mean of 50) | 4.0 | +0.027 | 48.1% | 110% | 0.81 | +81R | −52R |

- **The model inside X6 is real but small:** +0.029 vs −0.005 for random. Only 4% of random draws reached it. IC 0.025, positive in 8 of 12 quarters.
- **But adding it to $50 lowers the daily Sharpe:** 1.48 → 1.07. It raises the total (+91 → +137R) and doubles the drawdown.
- 20% of random X6 books matched or beat the model book's Sharpe. The best random draw reached 1.49.
- Book by year: 2024 −0.019 · 2025 +0.044 · 2026 +0.090. **2024 is still negative** (X6 loses in it).
- 2018–23: everything is negative or near zero. Round $50 alone: +0.014 with very few trades.

## Conclusion
- **For the owner's goal (a steady daily Sharpe), round $50 raw alone is still the best.**
- X6 with the model adds profit but adds more noise than profit per day.
- The model's skill inside X6 beats random but isn't enough to raise the book's Sharpe.
