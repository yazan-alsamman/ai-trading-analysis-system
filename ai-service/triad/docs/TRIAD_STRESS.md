# TRIAD P2 — cluster stress test (registered 2026-11-30, before any result)

Question: TRIAD can hold up to 64 same-side positions. How much can ONE sudden move or a cost blow-out cost, and is a circuit
breaker worth its price? This is about risk of ruin, not about improving R. Nothing frozen is changed.

## Book
The exact TRIAD 2026 book (2026-01-01 → 2026-11-05, same trades as reports/account_backtest_2026.md and the MT5 tester files):
LEVELS (v1.2 lockbox trades, weight 2 = 0.02 lot), TREND (INTRA-5 C+D TP2), SWARM (INTRA-F-6 FIX + arm F). **Fixed lot 0.01**
(= 1 oz per $1 move) × weight, $10,000 account, no compounding (same as the MT5 tester runs). Limitation: one regime year; arm F
and v1.2 trades don't exist for 2025, so 2025 is not used.

## Part A — exposure
Per M1 bar: open positions and net oz per side (long oz, short oz, net). Report the distribution (p50/p90/p99/max), the share of
time with ≥ 20 / ≥ 40 same-side, and the dates of the 10 largest exposures.

## Part B — shock library and shock loss
- Shock sizes from GOLD M1 2024-01 → 2026-11: the adverse close-to-close move over k = 1, 5, 15, 60 minutes, measured in H1 ATR
  units at the start (|Δclose| ÷ ATR). Report p99.9 and max per k, all minutes and minutes NOT within ±10 min of a USD high-impact
  release (the books exit before scheduled news, so unscheduled shocks matter most).
- Shock loss at minute t = |net oz_t| × (shock in ATR units × H1 ATR_t). Scenarios: S-p999 (p99.9 shock of k = 5), S-MAX5 (max k = 5),
  S-MAX60 (max k = 60), each against the side the book is net long or short. Report the worst over 2026, in $ and in % of the balance
  at that moment (balance = $10k + realised P&L before t).
- Reality check: the worst real 5- and 60-minute equity drops of the book in 2026.

## Part C — cost stress (whole 2026 book)
- Spread ×2 and ×3: extra cost = (k − 1) × bar spread at the entry bar + at the exit bar, per oz.
- Extra stop slippage $0.50 / $1 / $2 on trades that exited at the full stop (r ≤ −0.98).
- Report $ and R per trade per brain, and whether each brain stays positive.

## Part D — circuit breaker (insurance, not edge)
Rule: do not open a new position if that side already has N open TRIAD positions (all brains together; first-come by entry
time, LEVELS > TREND > SWARM on the same bar). N ∈ {10, 15, 20, 30, 40, ∞}.
Report per N: net $, max DD $, worst S-MAX5 shock loss $, $ given up vs ∞.
**Decision rule:** recommend the smallest N whose $ given up is ≤ 10% of the ∞ net profit AND that cuts the worst S-MAX5 shock
loss by ≥ 30%. If none does, no breaker (and say so). PORTFOLIO-2 already showed caps cost profit; here they are judged only as
insurance.

Files: scripts/triad_stress.py → reports/triad_stress.md.
