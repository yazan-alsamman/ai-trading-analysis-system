# Plan: an AI filter on the trader's pullback baskets (frozen before any result, 2026-12-12)

**Question:** our version produces ~35 baskets a day, ~4× the trader's. Can a monthly model pick a subset that makes money?
**Code:** `gold_ai/experiments/pullback_ai.py`. **Data:** gold M1 2016 → 2026-11-05. FORWARD not opened.

## 1. Candidates and labels
- **The baskets** of the main configuration in `PULLBACK_TRADER_PLAN.md` (k 0.5, E1 at 25%, no filter), unchanged, all years.
- **Two labels, each with its own model:**
  - **A:** E1+E2 basket R (E2 2× at 38.2%).
  - **B:** E1-only R.
- Label clipped to [−3, +3] for training only. Results always use the real R.

## 2. Features (all known at the close of minute m; directional ones multiplied by the side)
- `mp_features.market_features`: 20 market features, unchanged.
- `mp_setup.setup_features`: setup features, unchanged.
- **Basket features:**
  - move in ATR;
  - R1 / ATR;
  - cost / R1;
  - minutes since B;
  - minutes since A;
  - pullback at entry;
  - E2 distance in ATR;
  - target in R1.
- **Recent performance:** mean R of the last 20 / 100 baskets **closed** at or before m, for the same label.
- **Leak test:** compute all features on bars cut at 2025-03-14 12:00 (with ATR recomputed) and compare the last 30 days. Any difference stops the run.

## 3. The model
- Monthly walk-forward from 2017-07.
- **Training:** the previous 12 months.
- **LightGBM:** `mp_train.PARAMS`, 3 seeds averaged.
- **Main rule:** trade if the prediction > the 90th percentile of the predictions on its own training window. Also reported:
  - 80th percentile;
  - the top 10% per month (by hindsight ranking within the month, for information only).

## 4. Evaluation (2024-01 → 2026-11 main; 2018-23 shown)
- **The selected trades:**
  - baskets/day;
  - R per basket;
  - win%;
  - by year;
  - by month;
  - daily Sharpe;
  - worst month.
- **Monthly IC** of prediction vs R.
- **Random control:** the same number of baskets per month chosen at random, 50 draws. Share of draws ≥ the model.
- **Ceiling:** 5-fold CV by whole weeks inside 2024–26, 3 shuffles. The IC shows whether any information exists at all.
- **Called working (main rule, 2024–26) only if:**
  - R per basket > 0 after costs;
  - it beats ≥ 95% of the random draws;
  - 2018–23 is not negative.
