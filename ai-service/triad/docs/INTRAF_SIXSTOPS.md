# INTRA-F with the six's stops (registered 2026-11-29, before any result; user request)
**Entries are NOT tested:** the six rest stop orders at levels known in advance; INTRA-F decides at the M1 close after the break
(the model needs that bar's features), so a stop order at the level would need look-ahead. Its causal substitute (a retest
limit after the signal) is the CONFIRM lab's question — all 7 forms failed (docs/CONFIRM.md).
**Variants** (the arm F machine retrained per stop: 6 families, 8 consensus features, C+D per family, TOP-7, no target,
16:55 NY / news exit, news ≤ 5 min → no entry, stop < 0.6 H1 ATR → no entry; stop features recomputed with each stop):
- **BASE:** $15 (arm F as frozen).
- **PIV:** D = Wilder ATR(14) of the last completed H1 bar (PIVOT / PIVW).
- **LVL:** D = 0.75 × Wilder ATR(14) of the last completed H4 bar (LVL4H / ASIA / PWHL). H1/H4 bars on UTC hour buckets.
**Design 2025-04 → 12 (scored 2025-01 → 12):** a variant passes if the portfolio (book × 0.25 + INTRA-5 × 0.5 + v1.2, book
scaled to BASE's daily std) has a higher Sharpe AND ret/DD than BASE's, and skill ≥ +0.05.
**Only passing variants** get ONE 2026 run (2026-01 → 11-05), same rule. Files: scripts/intraf_sixstops.py → reports/intraf_sixstops.md.

## Result (2026-11-29, design 2025-04 → 12) — reports/intraf_sixstops_design.md → BOTH FAIL, no 2026 run
| | avg stop | picks/day | R | portfolio Sharpe | portfolio ret/DD |
|---|---|---|---|---|---|
| BASE $15 | $15 | 11.8 | 0.379 | 3.53 | 9.55 |
| PIV ATR(14,1h) | $18 | 7.8 | 0.374 | 2.99 | 6.53 |
| LVL 0.75 × ATR(14,4h) | $26.5 | 7.7 | 0.204 | 2.46 | 4.18 |
In 2025 the six's stops are WIDER than $15 (gold's H1 ATR ≈ $18) → fewer picks pass and the convexity is lost, as in Phase STOP.
The six's stops only look "small" next to M8's trailing; on INTRA-F's no-target template the fixed $15 stays best.
