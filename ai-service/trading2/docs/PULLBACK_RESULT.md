# The pullback strategy, raw rules (result, 2026-12-12)

**Plan:** `gold_ai/plans/PULLBACK_PLAN.md` (sha 0281f873…, frozen before any result).
**Code:** `pullback.py`, `pullback_check.py`. **Numbers:** `gold_ai/reports/pullback.txt`, `pullback_grid.csv`, `pullback_random.csv`, `pullback_check.txt`.

## Checks
- **Cut test:** the setups in the 60 days before 2025-03-14 are identical whether or not the later data exists (k 0.5 and 1.0).
- **Entry-1 geometry:** correct on all 2,706 baskets (the close between the 52% and 82% levels, the stop = S ± 0.1 ATR, the move ≥ 2 ATR).
- **An independent re-walk** (plain Python, raw M1 bars) of 500 random baskets: **500/500 identical.**
- 3 baskets printed bar by bar in `pullback_check.txt`.

## Main configuration (move ≥ 2 ATR, zigzag 1 ATR, H4 trend, target 0.3R, entries 1+2 with separate targets)
| | 2024-01 → 2026-11 | 2016 → 2026 |
|---|---|---|
| Baskets (per day) | 739 (1.0) | 2,706 |
| Entry 2 taken | 32% | 33% |
| Winning baskets | 72.9% | 72.7% |
| **R per basket** | **−0.055** | −0.083 |
| Daily Sharpe | −1.33 | −1.83 |
| Worst basket / day / month | −2.3R / −3.8R / −12.0R | −3.1R / −3.9R / −13.8R |
| Longest losing streak | 4 baskets | 5 |
| Max drawdown | −49R, not recovered | −238R, not recovered |

- **By year:** negative in 9 of 11 years. 2020 +0.010, 2026 +0.022, 2024 −0.096, 2025 −0.080.
- **Before costs, also negative:** −0.021 per basket in 2024–26 (entry 1 only: −0.014).
  - Costs are small in 2024–26: the median risk is $13, so the cost is 0.02R per trade.
  - **The problem isn't costs.**
- **The payoff shape as expected:** about 73% wins of +0.3R. But each loss with entry 2 costs about −2 to −3R, and that wipes out the wins.

## Controls (2024–26)
| | R per basket |
|---|---|
| Real setup (main) | −0.055 |
| **Random minutes in the trend, same geometry (mean of 20)** | **−0.021** (best +0.015) |
| Real setup, entry 1 only | −0.036 |
| Random minutes, entry 1 only | −0.011 |
| No trend filter (main) | −0.041 |

- **The 52% pullback is worse than a random minute** in the trend with the same distances: 90–95% of the random draws beat it.
- The trend filter barely changes anything.

## The full grid (72 cells, 2024–26)
- **Only 18 of 72 are positive,** all small. The best are cells with very few baskets: move ≥ 3 ATR with zigzag 0.5 has only 54 baskets in 3 years (+0.21 with a 0.5R target). Nothing was chosen from them.
- **Entry 2 (doubling) makes every configuration worse:** the mean over 2016–26 is −0.094 with it vs −0.047 without.
- **Variant B** (exiting together) raises the win rate to ~81% but doesn't improve the average.
- **Target 0.5R** is a little better than 0.3R in most cells, but still around zero or negative.

## Conclusion
- **The rules as described are negative,** before and after costs, in 2024–26 and over the whole history.
- **Doubling at 82% increases the tail losses without enough benefit.**
- The trader may be profiting from details not written here: how the move is chosen, the entry timing, or management.
- On their own, these rules don't have an edge, and they're worse than random entry points with the same distances.
