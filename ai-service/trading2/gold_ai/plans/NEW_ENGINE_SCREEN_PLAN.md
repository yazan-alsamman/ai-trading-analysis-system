# Plan: searching for a new engine by what it adds to the portfolio (2026-12-12)

**The new idea:**
- Until now we judged each family on its own: is it profitable raw? Almost everything came out near zero, so we closed it.
- **But an engine near zero that's independent (or moves against the portfolio) can raise the portfolio's Sharpe.**
  - The rule: an engine adds if its Sharpe > its correlation with the portfolio × the portfolio's Sharpe.
- So we re-screen all the families we have by a single criterion: **does adding it to the portfolio raise the daily Sharpe?**

## The families
- **Every family file in `gold_ai/datasets/cand_lab`**, except:
  - `random`, `zones_v2`, `pool_dip8_S2T2`;
  - `r50_retouch_S2T2` (already in the portfolio).
- **The exit is fixed for all of them:** `S2_T2_HEOD` (the pools' exit: stop 2 × ATR_H1, target 2R, until the end of the day).
- **Raw, no model.** Every trade 1R; the family's daily R = the sum of its trades.

## The portfolio it's compared against
The equal-risk weights rule itself: every month, 1 / the standard deviation of daily R over the 12 months before, with 120 days at least.
- **A = 2019-01 → 2023-12:** MODEL, $50, LEVELS (P1), TRIAD's LEVELS, TREND (everything that exists then).
- **B = 2025-07 → 2026-11-05:** the seven (+ ZONES and SWARM).
- **TRIAD's files are read in place from `D:/trading_senior`, and nothing is copied.**

## The measure
- **For each family:** ΔSharpe = the portfolio's daily Sharpe with it as an extra sleeve (the same equal-risk rule) − without it, in A and in B.

## A family passes if
1. ΔSharpe > 0 in A **and** in B;
2. **and** its raw R/trade in A ≥ −0.02 (not a clear loser).

**Reported for all of them:**
- the raw Sharpe; the correlation with the portfolio; ΔA, ΔB.

## Caution
- About 70 families are tested, so a few may pass by luck.
- What passes is a **candidate**, not an adopted engine. Before adopting any one, it gets a separate check: every year in A and B, and a shifted version of its rule if it has a level.
