# Combining LEVELS with zones (details)

**Date:** 2026-12-11. **Period:** 2019 to 2025-06-30 only (LEVELS' clean period, as agreed; nothing after it was touched for LEVELS).
**Code:** `python -m gold_ai.experiments.combo_levels_zones`. **Full numbers:** `gold_ai/reports/combo_levels_zones.txt` and `.json`.

- **Zones:** v2, 6-month model (pred > 0.1), H1 trend filter, base exits. At most 3 open at once, 1R per trade.
- **LEVELS:** the T12 book as written. Each trade risks 1R or 2R.
- **Combined:** both engines on one account. Each trade keeps its own risk, with no extra cap.

## 2024 → 2025/6 (381 trading days): the period both engines are positive
| | Zones | LEVELS | **Combined** |
|---|---|---|---|
| Trades | 692 | 334 | **1026** |
| Trades per day | 1.8 | 0.9 | **2.7** |
| Days with at least one trade | 71% | 38% | **81%** |
| R per trade | +0.043 | +0.094 | +0.059 |
| Win rate | 40% | 51% | 43% |
| Average win / average loss | +1.55 / −0.96 | +1.14 / −0.99 | +1.39 / −0.97 |
| Profit factor | 1.08 | 1.19 | 1.11 |
| **Total** | +29.7R | +27.1R | **+56.8R** |
| Per year | +19.7R | +17.9R | **+37.6R** |
| **Daily Sharpe** | 0.58 | 0.59 | **0.79** |
| Sortino | 1.12 | 0.67 | **1.52** |
| Positive days (of trading days) | 41% | 52% | 45% |
| Positive months | 56% | 50% | 56% |
| Best day / worst day | +8.5 / −6.7 | +20.1 / −8.1 | +25.3 / −8.4 |
| Without the best 10 days | −38.8R | −46.7R | −45.7R |
| Largest drawdown | −35.8R | −27.9R | −44.7R |
| Longest run of losing days | 12 | 6 | 12 |
| Most risk open at once | 3R | 6R | **8R** |
| Buys | 58% | 67% | 61% |

- **Daily correlation:** 0.09. Monthly correlation: 0.13.
- **Days both engines traded:** 109. On those days, both lost on the same day 32% of the time.
- **Days with opposite directions:** 21.

### Monthly (R)
| Month | Zones | LEVELS | Combined |
|---|---|---|---|
| 2024-01 | +15.6 | +1.1 | +16.7 |
| 2024-02 | −1.3 | +1.1 | −0.3 |
| 2024-03 | +7.0 | +31.3 | +38.4 |
| 2024-04 | +4.7 | +11.7 | +16.4 |
| 2024-05 | −3.2 | +6.8 | +3.6 |
| 2024-06 | −5.7 | −5.8 | −11.5 |
| 2024-07 | +11.7 | −10.8 | +1.0 |
| 2024-08 | −2.7 | +7.9 | +5.2 |
| 2024-09 | +6.9 | +5.7 | +12.7 |
| 2024-10 | +0.2 | −3.3 | −3.1 |
| 2024-11 | +10.9 | +2.3 | +13.3 |
| 2024-12 | −0.3 | −5.4 | −5.7 |
| 2025-01 | +5.0 | −1.2 | +3.8 |
| 2025-02 | +2.6 | −6.3 | −3.7 |
| 2025-03 | −15.3 | −4.7 | −20.0 |
| 2025-04 | +14.9 | −3.2 | +11.7 |
| 2025-05 | −9.0 | +3.4 | −5.6 |
| 2025-06 | −12.3 | −3.6 | −15.9 |

## By year (R)
| | Zones | LEVELS | Combined |
|---|---|---|---|
| 2019 | −42.5 | +26.1 | −16.3 |
| 2020 | −59.4 | +75.2 | +15.8 |
| 2021 | −47.4 | +74.5 | +27.2 |
| 2022 | +13.7 | +48.6 | +62.3 |
| 2023 | −3.8 | +51.1 | +47.2 |
| 2024 | +43.8 | +49.2 | **+93.0** |
| 2025 (to June) | −14.1 | −17.9 | −32.0 |

## Reading
- **When both engines have an edge (2024), combining works:**
  - Sharpe goes up from about 0.58 to 0.79 and Sortino from 1.1 to 1.5.
  - Profit is close to double, and you trade on 81% of days instead of 38–71%.
- **When one engine has no edge (2019–2023 for zones), combining hurts:** the total drops from +274R (LEVELS alone) to +135R.
- **The first half of 2025 was bad for both at once** (March and June). The correlation is low, but that does not mean they never lose together.
- **Profit concentration is still there in the combination:** without the best 10 days it is negative.
- **Combined, up to 8–9R can be open at once.** Risk per R has to be sized for that (for example, 0.25% per R means up to about 2.25% open).
