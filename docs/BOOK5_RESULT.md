# Result: BOOK5 = BOOK4 + the composite strategy (2026-12-12)

- **The plan:** `gold_ai/plans/BOOK5_PLAN.md` (sha 5c5ce0b0…).
- **Code:** `book5.py`. **Numbers:** `gold_ai/reports/book5.csv`.
- **COMP:** 2,989 trades (after removing 245 the model took), about 1.1 a day.

| Window | Portfolio | Trades a day | Total | Daily Sharpe | Winning days | Best 10 days | Max drawdown | Winning months | By year |
|---|---|---|---|---|---|---|---|---|---|
| 2024-07 → 2026-11 | BOOK4 | 10.3 | +299R | 1.71 | 48% | 52% | −72R | 21/29 | +35 / +111 / +153 |
| 2024-07 → 2026-11 | **BOOK5** | 11.3 | **+414R** | **2.09** | 47% | **40%** | −79R | 20/29 | **+61 / +147 / +207** |
| 2019–23 | the old 3 | 7.4 | +284R | 1.07 | 45% | 61% | −48R | 37/60 | |
| 2019–23 | the old 3 + COMP | 8.5 | +327R | 1.03 | 44% | 58% | −73R | 37/60 | |

- **COMP's correlation with the engines:** model 0.28, zones 0.26, $50 0.14, LEVELS 0.08.
- **COMP's weight:** it rose from 1.04 to 1.37, because its swing is relatively small.

## The verdict per the plan
1. The Sharpe in the main window: 2.09 vs. 1.71. ✔
2. The best 10 days: 40% vs. 52%. ✔
3. 2019–23: adding COMP lowered the Sharpe slightly (1.03 vs. 1.07), and the drawdown got deeper (−73 vs. −48R). ✘

→ **The strict verdict: it didn't pass the third condition.** The decline in the old years is small, but it's real.
- **What it means:** COMP is clearly useful in the current market (2021 onward). In 2018–2020 it was losing, and that weighs on the old years.
- **The decision to adopt BOOK5 belongs to the owner:**
  - his rule is to judge on the current market (2024–26), and there it's clearly better;
  - but it didn't pass the condition we wrote for the old years.
