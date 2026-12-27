# Trade management on zones v2 (result)

**Date:** 2026-12-11. **Code:** `python -m gold_ai.experiments.zones_manage`. **Full table:** `gold_ai/reports/zones_v2_manage.txt`.

## Rules (same entries, stops and targets; only the exit changes)
- **base:** stop, target, or end of day.
- **half:** at +1R, close half the position and move the stop on the rest to the entry price.
- **be:** at +1R, move the stop to the entry price only.
- **t1:** fixed target at +1R.

The minute rules are conservative: if the stop and +1R happen in the same minute, the stop comes first.
**Checks:**
- The base re-simulation matches the original exactly (difference 0).
- One half trade checked by hand (+1R, then target): r = 1.023, correct.
- One be trade checked by hand (+1R, then back to the entry): r = −0.013, correct.

## Model W6 + H1 trend
| | R/trade | Win rate | Total | Sharpe | Positive days | Without best 10 | Max drawdown |
|---|---|---|---|---|---|---|---|
| **2024 → 2026/11** base | **+0.071** | 41% | **+89R** | **0.89** | 42% | +6R | −48R |
| half | +0.042 | 52% | +53R | 0.71 | 47% | −7R | −41R |
| be | +0.060 | 35% | +76R | 0.85 | 39% | −5R | −39R |
| t1 | +0.021 | 52% | +27R | 0.40 | 45% | −21R | −43R |
| **Last 12 months** base | **+0.129** | 44% | **+57R** | **1.53** | 45% | −14R | −18R |
| half | +0.088 | 53% | +39R | 1.49 | 51% | −10R | **−13R** |
| be | +0.109 | 37% | +49R | 1.50 | 42% | −17R | −16R |
| t1 | +0.064 | 53% | +28R | 1.22 | 50% | −11R | −11R |

## Reading
- **Closing half at +1R makes winning trades go from 41% to 52%,** and positive days rise by 5 to 6 points, with a smaller drawdown.
- **But it cuts the total profit by 35 to 40%,** and Sharpe stays about the same or drops. The big profits come from the trades that run to the next level, and cutting them costs more than it saves.
- **Concentration did not go away with any rule.** The profit depends on the days when the market moves strongly in one direction, and the trade shape does not change that.
- **be and t1 are worse than base** on most measures.
- **Without a model, none of the rules make a profit.**
- **Best so far: base + model W6 + H1 trend.** **half** is a reasonable alternative for a smoother curve, at a lower profit.

## Session check (best setup: W6 + H1 trend, base)
**Code:** `python -m gold_ai.experiments.zones_session`. **Table:** `gold_ai/reports/zones_v2_session.txt`.

| R/trade | 2018–2023 | 2024–2025/6 | 2025/7–2026/11 | Last 12 months |
|---|---|---|---|---|
| Asia 00–03 | −0.18 | **+0.15** | +0.07 | −0.02 |
| London 03–08 | −0.12 | +0.02 | +0.22 | +0.27 |
| NY am 08–12 | −0.08 | +0.03 | +0.19 | +0.15 |
| NY pm 12–17 | −0.14 | −0.04 | +0.04 | +0.04 |
| Evening 17–24 | −0.08 | +0.04 | +0.02 | +0.12 |

- **Asia was the best session in 2024–2025/6.** Removing it cuts that period from +30R to +11R, and only improves the last 12 months a little. The −0.19 we saw earlier was without the trend filter.
- **No session is weak in every period,** so removing any of them is not justified. **Decision: no session filter.**
