# Zones v2: bigger zones and a bigger stop (result)

**Date:** 2026-12-11. **Data:** M1 from 2016 to 2026-11-05.
**Code:** `python -m gold_ai.experiments.zones_build v2` then `python -m gold_ai.experiments.zones_model v2`.

## What changed from v1
- **Levels:** previous day, previous week, and H4 swing highs and lows (the last 4 within 10 days) only.
- **Zones:** a cluster gap of 0.5 ATR, and a single strong level counts as a zone.
- **Stop:** beyond the wick or the zone plus 0.2 ATR, with a minimum of 1 hourly ATR (96% of trades hit this minimum).
- **Target:** the next level, at least 1 ATR past the zone (median about 1.9R).
- **Unchanged:** the same reaction confirmation, the same costs, and the same monthly model.

## The numbers (R per trade, after costs)
| | 2018–2023 | 2024–2025/6 | 2025/7–2026/11 | Last 12 months |
|---|---|---|---|---|
| All trades, no model | −0.11 | +0.005 | −0.04 | −0.04 |
| Model W12, pred > 0 | −0.13 | +0.03 | +0.006 | +0.008 |
| Model W12, pred > 0.1 | −0.14 | +0.03 | +0.007 | +0.036 |
| Model W6, pred > 0 | −0.13 | +0.03 | +0.041 | +0.038 |
| Model W6, pred > 0.1 | −0.12 | +0.02 | +0.048 | +0.062 |

- **Last 12 months, W6 pred > 0.1:** 826 trades (about 3.3 a day), +51R, daily Sharpe 1.08, 69% of months positive, largest drawdown −28R.
- **Before 2024, every year is negative.** Since 2024 all four models are positive, and the model adds +0.05 to +0.09R per trade over trading everything.
- **The model's IC is small (about 0.01).** Most of the gain comes from the larger stop and from the market having changed since 2024.
- **4 model variants were tried.** The best one may have come out ahead by luck. Without leaning on the best, the safest reading is "small positive since 2024".
