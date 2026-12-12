# Oracle on BOOK5 + TRIAD trades (2026-12-12)

- **Question:** if each day we kept only the best 5 / 10 of the trades the book actually took (future known), what would it look like?
- **Upper bound only — never achievable live.** Per-trade R unweighted (no book risk weights). Code `gold_ai/experiments/oracle_book.py`; numbers `gold_ai/reports/oracle_book.csv`, `oracle_book_engines.csv`.
- **Trades:** the 8 engines' trades as in `trend_filter.trades` (MODEL, $50, ZONES, LEVELS, COMP, T_LEVELS, T_TREND, T_SWARM).
  - B 2025-07 → 2026-11-05: 10,520 trades, 26.3 a day.
  - A 2019–23 (engines that existed: MODEL, $50, LEVELS, COMP, T_LEVELS, T_TREND): 21,462 trades, 15.6 a day.
- Random = 5 / 10 random trades a day from the same trades (mean of 20 draws).

## B 2025-07 → 2026-11

| | trades/day | R/trade | win % | total R | daily Sharpe | winning days | best 10 days | max DD | months + |
|---|---|---|---|---|---|---|---|---|---|
| All book trades | 26.3 | +0.216 | 45% | +2,270 | 3.54 | 47% | 47% | −194 | 15/17 |
| Random 5 | 4.9 | +0.195 | 44% | +382 | 2.95 | 48% | 51% | −56 | |
| Random 10 | 9.3 | +0.201 | 44% | +748 | 3.31 | 48% | 45% | −93 | |
| **Oracle top 5** | 4.9 | **+1.59** | **83%** | +3,116 | 16.1 | 85% | **10%** | −12 | 17/17 |
| **Oracle top 10** | 9.3 | **+1.11** | **72%** | +4,138 | 12.2 | 74% | **13%** | −32 | 17/17 |

## A 2019–23

| | trades/day | R/trade | win % | daily Sharpe | best 10 days | months + |
|---|---|---|---|---|---|---|
| All book trades | 15.6 | +0.002 | 40% | 0.05 | (total ≈ 0) | 32/60 |
| Random 5 | 4.6 | +0.038 | 42% | 0.67 | 84% | |
| **Oracle top 5** | 4.6 | **+1.00** | **74%** | 11.4 | 5% | 60/60 |
| **Oracle top 10** | 8.2 | **+0.57** | **61%** | 7.5 | 8% | 57/60 |

## Buy / sell and trend (share of trades, and R/trade)

| B | buy share | R buy | R sell | with H4 trend share | R with | R against | with D1 trend share | R with | R against |
|---|---|---|---|---|---|---|---|---|---|
| All | 58% | +0.28 | +0.13 | 67% | +0.28 | +0.08 | 61% | +0.31 | +0.06 |
| Oracle top 5 | 55% | +1.61 | +1.57 | 66% | +1.71 | +1.37 | 62% | +1.74 | +1.35 |
| Oracle worst 5 | 57% | | | 66% | | | 62% | | |

- In A: all trades with H4 +0.03 vs against −0.07; buys −0.004, sells +0.01. Oracle top 5: 55% buys, 68% with H4 — same as all trades.

## What it says
1. **The gap is huge:** the book averages +0.22R (B) but its best 5 a day average +1.59R. All the possible gain is in *choosing inside the day*, not in finding new trades.
2. **Concentration disappears under the oracle:** best 10 days drop from ~47% to ~10% of profit. The book's concentration comes from taking many mediocre trades, not from a lack of good trades on most days.
3. **Buy vs sell:** on average buys are better in 2025–26 (+0.28 vs +0.13), but the best trades of each day are split like all trades (55% buys) and earn the same. Direction does not decide which trades are the best.
4. **Trend:** on average, with-trend trades are much better (B +0.28 vs +0.08; A +0.03 vs −0.07). But the share of with-trend trades is the **same** among the best 5 and the worst 5 of each day (~66%). So the trend raises the average, but does not tell the best trades of a day from the worst ones.
5. **Not every day has 5 winners:** median 8 winning trades a day; 31% of days have fewer than 5, so the oracle top 5 still includes losers (10th percentile −1.0R). 31% of top-5 picks are ≥ 2R — the best trades are the long runners.
6. **Engines in the oracle (B):** $50, MODEL, ZONES, COMP are over-represented; T_TREND and T_SWARM under-represented (T_TREND 21% of trades → 13% of top 5).
7. Overlap: 4.6% of top-5 picks are the same minute+side from two engines; 15% share a 15-min window and side.
