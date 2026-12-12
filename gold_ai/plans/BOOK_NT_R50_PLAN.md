# Plan: a portfolio of the no-target model + round $50 (2026-12-12)

## The two engines
1. **The no-target model:**
   - exactly as in `MODEL_POOLS_NOTARGET_PLAN.md` (candidates, features, W12 seeds 1,2,3, top 20%, at most 5 open);
   - stop 1.25 ATR with no target.
   - Its trades are taken as they are from `preds_notarget.parquet`.
2. **Round $50 with a retouch, raw:**
   - all signals from `r50_retouch_S2T2.parquet` that pass `entries_ok`;
   - stop 1.25 ATR inside the band;
   - **exit = half at the dynamic target + the rest trailing (partial)**, the same exit the earlier result was measured on (Sharpe 1.4).
   - For information: the same signals with no target.
- **If the same minute and direction appears in both engines,** the trade is counted once (the model's).
- **Weights:** 1R per trade for each engine (the main). For information: $50 at 2R.

## Measures (2024-01 → 2026-11 main; 2018–2023 shown)
- For each engine on its own and for the portfolio:
  - R/trade, trades a day;
  - daily Sharpe, winning days, the best 10 days' share;
  - max drawdown, winning months;
  - by year.
- **The correlation of daily profit** between the two engines.

## How we read it
- **The portfolio is better** if its daily Sharpe beats the best of the two engines on its own, and the best 10 days' share doesn't go up.
