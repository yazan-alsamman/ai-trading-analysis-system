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

---

## BOOK5 + TRIAD (plan `BOOK5_TRIAD_PLAN.md`, sha f688409a…)
**2025-07 → 2026-11-05.** The correlation between TRIAD and BOOK5 is 0.20 (with BOOK4 it was 0.21).

| | Daily Sharpe | Winning days | Best 10 days | Max drawdown ÷ annual swing | Worst month ÷ annual swing | Winning months | Sharpe 2025 / 2026 |
|---|---|---|---|---|---|---|---|
| BOOK4 | 2.26 | 48% | 60% | −0.43 | −0.14 | 13/17 | 2.44 / 2.16 |
| **BOOK5** | **2.71** | 48% | 48% | −0.38 | −0.11 | 12/17 | 2.90 / 2.61 |
| TRIAD | 2.99 | 46% | 58% | −0.46 | −0.14 | 13/17 | 2.91 / 3.05 |
| BOOK4 + TRIAD | 3.37 | 50% | 41% | −0.44 | −0.06 | 16/17 | 3.44 / 3.32 |
| **BOOK5 + TRIAD** | **3.67** | **51%** | **38%** | −0.47 | −0.08 | 15/17 | **3.72 / 3.63** |

**The verdict per the plan:**
- **Better than BOOK4 + TRIAD** (3.67 vs. 3.37), and better than each book on its own;
- the best 10 days' share dropped to 38%.
- → **Passed.** ✔
- **A small note:** one fewer winning month (15/17 vs. 16/17), and the drawdown divided by the swing is slightly deeper.

---

## The composite strategy's robustness (plan `COMP_ROBUST_PLAN.md`, sha 472733e5…)
- The original version was rebuilt in new code and gave the same trades exactly (3,234).
- **11 variants, one change each.** R/trade with the `S2_T2_HEOD` exit; ΔSharpe = adding it to BOOK4 as a fifth engine (2024-07 → 2026-11, BOOK4 = 1.705).

| Variant | R 2019–23 | R 2024–26 | Positive years (of 11) | ΔSharpe |
|---|---|---|---|---|
| **The original** | +0.031 | +0.107 | 7 | +0.38 |
| 5-minute timeframe | −0.028 | +0.088 | 7 | +0.18 |
| 30-minute timeframe | −0.017 | +0.145 | 5 | +0.27 |
| EMA 10/30 | +0.036 | +0.137 | 8 | +0.45 |
| EMA 30/100 | +0.010 | +0.108 | 7 | +0.46 |
| MACD 8/21/5 | +0.005 | +0.125 | 7 | +0.30 |
| MACD 19/39/9 | +0.043 | +0.159 | 8 | +0.40 |
| Wider RSI | +0.012 | +0.114 | 7 | +0.41 |
| Narrower RSI | +0.046 | +0.095 | 6 | +0.30 |
| Without VWAP | +0.022 | +0.106 | 8 | +0.36 |
| Without the H4 trend | +0.009 | +0.043 | 6 | +0.13 |
| H1 trend instead of H4 | +0.031 | +0.064 | 6 | +0.23 |

**The verdict per the plan:**
- **11 of 11 variants** are positive in 2024–26 and raise the portfolio's Sharpe (needed 8);
- the variants' median is +0.108, the same as the original.
- → **Robust.** ✔

**What we learn:**
- The exact numbers barely matter. **The most important condition is the H4 trend:** without it the profit falls to +0.043. With the H1 trend it's +0.064.
- The original isn't the best variant. It's in the middle, which means we didn't happen to land on the lucky numbers.
