# Result: a portfolio of four engines (2026-12-12)

- **The plan:** `gold_ai/plans/BOOK4_PLAN.md` (sha 76f5ebef…).
- **Code:** `book4.py`. **Numbers:** `gold_ai/reports/book4.csv`.
- **The weighting:** every engine at 1R per trade, with its own exit.
- **LEVELS only up to 2025-06-30.**

## The correlations of daily profit
| | Model | $50 | LEVELS | Zones |
|---|---|---|---|---|
| Model | 1 | 0.12 | 0.04 | 0.21 |
| $50 | | 1 | 0.04 | 0.15 |
| LEVELS | | | 1 | 0.10 |
| Zones | | | | 1 |
(window A.) In window B: model–$50 0.09, model–zones 0.18, $50–zones 0.21. **The engines are almost independent.**

## A: 2024-01 → 2025-06 (all four)
| | Per day | R/trade | Total | Daily Sharpe | Winning days | Best 10 days | Max drawdown | Winning months |
|---|---|---|---|---|---|---|---|---|
| Model | 5.9 | +0.065 | +148R | 0.80 | 41% | 158% | −87R | 11/18 |
| $50 | 1.1 | +0.072 | +29R | 1.06 | 51% | 134% | −25R | 11/18 |
| LEVELS | 0.9 | +0.061 | +21R | 0.62 | 51% | 256% | −21R | 9/18 |
| Zones | 1.8 | +0.043 | +30R | 0.57 | 41% | 231% | −36R | 10/18 |
| Model + $50 | 7.0 | +0.066 | +177R | 0.94 | 43% | 142% | −97R | 11/18 |
| **All four** | 9.7 | +0.061 | **+227R** | **1.07** | 44% | **122%** | −115R | 12/18 |

## B: 2024-01 → 2026-11 (without LEVELS)
| | Per day | R/trade | Total | Daily Sharpe | Winning days | Best 10 days | Max drawdown | Winning months | By year (2024/25/26) |
|---|---|---|---|---|---|---|---|---|---|
| Model + $50 | 7.5 | +0.071 | +391R | 1.14 | 45% | 70% | −97R | 24/35 | +93 / +200 / +98 |
| **Model + $50 + zones** | 9.2 | +0.071 | **+480R** | **1.27** | 45% | **61%** | −113R | 25/35 | **+137 / +192 / +151** |

## C: 2019–2023 (for information)
- **LEVELS on its own:** +0.197, Sharpe 1.50.
  - **But these years are where it was built**, so it's not a clean test. The test that counts for it is the 2026 holdout, where it got +0.154.
- **The model:** −0.023.
- **The model + $50 + LEVELS portfolio:** +29R (about zero).

## The verdict per the plan
- **A:** the four-engine portfolio beats model + $50 on the daily Sharpe (1.07 vs. 0.94) and lowers the concentration (122% vs. 142%). ✔
- **B:** the zones raise the Sharpe from 1.14 to 1.27 and lower the concentration from 70% to 61%, and every year is positive. ✔
- → **Adding LEVELS and the zones is useful.**
- **The best portfolio we can use today** (LEVELS not allowed after 2025-06): **model + $50 + zones**, Sharpe 1.27.

---

## v2: LEVELS through 2026-11 (plan `BOOK4_PLAN_v2.md`, sha 3358144d…)
- **The owner allowed using LEVELS after 2025-06 (2026-12-12).** The decision came after seeing the v1 result.
- LEVELS's 2026-07 → 2026-11 period is its holdout, opened earlier.

**The correlations (2024-01 → 2026-11):** LEVELS–model 0.07, LEVELS–$50 0.07, LEVELS–zones 0.11. **The most independent engine.**

| 2024-01 → 2026-11 | Per day | R/trade | Total | Daily Sharpe | Winning days | Best 10 days | Max drawdown | Winning months | By year (2024/25/26) |
|---|---|---|---|---|---|---|---|---|---|
| LEVELS on its own | 0.9 | +0.123 | +83R | 1.31 | 54% | 87% | −23R | 20/35 | |
| Model + $50 + zones | 9.2 | +0.071 | +480R | 1.27 | 45% | 61% | −113R | 25/35 | +137 / +192 / +151 |
| **All four** | 10.1 | +0.076 | **+563R** | **1.44** | 46% | **54%** | −119R | 26/35 | **+170 / +220 / +173** |
| $50 + zones + LEVELS (without the model, for information) | 4.7 | +0.072 | +249R | **1.61** | 46% | 52% | −53R | 23/35 | +91 / +37 / +121 |

