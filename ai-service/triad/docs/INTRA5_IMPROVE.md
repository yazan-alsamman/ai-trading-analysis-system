# INTRA-5 improvement round (pre-registered 2026-11-27, before any result)

Base V0 = the no-cap INTRA-5 book: TRAIL12 LightGBM classifier (seed 0), 5 rows/trading day threshold from the previous 3
months' OOS scores, one side per entry minute, no position cap, FxPro Raw, honest R. Diagnostics: reports/intra5_diag.md.

## Variants
| id  | change |
|-----|--------|
| A   | size by score: rank of the score inside the previous 3 months' selected band → 0.5× (bottom half), 1× (50–80%), 2× (top 20%) |
| B   | stricter threshold: 3.75 rows/day instead of 5 (drops roughly the weakest quarter) |
| C   | 3-seed ensemble (random_state 0, 1, 2), mean probability |
| D   | LightGBM REGRESSION on net R (clipped to [−1.2, 4]) = expected R as the score, 5/day threshold |
| C+A | C with A's sizing |
| C+B | C with B's threshold |
| E   | portfolio: v1.2 (walk-forward 2019–25 + 2026 lockbox trades) + INTRA-5 (V0 and the best passing variant) at 0.5R and 1R |

## Metrics (per period: 2017-04 → 2023 and 2024 → 2026-11)
R per unit risk (Σ w·r ÷ Σ w), t, trades/day, DAILY Sharpe (mean ÷ std of daily R × √252), max drawdown on daily equity (R),
return ÷ DD, worst day.

## Gate (a variant beats V0 only if ALL hold)
1. Daily Sharpe higher than V0 in BOTH 2017–23 and 2024–26;
2. 2024–26 return ÷ DD ≥ V0's;
3. 2024–26 R per unit risk ≥ V0's − 0.01.
E is reported (combined Sharpe and ret ÷ DD vs v1.2 alone), not gated. 7 variants are tested at once: a pass by a small
margin is treated as a probation candidate, not a certainty.
