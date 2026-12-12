# Plan: combining TRIAD with our four-engine portfolio (2026-12-12)

**The question:** does combining TRIAD with our portfolio (they're barely correlated, 0.21) give a daily Sharpe and a profit spread better than each on its own?
- The idea came after seeing a post-hoc calculation (Sharpe 2.89 with weights from the same period). This test fixes the weights from the past only.

## The two books (each as it is, nothing changed in either)
1. **TRIAD:**
   - the daily R of its three brains, with the ratio LEVELS : TREND : SWARM = 1 : 0.5 : 0.25;
   - from the files in `D:/trading_senior/data/processed`, read in place only, nothing copied:
     - LEVELS = `v12_daily_R`;
     - TREND = `intra5_cd_tp2_book` (r_tp2);
     - SWARM = `regime_gate_swarm_books` ($15, stop/ATR ≥ 0.6) through 2025, then `intra_fx_step3_books` ARM F;
   - the same construction as its report `triad_risk_sim`.
   - The day = the New York date.
2. **Our portfolio:** the four engines with monthly equal-risk weights, exactly as in `BOOK4_RISK_PLAN.md`.

## The rule for combining them (fixed in advance)
- **At the start of every month:**
  - each book's weight = 1 / the standard deviation of its daily R over the 12 months before the month (TRIAD from 2025-01);
  - the two weights are scaled so they sum to 2.
- **Fewer than 120 days of history** → weight 1 for each.
- The days = business days.

## The window
- **Main: 2025-07 → 2026-11-05** (once there's enough TRIAD history).

## How we read it
- **Combining them is useful** if the combined daily Sharpe beats the best of the two books on its own over the same window, and the best 10 days' share isn't higher than TRIAD's.
- **Also reported:**
  - winning days; max drawdown divided by the annual swing; winning months;
  - by year; the monthly weights; the correlation.
- **Information:** our portfolio without its LEVELS (because LEVELS is in both books, correlation 0.55).
- **Caution:** TRIAD and our portfolio both saw 2024–26 during development. This number isn't a clean test; the forward run is the test.
