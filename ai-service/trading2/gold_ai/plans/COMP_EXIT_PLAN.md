# Plan: the composite strategy's exit (2026-12-12)

**The question:** is there a better exit for the composite strategy than the current one (`S2_T2_HEOD`: stop 2 × ATR_H1, target 2R, until the end of the day)?

## The exits (6, fixed in advance; the same signals: `n_composite_macd`)
1. **CUR** — `S2_T2_HEOD` (the current one)
2. **NOTGT** — `S2_T0_HEOD`: the same stop, no target, until the end of the day
3. **TRAIL** — `S2_TRAIL_HEOD`: breakeven at +1R, then 1R behind the best price
4. **S1T2** — `S1_T2_HEOD`: a smaller stop (1 × ATR_H1), target 2R
5. **DYN_PART** — the $50 exit: stop 1.25 ATR (bounded by the cost), half at the dynamic target (the nearest day level that's ≥ 1R) + the rest trailing (`exit_lab.sim_dyn`, partial)
6. **DYN_NONE** — the model's exit: stop 1.25 ATR (bounded), no target

**The code:** a new file, and the locked files aren't touched. The model's trades (same minute and direction) are removed as in BOOK5.

## The measures for each exit
- R/trade 2019–23 and 2024–26, the number of positive years;
- **BOOK4 + COMP** with this exit (the same equal-risk rule), 2024-07 → 2026-11: Sharpe, best 10 days, max drawdown;
- **2019–23:** the old 3 (MODEL, $50, LEVELS) + COMP with this exit: Sharpe.

## How we read it
**An alternative replaces CUR only if all of these hold:**
1. its Sharpe in 2024-07 → 2026-11 ≥ CUR's + 0.05;
2. and its Sharpe in 2019–23 isn't lower than CUR's;
3. and the best 10 days' share isn't higher than CUR's by more than 3 points.

- **If more than one passes:** the highest Sharpe in 2024-07 → 2026-11.
- **If none passes:** CUR stays.
