# Regime factory (pre-registered 2026-11-27, before any family result was seen)

Goal (user): find more situational strategies that work in the CURRENT gold regime, the same way BOTX was found.
BOTX had an outside source (a real bot that was winning live). Here the search itself is the source, so the
SELECTION PROCEDURE is what gets tested, walk-forward, against a same-timing random placebo.

## Step 1: regime fingerprint (scripts/regime_fingerprint.py, reports/regime_fingerprint.md)
Monthly measures of how gold moves. Finding: the regime that matters for BOTX is **cost ÷ ATR**
(corr −0.68 with BOTX monthly R; 0.156 in 2016–23 → 0.024 now). Persistence measures (autocorrelation,
continuation) have barely changed. So the "new regime" is mostly: moves are large and costs are tiny next to them,
and styles with a small gross edge that costs used to eat can now be net positive.

## Step 2: family library (scripts/factory_common.py, all invented, frozen)
Signals on M1 closes, 24 h except the first 30 min of the day and the last 10 min; entry next open; one trade at a time
per config; stop 0.6 × H1 ATR; target {0.5, 1, 2} × stop; E2 {none, ×2 limit 15% deeper}; exit at day end; STANDARD costs.
Each family has 3 parameter values × 3 targets × 2 E2 = **18 configs** (same as the BOTX grid).

| family  | idea                                                             | parameter |
|---------|------------------------------------------------------------------|-----------|
| CONT    | 60-min push ≥ t·A still pushing (15 & 5 min same way) → follow   | t 0.3/0.5/0.8 |
| EXHFADE | 60-min move ≥ t·A that started giving back (5 min against) → fade | t 0.8/1.2/1.6 |
| RBO     | close through the previous N-min high/low → follow               | N 60/120/240 |
| RFADE   | the same break → fade                                            | N 60/120/240 |
| TWAPMR  | price ≥ t·A away from today's TWAP → fade toward it              | t 0.8/1.2/1.6 |
| PB240   | 4-h trend ≥ t·A, 30-min pullback ≥ 0.3 A, 5 min turning back → rejoin | t 0.8/1.2/1.6 |
| IGNITE  | 15-min bar ranges ≥ t × the 4-h average → follow the 15-min move  | t 1.5/2.0/2.5 |

BOTX is shown as a reference only; it is NOT in the pool (it was found with 2026 hindsight).

## Step 3: procedure (identical to BOTX's ADAPTIVE+SWITCH)
Each month M (2016-07 → 2026-11), per family: the config with the best average R per trade over the previous 6
complete months (≥ 1 trade/day), traded in M only if that average > 0.

## Step 4: placebo
For every family and config: the SAME signal minutes with a RANDOM direction (fixed seeds), 20 replicates, run through
the same procedure. Per replicate, take the MAX total R over the 7 placebo families (family-wise luck).

## Gates (per family, 2016-07 → 2026-11)
1. total R > 0 and t (monthly, ON months) ≥ 2;
2. total R > 95th percentile of the placebo family-wise max;
3. total R ÷ |max DD| ≥ 2.
Reported, not gated: R by year, months ON, R 2024–26, monthly correlation with BOTX.
A family passing all three goes to the live service as OBSERVATION with the monthly switch (like BOTX), small size.
