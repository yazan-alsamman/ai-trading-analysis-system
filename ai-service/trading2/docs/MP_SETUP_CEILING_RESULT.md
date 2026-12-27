# Ceiling test: the setup ("identity card") features of plan v2 (2026-12-12)

**Requested by the main session (owner's approval).** Code: `mp_setup.py` + `mp_v2.py build` (the main session's, unchanged) and `python -m gold_ai.experiments.mp_setup_diag` (mine). Numbers: `gold_ai/reports/mp_setup_diag.txt`.

## Building and checking
- `mp_v2 build`: 26 features written to `datasets/model_pools_v2/setup.parquet`.
  - Missing: tv15_rel 0.3%, the rest ~0.
- **Cut leakage test:** 2,340 candidates before 2025-03-14 12:00. Result: **changed: none** ✔.
- **Zigzag hand check against M5 bars** (600 rows, 300 random candidates since 2024, both scales). **All 600 passed:**
  - the pivots are M5 closes, before the decision minute;
  - the leg's end = its extreme, and its start = the opposite extreme;
  - a completed leg reversed by more than k×ATR before the decision;
  - imp and pb_min match the file.

## Results (IC = monthly Spearman with net R)
| | 2024–26 | 2018–23 |
|---|---|---|
| Ceiling, v1 features (CV by weeks, average of 3 shuffles) | 0.019 (±0.008) | 0.050 |
| **Ceiling, v1 + setup** | **0.022** (±0.013) | **0.053** |
| Ceiling, v1 + setup shuffled (placebo) | 0.014 | 0.050 |
| Walk-forward W12, v1 | −0.001 | 0.035 |
| **Walk-forward W12, v1 + setup** | **0.001** | **0.042** |

- **2024–26:** the ceiling rises 0.003, inside the noise (sd 0.013). The walk-forward stays ~0 (0.0008).
  - **It doesn't pass either condition:** the ceiling isn't clearly above 0.035, and the walk-forward isn't above 0.001.
- **2018–23:** a small but consistent rise. Ceiling +0.003 (sd 0.0005), walk-forward +0.007.
  - So the features carry a little information about the old market, not the current one.
- **Note:** the 0.035 ceiling figure was from a single shuffle. The average of 3 shuffles for v1 is 0.019.

## The features on their own
- **Only 3 are stable in sign across the two periods,** with |IC| > 0.01:
  - tv15_60 (−0.037 / −0.040)
  - z10_imp_min (−0.034 / −0.028)
  - z10_speed_ratio (−0.013 / −0.013)
- **But they change the shape of the outcome (the median), not its mean.**
  - The mean R across the quintiles is nearly flat (e.g. tv15_60 in 2024–26: 0.000 / −0.002 / −0.021 / +0.009 / +0.009).
  - Same pattern as the v1 volatility features.
- The largest in 2024–26: min_since_ext_against (+0.051, mean rising from −0.015 to +0.048 across the quintiles). But in 2018–23 it's ~0 (−0.002), so it isn't stable.

## Conclusion
- The identity-card features **don't add usable information in the current market.**
- Expected from training v2: little or no improvement in 2024–26.
