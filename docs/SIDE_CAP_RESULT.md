# Result: a cap on open trades in the same direction (2026-12-12)

- **The plan:** `gold_ai/plans/SIDE_CAP_PLAN.md` (sha 5bb7c6bd…).
- **Code:** `side_cap.py`. **Numbers:** `gold_ai/reports/side_cap.csv`.
- Each trade 1R, all the engines together. **TRIAD's files were read in place, and nothing was copied.**

| Window | Cap | Trades a day | R/trade | Total | Daily Sharpe | Max drawdown | Worst day |
|---|---|---|---|---|---|---|---|
| A 2019–23 | none | 13.5 | −0.020 | −307R | −0.36 | −535R | −44.6R |
| A 2019–23 | **10** | 12.1 | −0.021 | −274R | −0.38 | −473R | −33.6R |
| A 2019–23 | 5 | 9.7 | −0.032 | −366R | −0.66 | −437R | −22.7R |
| B 2025-07 → 2026-11 | none | 26.7 | +0.217 | +1299R | **2.69** | −142R | −44.5R |
| B 2025-07 → 2026-11 | **10** | 18.9 | +0.155 | +610R | 1.91 | −140R | −26.5R |
| B 2025-07 → 2026-11 | 5 | 14.1 | +0.127 | +402R | 1.67 | −132R | −24.2R |

## The verdict per the plan (the main cap = 10)
1. A: the Sharpe isn't better (−0.38 vs. −0.36). ✘
2. B: it keeps 71% of the Sharpe (needed 90%). ✘
3. The drawdown went down 12% in A and 2% in B (needed 30%). ✘

→ **Failed. Not adopted.**

## What we learn
- **The big drawdown doesn't come from same-direction trades piling up at one moment.** The losses are spread over many separate times.
  - The cap only cuts the worst day (−44 → −27R). It doesn't cut the drawdown.
- **In 2025–26 the cap removes the best trades:** the later entries in the trend's bursts.
- **The drop in the drawdown seen earlier with "one entry every 30 minutes" in 2019–23** came from trading less in a losing period, not from controlling risk.
