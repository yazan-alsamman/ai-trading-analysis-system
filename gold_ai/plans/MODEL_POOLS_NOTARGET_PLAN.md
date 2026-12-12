# Plan: the pools model with no target (2026-12-12)

**The question:** does "no target + model" beat "partial target + model"? And is the gain from the model or from the trend?
**Everything is as in v1:** the candidates (71 a day), the features, monthly W12, seeds 1,2,3, the top-20% rule and at most 5 open.

## The only change: the exit and the label
- **Exit:** the stop is the same (1.25 ATR inside the band), **with no target**, closing at flat/end of day (`exit_lab` mode `none`, `sim_dyn` unchanged).
- **The label:** the net R of this exit, clipped to [−1.5, +3] as in v1.
- **The features that depend on outcomes** (`fam_recent20`, `pool_recent50`) are rebuilt with the no-target outcomes and exit times.

## The comparisons (2024-01 → 2026-11 main; 2018–2023 shown)
1. v1 with the partial target (the current reference).
2. **The model with no target.**
3. Random selection at the same rate with no target (mean of 50).
4. All candidates raw with no target.

**The measures:** R/trade, daily Sharpe, winning days, the best 10 days' share, max drawdown, by year, buys/sells.

## How we read it
- **The model with no target beats v1 on the daily Sharpe and beats its random baseline:** no target + model is better. ✔
- **If it beats v1 on the total only and is worse on winning days / concentration:** that's a choice for the owner (total or spread), not an improvement.
- **If it doesn't beat its random baseline:** the gain is from the trend and the exit shape, not the model.
