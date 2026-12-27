# Trend filter on zones v2 (result)

**Date:** 2026-12-11. **Code:** `python -m gold_ai.experiments.zones_trend`. **Full table:** `gold_ai/reports/zones_v2_trend.txt`.

## The filter
A trade is kept only if it goes in the direction of the trend at the decision minute:
- **H1:** slope of the hourly EMA50 over the last 6 hours.
- **H4:** slope of the 4-hour EMA50 over the last 24 hours.

It is applied on top of the same monthly-model predictions, with no retraining.

## Monthly model W6 (pred > 0.1)
| | Trades | R/trade | Total | Without the best 10 days | Positive days | Largest drawdown |
|---|---|---|---|---|---|---|
| **2024 → 2026/11**, no filter | 2312 | +0.032 | +75R | −36R | 47% | −49R |
| with H1 | 1261 | **+0.071** | +89R | **+6R** | 42% | −48R |
| with H4 | 1193 | **+0.078** | +93R | **+20R** | 45% | −42R |
| **Last 12 months**, no filter | 826 | +0.062 | +51R | −28R | 48% | −28R |
| with H1 | 444 | **+0.129** | +57R | −14R | 45% | −18R |
| with H4 | 424 | +0.082 | +35R | −26R | 47% | −19R |

## With the trend vs against it (2024 → 2026/11, R/trade)
| | With (H1) | Against (H1) |
|---|---|---|
| No model | +0.010 | −0.028 |
| Model W6 | +0.071 | −0.016 |
| Model W12 | +0.032 | 0.000 |

The same direction holds in all three: with-trend trades are better.

## Reading
- **The filter roughly doubles the profit per trade with W6,** with half the trades and about the same total profit.
- **Profit concentration got smaller, but did not go away:**
  - 2024–2026: without the best 10 days it turned slightly positive (+6R with H1, +20R with H4) instead of −36R.
  - Last 12 months: still negative without the best 10 days.
- **The share of positive days did not improve** (about 42–47%). This depends on the trade shape (target about 1.9R, 41% win rate), not on the filter.
- **The W12 model gains less,** and with H4 its last 12 months turned negative.
- **2018–2023 is still negative,** with or without the filter.
- **We have now tried 8 variants** (2 windows × 2 thresholds × 2 trends), so the best of them may be a bit inflated.
