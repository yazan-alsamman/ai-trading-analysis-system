# Ceiling test: does information from other markets help? (2026-12-12)

**Code:** `python -m gold_ai.experiments.mp_xmkt`. **Numbers:** `gold_ai/reports/mp_xmkt.txt`.

## The new features (22), at the decision minute
- For silver, the dollar index (DXY), EUR/USD, USD/JPY, S&P 500 and Nasdaq: the move over 15, 60 and 240 minutes, in units of that market's own volatility, signed by the trade direction.
- Gold's move compared with silver and with DXY over 60 minutes.
- The 4-hour correlation of gold with DXY and with the S&P.
- **Bad ticks** removed, and every value at most 2 minutes old.
- **Leak test passed:** cutting the data at two dates didn't change any feature before the cut (151k and 175k candidates).

## Results (IC; the ceiling = CV by weeks inside the period, average of 3 shuffles)
| | 2024–26 ceiling | 2018–23 ceiling | 2024–26 walk-forward |
|---|---|---|---|
| Current features | 0.019 (±0.008) | 0.050 | −0.001 |
| **+ other markets** | **0.013** | **0.042** | 0.002 |
| + other markets shuffled (placebo) | 0.017 | 0.050 | — |

- **Other markets don't raise the ceiling. They lower it slightly** (they add noise), and they're no better than the placebo.
- On its own, no feature from the other markets has an IC above 0.026, and none is stable across the two periods.
- **Note:** the current features' ceiling in 2024–26 is 0.019 on average over 3 shuffles. The earlier 0.035 was from a single shuffle. So the ceiling itself is small and noisy.

## Conclusion
- **Other markets' information adds nothing to these candidates.** This matches the earlier E6 result (no information from multiple markets).
- This idea is closed.
