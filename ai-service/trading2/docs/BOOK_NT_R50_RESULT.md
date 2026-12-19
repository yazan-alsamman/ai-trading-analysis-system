# Result: a portfolio of the no-target model + round $50 (2026-12-12)

- **The plan:** `gold_ai/plans/BOOK_NT_R50_PLAN.md` (sha 03ef9fca…), frozen before the run.
- **Code:** `book_nt_r50.py`. **Numbers:** `gold_ai/reports/book_nt_r50.csv`.

## 2024-01 → 2026-11
| | Per day | R/trade | Total | Daily Sharpe | Winning days | Best 10 days | Max drawdown | Winning months | By year (2024/25/26, R) |
|---|---|---|---|---|---|---|---|---|---|
| The no-target model | 5.4 | +0.079 | +313R | 0.95 | 42% | 80% | −87R | 24/35 | +79 / +183 / +52 |
| $50 raw (partial) | 2.1 | +0.051 | +78R | 1.13 | 51% | 72% | −30R | 23/35 | +15 / +17 / +46 |
| **Portfolio (both at 1R)** | 7.5 | +0.071 | **+391R** | **1.14** | 45% | **70%** | −97R | 24/35 | +93 / +200 / +98 |
| Portfolio ($50 at 2R, for information) | 7.5 | +0.067 | +469R | 1.27 | 45% | 64% | −118R | 24/35 | +108 / +217 / +143 |
| Portfolio ($50 with no target, for information) | 7.5 | +0.079 | +435R | 1.19 | 43% | 71% | −102R | 26/35 | +90 / +201 / +144 |

- **The correlation of daily profit between the two engines:** 0.09 (partial) / 0.13 (no target). That's close to independent.
- **2018–23:**
  - the model −0.036 (−327R);
  - $50 +0.042 (+41R);
  - the portfolio −286R.
  - The old years are still losing because of the model (high costs back then).

## The verdict per the plan
- **The portfolio's daily Sharpe (1.14) beats the best single engine (1.13)**, and the best 10 days' share went down (70% vs. 72% and 80%). → **Formally better, but the Sharpe gain is small.**
- **The real gain:**
  - more total profit at the same stability;
  - every year positive;
  - a lower concentration.
- **Note:** $50 here (+0.051, Sharpe 1.13) is lower than the earlier figure (+0.075, Sharpe 1.42).
  - Back then it was measured only on its signals that no other family shared.
  - Here we took all its signals except the ones the model already took.
