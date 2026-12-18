# Sub-engine v2: full evaluation on DEV (2021-01 → 2025-06) (2026-12-13)

- **What:** the v2 book (31 engines that passed the gate) rebuilt trade by trade from the saved step-3 scores and choices, exactly as `sub_step45`. **DEV only, in-sample for every choice. TEST not touched.**
- **Reproduction:** Sharpe 2021-07 → 2025-06 = 1.395 and best-10-days 64.3%, same as `sub_step5_book_dev.csv`.
- Code `gold_ai/experiments/sub2_dev_eval.py` (run with `SUBV=2`); numbers `gold_ai/reports/sub2_dev_eval/` (engines.csv, per_day.csv, by_year.csv, months.csv, book.csv, trades.parquet, log.txt).
- Book = monthly equal-risk weights (plan). "Pooled" = all trades, unweighted.

## The book
| | value |
|---|---|
| Trades | 27,567 (2021-01 → 2025-06) |
| **Trades a day** | mean 23.5, median 17, p10 6, p90 49, max 136 |
| Days by count | 0: 1% · 1–3: 2% · 4–7: 11% · 8–15: 32% · 16+: 54% |
| Engines active a day | 10 on average (of 31) |
| R/trade (pooled) | +0.064; median −1.0; win 39%; avg win +1.60, avg loss −0.92; PF 1.11; 10% of trades ≥ 2R |
| Daily Sharpe | 1.16 full DEV; **1.40 on 2021-07 → 2025-06** (plan window) |
| Winning days | 40% |
| Best 10 days | 76% of profit (full DEV); 64% (plan window). **Without the 10 best days: Sharpe 0.62** |
| Months + | 33/54; worst month −186 (2021-05), best +238 (2021-02) |
| Max drawdown | −363 book units = −1.33 × annual vol |

## By year
| | Sharpe | trades/day | R/trade | win % |
|---|---|---|---|---|
| 2021 | 0.31 | 22.2 | −0.010 | 36% |
| 2022 | 0.08 | 21.3 | +0.014 | 39% |
| 2023 | 1.95 | 21.4 | +0.104 | 42% |
| 2024 | 1.89 | 26.6 | +0.098 | 39% |
| 2025 H1 | 2.98 | 28.6 | +0.129 | 40% |

## Where the profit comes from
- **Busy days carry everything:** days with 16+ trades (54% of days) make 111% of the profit; days with 1–15 trades lose (−122 together). The book wins on big trending days when many engines fire.
- **Trend:** with the H4 trend 68% of trades, +0.100R; against −0.015R.
- **Side:** buys 53%, +0.085R; sells +0.040R.
- **Session (UTC entry):** Asia 41% of trades +0.046 · London 29% +0.077 · NY 13–17 18% +0.102 · late 12% +0.036.
- **Weekday:** Tuesday −0.03R/trade (−25 book R); Monday best (+0.19).
- **Source group (R/trade):** ZONES +0.16, MODEL +0.085, $50 +0.084, LEVELS +0.066, T_TREND +0.065, T_SWARM +0.042.
- **Biggest engines by count:** T_SWARM:TIMEGRID 4.6/day (+0.003R, Sharpe 0.02), T_SWARM:DAYEXT 2.1/day (+0.015), T_SWARM:NEAR-INV 1.6/day (+0.13), T_TREND 1.5/day (+0.065). TIMEGRID is 20% of all trades and adds almost nothing.
- **Most correlated pairs:** NEAR-INV ↔ T_TREND 0.75, NEAR-INV ↔ TIMEGRID 0.61.

## Per engine (DEV, sorted by Sharpe; R/trade, trades/day, Sharpe, best-10-days share)
See `engines.csv`. Strongest: $50 r50_retouch (0.94/day, +0.084, 1.10), MODEL r50_retouch (0.57, +0.198, 1.06), LEVELS break_ROUND (0.43, +0.136, 0.91), MODEL zscore_dip_trend (0.44, +0.20, 0.81). Weakest still in the book: TIMEGRID (0.02), rsi_dip_trend (0.04), break_ASIA (0.08), DAYEXT (0.13); for these the best 10 days are > 100% of their profit.

## Reading
1. **The numbers are in-sample:** every engine, combo, threshold and the gate were chosen on DEV. The honest number is TEST.
2. **Strong recent years, weak start:** 2021–22 near zero; 2023–25 H1 strong. Same shape as the reference books.
3. **Many trades, low hit rate:** 23 trades a day, 39% winners, median trade −1R; the edge is in the 10% of trades that reach 2R+.
4. **Concentration is the weak point:** profit is the big busy days; without the best 10 days Sharpe falls from 1.40 to 0.62. This conflicts with the owner's goal (profit spread over the year).
5. **Dead weight:** TIMEGRID, DAYEXT, rsi_dip_trend, break_ASIA add trades but almost no edge.
