# Diagnosis: is the weakness in the model layer or in the candidates? (2026-12-12)

**Code:** `python -m gold_ai.experiments.mp_diag`. **Numbers:** `gold_ai/reports/mp_diag.txt`.
**Data:** the pools model v1 (same candidates, features and label). IC = Spearman between the prediction and the outcome, monthly, averaged.

| Test | What it answers | 2024–26 IC |
|---|---|---|
| T1 the model as used (walk-forward W12) | What we actually get | **0.001** (2018–23: 0.036) |
| T2 a planted edge with true IC 0.03 | Can the model find an edge this small in this noise? | **0.032** (and IC 0.10 against the planted part alone, positive in every month) |
| T2 a planted edge with true IC 0.05 | — | 0.049 |
| T3 ceiling: CV by weeks inside the period (sees the period's future) | What's the most these features can give if the market didn't change? | **0.035** (2018–23: 0.047) |
| T4 a linear model (ridge) | Is LightGBM the problem? | 0.003 |
| T5 a cleaner target: the signed move 60 minutes after entry | Does the stop/target noise hide a predictable direction? | 0.017 |

## The reading
1. **The model layer isn't the problem.** It found a planted edge of size 0.03 almost entirely, with the same settings and the same 12-month window. The linear model also gets ~0. So it's not about LightGBM.
2. **The candidates, with these features, hold very little information.** Even in the best case (the model sees the period's own future), the IC is only 0.035.
3. **And that little information changes over time in 2024–26.** The walk-forward got 0.001 out of a ceiling of 0.035. Whatever is learned from the last 12 months doesn't hold in the next month. In 2018–23 the walk-forward got 0.036 out of 0.047, so it was more stable then, but costs made everything negative.
4. **It's not just exit noise:** the direction itself over 60 minutes is barely predictable (0.017).
5. **The features that look strong on their own aren't an edge:**
   - These are volatility, stop size, cost/stop and target/stop (IC 0.10–0.18).
   - They change the **shape** of the outcome: many small losses versus fewer large wins. The **median** moves from −1 to ~0 across the quintiles.
   - But the **mean** profit barely moves between the quintiles.
   - So the model, which aims at the mean, rightly ignores them.

## Conclusion
- **The problem is in the candidates and the information that describes them, not in the AI layer.**
- To improve, we need **new information** that the current features don't carry (other markets, ticks/spread/volume, news), or **candidates with a raw edge of their own** (like round $50).
- **A cheap check for any new information source:** add it and run the ceiling test (T3) first. If the ceiling doesn't rise clearly above 0.035, it's not worth building a model on it.
