# Plan: pools model, hybrid exit: no target with the daily trend, partial target against it (frozen before the run, 2026-12-12)

**Honesty note:** this idea came after seeing the split of the no-target result in 2024–26 (with trend +0.150, against −0.017). So 2024–26 is **not** a clean test here. **2018–23 is the honest check.**
**Code:** `gold_ai/experiments/mp_hybrid.py`. **Data:** the v1 pool candidates (`datasets/model_pools/cands.parquet`) with their two existing outcomes:
- the partial-target exit (v1);
- the no-target exit (`preds_notarget.parquet`).

No new simulation.

## 1. Trend and outcome
- **With the trend** = `slope_d1` > 0, a v1 feature: the daily EMA50 slope over 3 completed days, multiplied by the trade's side. Known before the day starts.
- **Hybrid outcome:** with the trend → the no-target outcome (hold to flat). Against → the v1 outcome (partial target). Exit index taken the same way.

## 2. Arms (all with `mp_eval.take`, max open as in v1)
1. **HYBRID model (main):** v1 features + `fam_recent20` / `pool_recent50` rebuilt on the hybrid outcomes.
   - Label = hybrid R clipped as in v1.
   - Monthly W12 from 2017-07, 3 seeds.
   - Trade if pred ≥ the 80th percentile of its training window (as no-target).
2. **No-target picks, hybrid exit:** the existing no-target model's picks, with the hybrid outcome.
3. **No-target picks, with trend only:** drop the picks against the trend; the rest hold with no target.
4. **Random hybrid:** the same monthly rate as arm 1, 50 draws.
5. **References:** the no-target model (+0.079, Sharpe 0.95 in 2024–26) and v1.

## 3. Measures (2024–26 and 2018–23)
- **Per arm:** per day, R/trade, winning days, best-10-days share, daily Sharpe, total, max drawdown, by year, buys/sells.
- **Called better than no-target only if:**
  - arm 1 has a higher daily Sharpe than the no-target model in **both** periods;
  - it beats its random baseline on R/trade in ≥ 95% of draws in 2024–26.
