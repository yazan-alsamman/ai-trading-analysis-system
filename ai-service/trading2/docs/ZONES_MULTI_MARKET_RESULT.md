# The zones engine on 11 markets (result)

**Date:** 2026-12-11. **Code:** `python -m gold_ai.experiments.zones_multi`, then `python -m gold_ai.experiments.zones_multi_report`. **Numbers:** `gold_ai/reports/zones_multi.txt`.

**Setup:** exactly gold's, with nothing re-tuned per market: v2 zones, a 6-month model with pred > 0.1, H1 trend, base exits, at most 3 open trades per market. Each market's model learns only from its own trades.

**Markets and data:**
- **The markets:** silver, EURUSD, GBPUSD, USDJPY, USDCAD, USDCHF, USDSEK, NAS100, S&P 500, Bitcoin, through 2026-11-05. The data is from the owner's files, read in place.
- **Costs** (assumed, not measured per market):
  - The bar's spread + 15% safety.
  - Commission: 0.007% of the price for FX and 0.003% for silver. Nothing for indices and Bitcoin.
- **Checks:**
  - The pipeline gives exactly the gold result (25,120 trades; +0.071 and +0.129).
  - One silver trade checked by hand: correct.

## A data problem we found (important)
- **The NAS100, S&P and silver data before 2023 has many wrong ticks.** One-minute bars with huge ranges, 1–8 times a day, against 0.2 a day after 2024.
- **The model learned them:**
  - IC 0.27, against 0.01 for gold.
  - "Profit" of +0.4 to +0.9R per trade in 2018–2022.
  - The feature that gave it away is the price's position within the day's range: correlation −0.28 to −0.52 before 2023, and −0.03 after 2024.
- **After cutting the abnormal wicks** the IC is still 0.16. The signal stops completely in 2023 in all three markets at once. **That's a change in the data, not a real edge,** so the results before 2023 for these markets are not trustworthy.

## Result 2024 → 2026/11 (the clean period, R per trade after costs)
| Market | Trades | R/trade | Cost as % of the stop |
|---|---|---|---|
| **Gold** | 1261 | **+0.071** | 7% |
| S&P 500 | 828 | −0.046 | 11% |
| USDJPY | 829 | −0.119 | 10% |
| NAS100 | 1021 | −0.133 | 4% |
| Silver | 565 | −0.142 | 33% |
| GBPUSD | 646 | −0.159 | 11% |
| Bitcoin | 885 | −0.163 | 25% |
| EURUSD | 587 | −0.207 | 12% |
| USDCHF | 421 | −0.286 | 20% |
| USDCAD | 541 | −0.313 | 14% |
| USDSEK | 0 | — | 58% (spread too high) |

**Portfolio 2024–2026/11:**

| | Total | Sharpe |
|---|---|---|
| Gold only | +89R | 0.82 |
| All 11 markets | −922R | −3.35 |

## Decision
**The zones engine's edge is specific to gold.** It does not carry over to any other market in the recent period. Even where costs are low (NAS100: 4% of the stop), the result is negative. So the problem is not cost; the idea itself does not work there. Do not continue with "the same engine on other markets".
