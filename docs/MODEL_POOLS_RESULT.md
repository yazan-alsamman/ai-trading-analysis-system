# Result: one monthly model on top of the candidate pools (2026-12-12)

- **The plan:** `gold_ai/plans/MODEL_POOLS_PLAN.md` (sha 330b0f22…), frozen before training.
- **Code:** `mp_data.py` (candidates + exit + label), `mp_features.py` (features + leakage tests), `mp_train.py`, `mp_eval.py`.
- **Numbers:** `gold_ai/reports/model_pools_eval.csv`, `model_pools_random.csv`.
- **Candidates:** 198,295 (71 a day): POOL16 + DIP8 + X6 + round $50 with a retouch + the composite strategy.
- **Exit:** 1.25 ATR inside the band + partial at the dynamic target. **Label:** net R clipped to [−1.5, 3].
- **Leakage tests passed:**
  - cutting the data at 2025-03-14 didn't change any feature for the candidates before it;
  - the family's recent performance matched a brute-force calculation on 300 random samples.

## The conditions written before training (2024-01 → 2026-11), main rule W12, top 20%, at most 5 open
| Condition | Result | |
|---|---|---|
| Beats random selection from the same candidates | **+0.030** vs. −0.006 (mean of 50 draws; sd 0.012); **no random draw reached the model** | ✔ |
| Positive after costs | +0.030R/trade, **+130R** | ✔ |
| Positive in two of three years | 2024: **−0.019** · 2025: **+0.078** · 2026: **+0.046** | ✔ |

## The full picture
| | A day | R/trade | Winning days | Profit from the best 10 days | Daily Sharpe | Max drawdown | Buys | R buys / sells |
|---|---|---|---|---|---|---|---|---|
| **Model (main) 2024–26** | 6.0 | **+0.030** | 46.6% | 127% | 0.50 | −92R | 54% | +0.071 / −0.020 |
| Model (main) 2018–23 | 6.2 | −0.036 | 45.2% | | −0.72 | −413R | 55% | −0.052 / −0.016 |
| Random same count 2024–26 | 9.2 | −0.006 | 47.8% | | −0.20 | | | |
| Random same count 2018–23 | 9.4 | −0.059 | 41.9% | | −1.92 | | | |
| All candidates raw 2024–26 | 75 | −0.001 | 45.8% | | −0.05 | | | |
| **Round $50 raw only 2024–26** | 1.6 | **+0.075** | 47.3% | 60% | **1.42** | −32R | 53% | +0.067 / +0.084 |

**For information (not used to choose):**
- W12 top 10%: +0.050, 2.1/day.
- W24 top 20%: +0.028.
- W24 prediction > 0: +0.024, 13.9/day, winning days 48%, Sharpe 0.70, the best 10 days = 83% of the profit.
- W6 is weaker than W12 and W24.

**By pool (main rule, 2024–26):** DIP8 +0.030 (2,674 trades) · X6 **+0.076** · STRONG +0.071 · POOL16 **−0.019**.
**The strongest families:** zscore_dip, down_streak, failed_break, autocorr_switch, r50_retouch, jpy_haven.
**The weakest:** vwap_dip, drop_from_high, orb_london, lvl_pivot.
**Months:** 21 of 35 winning.

## The honest reading
1. **The model learned something real:**
   - it beats random selection from the same candidates by about 3 standard deviations in 2024–26;
   - it beats it in 2018–23 too (−0.036 vs. −0.059), even though there the cost makes everything negative.
   - It passed the conditions we wrote before seeing any result.
2. **But it isn't yet what the owner wants:**
   - 2024 is negative.
   - The daily Sharpe is 0.5 only.
   - The winning days are 47%.
   - **The profit is still concentrated:** the best 10 days give more than the whole total.
3. **The buy bias didn't completely go away** (+0.071 buys vs. −0.020 sells), even though the direction isn't a feature.
   - The reason: directional features like the daily trend favor buys when gold is rising.
   - But the correlation with gold's daily move is low (0.05).
4. **Raw round $50 on its own is still better on the daily Sharpe** (1.42 vs. 0.50) and on the drawdown, with fewer trades.
