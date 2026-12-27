# Feature selection: one feature, or only the strongest? (2026-12-12)

**Code:** `python -m gold_ai.experiments.mp_featsel`. **Numbers:** `gold_ai/reports/mp_featsel.txt`.
Pools v1 candidates, monthly walk-forward W12, judged on 2024-01..2026-11 only. "Top 20%" = each month's 20% best predictions (no position cap). All candidates: −0.001R.

| Arm | IC | Top 20% R/trade | 2024 / 2025 / 2026 |
|---|---|---|---|
| v1 (current model) | −0.001 | +0.017 | −0.019 / +0.080 / −0.015 |
| v1 + min_since_ext_against | −0.001 | +0.011 | −0.025 / +0.068 / −0.013 |
| min_since_ext_against alone | +0.011 | +0.010 | −0.010 / +0.033 / +0.007 |
| Honest top-3 (picked each month on the past 12 months) | +0.003 | +0.028 | −0.028 / +0.053 / +0.064 |
| Honest top-5 | +0.008 | +0.022 | −0.028 / +0.051 / +0.047 |
| Honest top-10 | −0.011 | −0.002 | +0.003 / +0.005 / −0.017 |
| Hindsight top-5 (picked on 2024–26 itself) | +0.011 | +0.032 | +0.010 / +0.069 / +0.013 |
| Hindsight top-10 | +0.003 | +0.036 | +0.015 / +0.071 / +0.019 |

## Reading
1. **The one feature:**
   - Added to v1 it makes things slightly worse.
   - Alone it gives +0.010R in the top 20%.
   - Its 12-month IC was **negative** from 2023-08 to 2024-05 (−0.038 at the end of 2023) and only turned positive in mid-2024. Its "strength in 2024–26" is mostly hindsight.
2. **Keeping only the strongest:**
   - Honest top-3/5 is slightly better than v1 (+0.022 to +0.028 vs +0.017), but the gap is about one standard error (~0.01), and 2024 is still negative.
   - Top-10 is worse.
3. **What gets picked as "strongest":** nearly always room_atr, atr_rel, cost_risk, tgt_risk and range_rel. These are the volatility/stop-shape features that move the median, not the mean.
4. **Even with hindsight** (choosing on the test period itself), the best is +0.036R. The ceiling is low whatever the selection.

## Conclusion
- Fewer features doesn't fix it. **The information isn't there.** That's consistent with the ceiling tests.
