# Plan: the model's weight in the four-engine portfolio (2026-12-12)

**The question:** does a smaller weight for the no-target model improve the portfolio's daily Sharpe?
- **The idea came after seeing** that $50 + zones + LEVELS without the model gave Sharpe 1.61.

## The engines
- As in `BOOK4_PLAN_v2.md` (LEVELS through 2026-11).
- $50, zones and LEVELS always at 1R per trade.

## The model's weight
- **The choices:** 0, 0.25, 0.5, 0.75, 1.
- **The main (adaptive):** at the start of every month, choose the weight that gives the highest daily Sharpe for the portfolio over the 12 months before the month (completed days only).
  - If fewer than 120 trading days are available → weight 1.
  - On a tie → the larger weight.
- **For information:** each fixed weight on its own over the same window.

## The windows
- **Main: 2024-07 → 2026-11** (so that the choice has enough history from 2024).
- 2024-01 → 2026-11 also shown.

## How we read it
- **The adaptive weight is useful** if its daily Sharpe beats the fixed weight 1 over 2024-07 → 2026-11, without raising the best 10 days' share.
- **Also reported:**
  - the chosen weight in every month;
  - the total; max drawdown; by year.
