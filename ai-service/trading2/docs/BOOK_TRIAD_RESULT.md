# Result: combining TRIAD with our portfolio (2026-12-12)

- **The plan:** `gold_ai/plans/BOOK_TRIAD_PLAN.md` (sha 9abae96e…).
- **Code:** `book_triad.py`. **Numbers:** `gold_ai/reports/book_triad.csv`.
- **The TRIAD files were read in place from `D:/trading_senior`, and nothing was copied.**
- **Each book's weight is fixed every month from the past 12 months only** (equal risk).

**2025-07 → 2026-11-05** (the correlation of daily profit between TRIAD and our portfolio is 0.21):

| | Daily Sharpe | Winning days | Best 10 days | Max drawdown ÷ annual swing | Worst month ÷ annual swing | Winning months | Sharpe 2025 / 2026 |
|---|---|---|---|---|---|---|---|
| TRIAD | 2.99 | 46% | 58% | −0.46 | −0.14 | 13/17 | 2.91 / 3.05 |
| Our portfolio (equal risk) | 2.26 | 48% | 60% | −0.43 | −0.14 | 13/17 | 2.44 / 2.16 |
| **Combined** | **3.37** | **50%** | **41%** | −0.44 | **−0.06** | **16/17** | **3.44 / 3.32** |
| Combined without our LEVELS (for information) | 3.07 | 52% | 47% | −0.43 | −0.08 | 13/17 | 2.85 / 3.18 |

- **The weights it chose:** TRIAD 0.79–0.86, our portfolio 1.14–1.21. Stable from month to month.

## The verdict per the plan
- The combination's Sharpe (3.37) beats the best single book (TRIAD 2.99), and the best 10 days' share dropped from 58% to 41%. → **Passed.** ✔
- **One losing month out of 17**, and the worst month is about half of the others' worst month.

## Caution
- **Both books saw 2024–26 during development.** These numbers are optimistic, and the real test is the forward run.
- **In 2019–23 both are weak:** TRIAD's Sharpe 0.28 and ours 0.05, and the only engine that holds up there is LEVELS.
- **LEVELS appears in both books** in two different versions (correlation 0.55). Without our LEVELS, the combination stays better than TRIAD (3.07).
