# Which features separate the trades that run far? (BOOK5 + TRIAD trades, 2026-12-12)

- Descriptive analysis, no plan, nothing adopted. Code `gold_ai/experiments/runner_traits.py` (`main` = within-day ranks, `buckets` = causal quintiles). Numbers `gold_ai/reports/runner_traits.csv`, `runner_traits_buckets.csv`.
- Trades: the 8 engines' trades (`trend_filter.trades`). Features at the decision minute (entry bar − 1): `market_features` + `setup_features` (signed by trade side).
- "Runner" = R ≥ 2. Share: A 2019–23 3.5%, B 2025-07 → 2026-11 9.4%.

## Trap: ranking inside the same day is hindsight
- Ranked inside each day (or engine-day), the strongest "separators" look huge (|corr| 0.3–0.5): trades entered when price had moved *against* them today (low `ret_day`, low `pd_behind`, below VWAP) rank highest.
- That is mostly the day's own path: on the same day, the earlier/cheaper entry in the day's final direction catches more. You only know the day's direction at the end, so this cannot be used.
- First version also had a counting bug (groups with one trade got rank 1.0 on both sides); fixed by centred ranks and groups ≥ 3.

## Causal check: quintiles cut on 2019–23, mean R per quintile

| feature (signed by side) | A q1 → q5 | B q1 → q5 | runner % B q1 → q5 |
|---|---|---|---|
| slope_h1 (H1 slope with the trade) | −0.09 → **+0.13** | +0.07 → **+0.34** | 6.0 → 10.8 |
| slope_h4 | −0.08 → **+0.13** | +0.02 → **+0.31** (q4 +0.42) | 5.4 → 10.6 |
| pd_behind (distance from previous day's opposite extreme) | −0.07 → **+0.11** | +0.04 → **+0.28** (q4 +0.34) | 5.7 → 8.9 |
| ret240 (4h move with the trade) | −0.03 → +0.03 | +0.01 → **+0.35** | 7.0 → 11.8 |
| rsi14_m15 (with the trade) | −0.03 → +0.05 | −0.05 → **+0.34** | 5.8 → 12.1 |
| ret_day (move since day open with the trade) | flat | −0.08 → **+0.31** | 4.7 → 10.7 |
| vwap_signed | flat | −0.03 → **+0.32** | 5.6 → 10.3 |
| pd_ahead / day_ahead ("room" to the next extreme) | flat / slightly down | **+0.36 → +0.01** / +0.31 → +0.01 | 11.2 → 4.7 |
| min_since_ext_for (minutes since the extreme in the trade's direction) | flat | +0.29 → +0.05 | 11.7 → 4.8 |

## What it says
1. **The trades that run far are the ones already moving with momentum:** H1/H4 slope with the trade, price far from the previous day's opposite extreme, near a fresh extreme (little "room", few minutes since the high/low). This is breakout/continuation, not buying dips.
2. **Stable in both periods:** slope_h1, slope_h4, pd_behind. The others (ret_day, VWAP, RSI, room, minutes since extreme) work in 2025–26 only; flat in 2019–23 — they are the 2024–26 rally.
3. **The spread is modest:** best quintile vs worst ≈ +0.3R in B and ≈ +0.2R in A; runner share roughly doubles (6% → 11%). Far from the oracle (+1.59R for the best 5 a day): no single feature comes close.
4. **Fits the oracle result:** within a day, trend share is the same among the best and worst trades (the day's path dominates). Across days and moments, momentum shifts the average up. The earlier trend filter (drop against-H4 trades) still did not pass in the book, because removing trades also removed diversification.