**The verdict per the plan:** the four engines beat model + $50 + zones on the Sharpe (1.44 vs. 1.27) and lower the concentration (54% vs. 61%). → **Adding LEVELS is useful.** ✔

**For information (seen after the result, not chosen):**
- The three portfolio without the model has a higher Sharpe (1.61) and a much smaller drawdown (−53R), but a lower total.
- The model adds a lot of profit, but with a big daily swing.
- A smaller weight for the model may be better for the daily Sharpe. That needs its own plan.

---

## The model's weight (plan `BOOK4_WEIGHT_PLAN.md`, sha d4bc5334…)
- **Every month:** the weight (0 / 0.25 / 0.5 / 0.75 / 1) that gave the highest daily Sharpe over the 12 months before.
- The other engines at 1R.

| 2024-07 → 2026-11 | Trades a day | Total | Daily Sharpe | Best 10 days | Max drawdown | By year (2024 H2 / 2025 / 2026) |
|---|---|---|---|---|---|---|
| **Adaptive weight** | 7.4 | +318R | 1.44 | 72% | −104R | +24 / +151 / +143 |
| Fixed 1 (as it is) | 10.3 | +482R | **1.49** | 61% | −119R | +89 / +220 / +173 |
| Fixed 0.5 (for information) | 7.6 | +332R | 1.63 | 53% | −82R | +57 / +128 / +147 |
| Fixed 0.25 (for information) | 6.3 | +257R | 1.65 | 52% | −65R | +40 / +82 / +134 |
| Fixed 0 (without the model) | 5.0 | +182R | 1.42 | 63% | −53R | +24 / +37 / +121 |

**The verdict per the plan:** the adaptive weight **didn't beat** the fixed weight 1 (1.44 vs. 1.49), and it raised the concentration. → **Failed.**
- **Why:**
  - at the end of 2024 it switched the model off (weight 0), right before its big year in 2025;
  - then it brought it back after the profit was over.
  - Choosing by the past 12 months chases the past.

**For information:**
- A small fixed weight (0.25–0.5) gives a higher Sharpe (1.63–1.65), a smaller drawdown, and less concentration in both windows.
- **But the choice of 0.5 was made after seeing the numbers.**
- A rule that's justified in advance is **equal risk:** each engine gets a weight so that its daily swing equals the others'. This needs its own plan.

---

## Equal-risk weights (plan `BOOK4_RISK_PLAN.md`, sha b0adfeed…)
- **Every month:**
  - each engine's weight = 1 / its daily swing over the 12 months before;
  - then the weights are scaled to sum to 4.
- **A fixed rule, nothing chosen from the result.**

| | Window | Total | Daily Sharpe | Winning days | Best 10 days | Max drawdown | Winning months | By year |
|---|---|---|---|---|---|---|---|---|
| **Equal risk** | 2024-07 → 2026-11 | +299R | **1.71** | 48% | **52%** | **−72R** | 21/29 | +35 / +111 / +153 |
| Fixed 1 | 2024-07 → 2026-11 | +482R | 1.49 | 46% | 61% | −119R | 22/29 | +89 / +220 / +173 |
| Equal risk | 2024-01 → 2026-11 | +380R | 1.51 | 47% | 58% | −72R | 25/35 | +116 / +111 / +153 |
| Fixed 1 | 2024-01 → 2026-11 | +563R | 1.44 | 46% | 54% | −119R | 26/35 | +170 / +220 / +173 |

**The weights it chose:**
- the model **0.21–0.34**;
- $50 1.07–1.76;
- the zones 0.75–0.97;
- LEVELS 1.17–1.69.

The weights are stable from month to month (no sudden jumps like the earlier rule).

**The verdict per the plan:** Sharpe 1.71 vs. 1.49, and the best 10 days' share 52% vs. 61%. → **Passed.** ✔

**About the smaller total:**
- It's smaller because the model's weight is small.
- But the daily swing is also smaller (the drawdown −72R vs. −119R).
- With the same drawdown we can raise the risk per trade about 1.6×, and the total becomes ≈ +480R with a higher Sharpe.
