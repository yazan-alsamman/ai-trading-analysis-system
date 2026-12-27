# Plan: a portfolio of four engines (2026-12-12)

## The engines (each as it is, with its own exit, 1R per trade)
1. **The no-target model:** as in `BOOK_NT_R50_PLAN.md`.
2. **$50 raw (partial):** as in `BOOK_NT_R50_PLAN.md`. A trade the model already took is counted once.
3. **LEVELS:**
   - the P1 book from `research/trials/out/t12_engine_trades.parquet`, column `r` (with costs);
   - **used only up to 2025-06-30, by the owner's decision.**
4. **Locked zones v2:** the trades of the locked runner `gold_ai/reports/zones_v2_forward_trades.csv` (from 2024-01).
- **Each trade is assigned to our trading day** (`tday` at the decision minute / entry).

## The windows
- **A = 2024-01 → 2025-06:** all four engines (the main for the question "does adding LEVELS and the zones help?").
- **B = 2024-01 → 2026-11:** model + $50 + zones (LEVELS not allowed after 2025-06).
- **C = 2019 → 2023:** model + $50 + LEVELS (for information; the zones start from 2024).

## Measures
- For each engine and for the portfolio:
  - R/trade, trades a day;
  - total, daily Sharpe, winning days, the best 10 days' share;
  - max drawdown, winning months;
  - by year.
- **The matrix of daily-profit correlations** between the engines.

## How we read it
- **Adding LEVELS and the zones is useful** if the four-engine portfolio (in A) and the three-engine one (in B) beat the model + $50 portfolio in the same window on the daily Sharpe, without raising the best 10 days' share.
