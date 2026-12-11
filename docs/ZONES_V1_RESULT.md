# Zones v1: confluence zones + monthly-retrained model (result)

**Date:** 2026-12-11. **Data:** M1 from 2016 to 2026-11-05 (the owner approved opening the locked months up to 2026-11).
**Code:** `gold_ai/experiments/zones_build.py` (zones and trades), `gold_ai/experiments/zones_model.py` (monthly model).

## The idea
- **Zones:** levels from several sources: the previous day, the previous week, the Asia and London sessions, H4 and H1 swing highs and lows, and round numbers. Where two or more cluster together, that is a zone.
- **Entry after a reaction:** price touches a zone, then we wait (up to 30 minutes):
  - a candle closes back out = bounce;
  - a candle closes through the far side = break.
- **The stop beyond the zone or the wick (minimum 0.5 of the hourly ATR).** **The target is the next level, or 2R if none.** Exit at the end of the day.
- **The model:** LightGBM, retrained every month on the last 12 (or 6) months, then trading a month it has not seen.

## The numbers (net after costs, R per trade)
| | 2018–2023 | 2024–2025/6 | 2025/7–2026/11 | Last 12 months |
|---|---|---|---|---|
| All trades, no model | −0.19 | −0.07 | −0.05 | −0.05 |
| Model W12, pred > 0.1 | −0.19 | −0.03 | −0.06 | −0.04 |
| Model W6, pred > 0.1 | −0.21 | −0.03 | −0.10 | −0.08 |

- The model's IC is about 0.035 (58% of months positive). That is better than the old engine (0.01), but not enough.
- Every year is net negative. Before costs it is close to zero. The cost of a 0.5 ATR stop is about 0.1 to 0.15R per trade.
- Trading with the trend (H1 EMA50 slope) is better in most years. 2025 is positive (+0.01 bounce, +0.14 break), but 2026 is back to negative.

## Hand check
4 random trades checked minute by minute: the touch, the confirmation, the entry price, the stop and its minimum, the target, and the exit (stop, or forced exit at 16:30/16:45 NY). All correct.
