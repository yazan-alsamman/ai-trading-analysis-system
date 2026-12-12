# Result: the trader's pullback version, raw rules (2026-12-12)

**Plan:** `gold_ai/plans/PULLBACK_TRADER_PLAN.md` (frozen, sha 85976611…). **Code:** `gold_ai/experiments/pullback_trader.py`.
**Output:** `gold_ai/reports/pullback_trader.txt`, `pullback_trader_grid.csv`, `pullback_trader_random.csv`.
**Data:** gold M1 2016 → 2026-11-05. Costs: spread + 2 points + $7/lot commission.

## Checks
- **Cut test:** the setups are identical, 2,217 in the 60 days before 2025-03-14.
- **Independent re-walk:** 500 of 500 baskets identical (E2 limit fills, stop, target, forced close).
- **Reproduction of the trader's trades:** 47 of his 158 baskets (Oct–Nov 2026) have a basket of ours on the same side within 5 minutes.
  - On the matched ones, the outcome correlation is 0.61. His result there: −0.21R; ours: −0.10R.
  - **But our version produces 641 baskets in that window against his 158.** His EA has an extra condition we don't know, which filters out most moves.

## Main configuration (k 0.5, E1 at 25%, E2 2× at 38.2%, no filter), 2024-01 → 2026-11
| | Value |
|---|---|
| Baskets | 25,986 (~35/day) |
| E2 filled | 77% |
| Winning baskets | 65.8% |
| **R per basket** | **−0.115** |
| Before costs | −0.011 |
| Daily Sharpe | −6.7 |
| Worst month | −218R |
| 2016–2026 | −0.337 (every year negative; 2026: −0.07) |

## Grid (24 cells, nothing chosen)
- **All 24 cells are negative** in 2024–26 and in 2016–26.
- **Best cell:** H4 trend + E1 only + E1 at 25% (or 15%): −0.022R.
- **E2 (2× lot)** makes every cell worse: about 3× the loss of the same cell without it.
- **The H4 trend filter** cuts the loss by about half, but doesn't make anything positive.

## Random control (the same distances, random minutes and random directions, 20 draws, 2024–26)
- **Main:** real −0.115 vs random −0.124. **25% of random draws do as well or better.** No edge.
- **E1 only:** real −0.038 vs random −0.044 (5% of draws better). A tiny difference that doesn't cover costs.

## Conclusion
- **The trader's version, with the numbers we extracted from his report, has no edge either.**
  - Before costs it's about zero (−0.011R).
  - After costs it's negative.
  - It's no better than random entries with the same distances.
- **The "pullback + double at 38.2% + target a retest of the extreme" shape gives a high win rate (65–74%).** But the losing baskets with E2 filled wipe out all the gains. That's the same result as the first version and as the report itself (−0.096R normalized).
- **The only thing we didn't reproduce:** his EA takes ~1/4 of the moves we take. If he has an extra condition (a time of day, a candle pattern, a move speed…), it could change things.
  - On the baskets we matched, though, his result was worse than ours (−0.21R).
  - So the filter doesn't look like it improves anything.
