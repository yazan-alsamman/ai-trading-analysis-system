# TRIAD P3 — small-account lot rounding (registered 2026-11-30, before any result)

Problem (reports/account_backtest_2026.md): at the intended 4:2:1 risk (0.25 / 0.125 / 0.0625 %), most wanted lots are below 0.01.
The EA SKIPS them (A: only 162 of 3,383 trades on $10k), and opening them at 0.01 (A+) breaks the ratio: SWARM then risks
≈ 2–3× its intended %. Question: which rounding rule keeps the account closest to the INTENDED book, and from which deposit does it
stop mattering?

## Book and setup
The TRIAD 2026 book (same as P2), compounding on the balance, v2 side cap 30 (LEVELS > TREND > SWARM on the same bar),
deposits $3k / $5k / $10k / $25k / $50k, risk 0.25 / 0.125 / 0.0625 % × weight. lot* = risk $ ÷ (stop × 100 oz) = the wanted lot.

## Methods
| method | lots opened |
|---|---|
| IDEAL | lot* exactly (not possible at a broker; the benchmark) |
| FLOOR | floor to 0.01; skip if < 0.01 (the current EA) |
| UP | floor to 0.01; if < 0.01 open 0.01 (A+) |
| SR | unbiased random rounding to the 0.01 grid: floor + 0.01 with probability = the remainder ÷ 0.01. Live it uses a fixed hash of the signal id, so it is reproducible. Sim: 10 seeds, median reported. |
| ACC | per-brain accumulator: acc += lot*; open floor(acc to 0.01); acc −= opened. Deterministic. |

## Metrics per deposit × method
Return %, equity max DD %, daily Sharpe, trades opened, **risk fidelity per brain** (Σ opened $ risk ÷ Σ intended $ risk), daily P&L
correlation with IDEAL, max same-side oz and the P2 crash case ($219 × max same-side oz) as % of balance.

## Decision rule
For each deposit, among FLOOR / UP / SR / ACC: the method with the highest daily correlation with IDEAL, among those with equity
max DD ≤ 1.25 × IDEAL's DD. Recommend a method for TRIAD if it wins at ≥ 4 of the 5 deposits. Also report the smallest deposit where
FLOOR keeps risk fidelity ≥ 0.9 for all three brains (where rounding stops mattering).

Files: scripts/triad_sizing.py → reports/triad_sizing.md.
