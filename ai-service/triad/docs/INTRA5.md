# INTRA-5 — intraday funnel, ~5 trades/day, current-regime model (pre-registered 2026-11-27, before any result)

Goal (user): a BOTX-like intraday book with many trades (≈ 4–7/day) that is profitable AFTER costs, adapted to the
current regime. Structure: wide candidate funnel → direction chosen by a model → fixed honest trade template →
monthly walk-forward on a trailing window → placebos.

## Candidates (both sides are rows; the model picks the side)
- **PULLBACK** (BOTX trigger): 60-min move ≥ 0.3 × H1 ATR, 15-min the same way, 5-min against it. 15-min cool-down per side.
- **LEVEL**: v1.2 level breaks (PD / PW / ASIA / H4 / ROUND, first close-through per day and level).
- Time window: 30 min after the 18:00 NY open → 10 min before the day end.
- Every candidate gives 2 rows (buy and sell); `with_trigger` = 1 for the trigger's own side.

## Trade template (fixed, honest)
Market entry at the next M1 open; stop 1.0 × H1 ATR (cost ≈ 0.02–0.03R in 2025–26); no target; exit at 16:55 NY or
5 min before the next USD high-impact release (v1.2 exits). R = net P&L ÷ the stop fixed at entry. FxPro Raw costs
($3.5/lot/side + bar spread + 0.05 buffer); a STANDARD-cost check (+$0.22 spread, no commission) is reported too.

## Model and selection
- Features: engine context features (side-signed trend H1/H4, momentum 15/60/240, volatility regime, ATR ratios, day range and
  move, level map ahead/behind, recent ranges, time) + candidate type, level group, breaks before, `with_trigger`.
- LightGBM (pipeline PARAMS), label = net R > 0.
- **Main = TRAIL12**: for each test month M, train on rows entered in the 12 months before M. Secondary = EXPANDING (all before M).
- Threshold for month M = the score quantile that would have selected 5 rows/trading day over the previous 3 months'
  out-of-sample scores (no same-day ranking, so no look-ahead). Evaluation starts 2017-04.
- Book: one side per minute (higher score), up to 3 open positions, the v1.2 portfolio rule.

## Placebos (20 seeds each, same months, same number of selected rows)
- **P-SIDE**: the selected minutes with a random side.
- **P-PICK**: random rows from the same month's candidate pool.

## Gates (current regime = 2025-01 → 2026-11)
1. Average net R per trade > 0 with t ≥ 2, and ≥ 3 trades/day;
2. Average R above the 95th percentile of BOTH placebos;
3. 2024-01 → 2026-11 also positive.
Reported only: by-year R, ret ÷ DD, STANDARD costs, EXPANDING variant.
Pass → probation (demo, small size, kill rule). Near miss (positive, beats placebos, t < 2) → probation candidate.
