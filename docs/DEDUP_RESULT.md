# Result: removing cross-engine duplicates (2026-12-12)

- **Plan:** `gold_ai/plans/DEDUP_PLAN.md` (sha b2a095fc…). **Code:** `dedup.py`. **Numbers:** `gold_ai/reports/dedup.csv`, `dedup_removed.csv`, `dedup_sizes.csv`.
- **Duplicate:** same side, another engine, entry within W minutes of the cluster's first trade.
- **Clusters in B (W 30):** 5,916 single trades; 1,680 pairs; 314 triples; 71 of 4+.

| Arm | Sharpe A 2019–23 | Sharpe B 2025-07 → 2026-11 | best 10 days B | months + B | total R B |
|---|---|---|---|---|---|
| **BASE** | **0.80** | **3.67** | 37% | 16/17 | +790 |
| FIRST15 (keep first) | 0.26 | 3.31 | 37% | 13/17 | +476 |
| FIRST30 (keep first) | 0.19 | 3.25 | 38% | 13/17 | +436 |
| SPLIT30 (risk ÷ k) | 0.37 | 3.12 | 39% | 13/17 | +399 |
| *for info: MOD_LOW3 + each arm* | 0.29–0.46 | 3.16–3.31 | | | |

**Verdict per the plan: every arm is clearly worse in both windows. BOOK5 unchanged.**

## Why: the "duplicates" are the best trades

| B, FIRST30: removed trades | count | mean R | engine's mean R, all its B trades |
|---|---|---|---|
| T_SWARM | 585 | **+0.39** | +0.34 |
| T_TREND | 730 | **+0.33** | +0.23 |
| MODEL | 288 | **+0.42** | +0.11 |
| COMP | 116 | +0.33 | +0.22 |
| $50 | 203 | +0.17 | +0.05 |

- When two engines enter the same side within minutes, that trade is **much better than average** in both windows (A: T_LEVELS removed +0.39, COMP +0.34).
- So agreement between engines is a **confirmation**, not doubled risk. This matches `AGREE_SELECTOR_RESULT.md` (confirmed trades +0.14 vs −0.03 in 2019–23; +0.37 vs +0.15 in 2025–26).
- Note: T_LEVELS overlaps our LEVELS heavily (75–90% of its trades fall in a cluster): they are close to the same stream.
