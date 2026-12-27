# Zones v2s: a truly structural stop, no minimum (result)

**Date:** 2026-12-11. **Data:** M1 from 2016 to 2026-11-05.
**Code:** `python -m gold_ai.experiments.zones_struct` then `python -m gold_ai.experiments.zones_model v2s`.
**Output:** `gold_ai/reports/zones_v2s.txt` and `zones_v2s_summary.csv`.

## What changed from v2
**One thing only:** the 1 ATR_H1 minimum stop is gone. The stop sits exactly where the structure is: beyond the touch wick or the zone, plus 0.2 ATR.
- Bounce: beyond the far side of the zone and the touch wick.
- Break: beyond the near side of the zone.
- Everything else is the same as v2: the levels, the zones, the 30-minute confirmation, the target, the costs, the forced exit, and the same monthly model.
- One trade was dropped: the price was already beyond the stop at the fill.

## The stop became small
- Median stop: **$1.58, or 0.37 ATR** (v2: $4.09).
- Median cost: **0.21R per trade** (p90: 0.49R).
- Median reward/risk: 4.3. But the target is reached only 13–16% of the time; 76–83% of trades are stopped out.

## The numbers (net R per trade)
| | 2018–2023 | 2024–2025/6 | 2025/7–2026/11 | Last 12 months |
|---|---|---|---|---|
| v2, all trades | −0.110 | +0.005 | −0.042 | −0.036 |
| **v2s, all trades** | −0.278 | −0.067 | −0.148 | −0.153 |
| v2, model W6 pred > 0.1 | −0.124 | +0.018 | +0.048 | **+0.062** |
| **v2s, model W6 pred > 0.1** | −0.222 | −0.065 | +0.011 | **−0.054** |

- Last 12 months (v2s, W6 pred > 0.1): 549 trades, −29.7R, Sharpe −0.65. v2 over the same months: +51.2R, Sharpe 1.08.
- The model's IC jumped to 0.25. **This is not direction skill:** the model is learning that a tiny stop loses more to costs, and avoids it.

## Why it got worse: since 2024, all trades, by stop size
| Stop | Trades | Net | Before costs | Cost | Target hit |
|---|---|---|---|---|---|
| < $1 | 142 | −0.04 | +0.21 | 0.25 | 13% |
| $1–2 | 1,370 | −0.13 | +0.01 | 0.14 | 13% |
| $2–3 | 1,033 | −0.14 | −0.05 | 0.09 | 16% |
| $3–5 | 1,566 | −0.15 | −0.09 | 0.06 | 17% |
| > $5 | 2,227 | −0.06 | −0.03 | 0.03 | 19% |

1. **Costs:** with a $1–2 stop, costs take 0.14R per trade.
2. **Even before costs, a stop right behind the structure is negative** from $2 upward. The price often pokes just past the wick or the zone, takes the stop, and then carries on. In v2 the 1 ATR minimum was keeping the stop beyond this sweep. That is why it was better, not because of luck.

## Conclusion
- The tight structural stop is worse than v2 in every period. **v2 stays the best.**
- **What is worth trying instead (the next idea):** a structural stop **with room for the sweep**. That is, beyond the wick by a larger margin (for example 0.5 ATR instead of 0.2), and no fixed minimum.
