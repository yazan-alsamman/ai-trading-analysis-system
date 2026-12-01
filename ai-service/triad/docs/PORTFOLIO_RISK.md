# PORTFOLIO RISK: risk management for the whole demo book (pre-registered 2026-11-28, before any result)

Book = v1.2 (1R = 0.25% of equity, 2× for top 2%, ≤ 3 open) + INTRA-5 C+D TP2 (0.125% = 0.5R).

## Why
The two books are nearly uncorrelated. Risk is now controlled only by the fixed size per trade plus a 20% DD kill rule.
Rules INSIDE the day were already tested and rejected:
- v12_guards: day-loss stops and open-risk caps cut the stacked trend-day trades that carry the profit;
- INTRA-5 diagnostics: a position cap and a 3-month on/off switch both hurt.
This study works at the PORTFOLIO DAY level only, with rules that use past data alone.

## Data
- Daily R in v1.2 units (1R = 0.25% equity):
  - v1.2 = data/processed/v12_daily_R.parquet (walk-forward + 2026 lockbox trades; ends 2026-11-05);
  - INTRA-5 = intra5_daily_R.parquet `intra5_cd_tp2_R` × 0.5.
- All trading days, 0 on days with no trade.
- Windows: 2019-01 → 2023-12 (INTRA-5 out of its regime = a stress period), 2024-01 → 2026-11-05, 2025-01 → 2026-11-05.

## Rules (each decides the size for day d from data up to day d−1)
- **B0:** the current book, v1.2 × 1 + INTRA-5 × 0.5.
- **ERC:** monthly book weights inversely proportional to each book's daily R std over the previous 250 trading days, scaled so
  that the SUM of the two weights equals 1.5 (B0's total).
- **VT (vol targeting):** B0 × s.
  - s = (median of the 60-day rolling std of B0's daily R over the previous 250 days) ÷ (B0's std over the last 60 days);
  - s is capped to [0.5, 1.5].
- **DDC (drawdown control):** B0 × 0.5 while B0's own equity curve (unscaled) is more than 25R (≈ 6.25%) below its running peak;
  × 1 otherwise.
- **ERC+VT:** ERC weights, then the VT scale computed on the ERC book.

## Comparison
Scale-free measures, so a rule cannot win just by trading smaller:
- return ÷ max DD;
- daily Sharpe;
- the worst calendar month ÷ total.

## Gate for recommending a rule
ret/DD ≥ B0 AND Sharpe ≥ B0 in ALL THREE windows. Otherwise B0 stays.

## Kill-rule risk (descriptive, no gate)
- Stationary block bootstrap (block 20 days, 10,000 paths) of the daily R of B0 (and of any rule that passes).
- Two source periods: 2024-01 → 2026-11-05 (the current regime) and 2019-01 → 2026-11-05 (incl. the bad INTRA-5 regime).
- Reported:
  - P(equity DD ≥ 20%) within 63 and within 252 trading days, at 1R = 0.25% (the current size);
  - the 1R % at which that 1-year probability is ≤ 5%;
  - the median and the 95th percentile of the 1-year max DD in %.

Equity is treated as additive in R (no compounding); this is conservative for gains and close for DDs at these sizes.

One run, no tuning after it. The live stack is not touched: the result is a recommendation for the user.
Files: scripts/portfolio_risk.py, reports/portfolio_risk.md.
