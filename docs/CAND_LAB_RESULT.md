# Candidate lab: raw candidates + exits, with no model (result)

**Date:** 2026-12-12. **Code:**
- `gold_ai/experiments/cand_lab.py` (the lab and the exit grid) and `cand_families.py` (the entry rules).
- Run: `python -m gold_ai.experiments.cand_lab <family...>`.

**Numbers:**
- `gold_ai/reports/cand_lab_summary.csv` (every family × every exit).
- `cand_lab_round_placebo.csv`.
- `cand_lab_round_variants.csv`.

**Idea:** before any model, we look for entries that are not losing on their own. Every rule is tested against the same exits:
- **Stop:** 0.5 to 4 ATR_H1, or structural.
- **Target:** 1R, 2R, none, or a trail (breakeven at +1R, then 1R behind the best price).
- **Exit time:** after an hour, or at the end of the day.

Costs as always (spread + 2 points + 7$ commission). The baseline is random entries.

**Sources:**
- Rules I wrote: London and NY open breakouts, Asia range break, previous-day sweep, a strong 15-minute candle, VWAP pullback.
- Rules from the owner's earlier project `ai-trading-analysis-system` (read by an agent): level breaks (previous day, 5 days, week, Asia, round $50, pivot) and time momentum at fixed times.

## 1. Most families ≈ random
**Stop 2 ATR, exit at the end of the day:**
- **Random:** −0.041R. That's pure cost.
- **The best "normal" families** (Asia break, London open, VWAP, 15-minute candle): only −0.006 to −0.025.
- **Zones raw:** −0.048.

Their profit in 2024–26 is mostly gold's rise: random buys alone are +0.05.

## 2. Round levels: the first raw candidate that's positive in every period
**The rule:** whenever price crosses a multiple of $50, trade in the direction of the cross. Entry at the next minute's open.

**The comparison test (the most important):** the same levels shifted by $12.5, $25 or $37.5 lose (≈ −0.04, like random). Only the true round levels win, and rounder is stronger:

| Levels (stop 2 ATR, end of day) | R/trade | 2016–19 | 2020–23 | 2024–26 | Positive years |
|---|---|---|---|---|---|
| **$100** | **+0.182** | +0.34 | +0.19 | +0.12 | 10 of 11 |
| **$50** | **+0.099** | +0.12 | +0.10 | +0.09 | 8 |
| $50 shifted by $25 | −0.043 | −0.16 | +0.03 | −0.05 | 4 |
| $25 | +0.009 | −0.04 | +0.05 | 0.00 | 6 |
| $10 | −0.031 | | | | 4 |

**More candidates:**
- Every crossed $50 level, all day: 0.5 a day, +0.12.
- **With a second touch after price moves 1 ATR away: about 1 a day.** With a 2 ATR stop and a 2R target or end of day: **+0.080, positive in all 11 years** (2016 +0.006 … 2026 +0.145).

**Other details:**
- **Hours:** spread across the day (Asia +0.13, London +0.10, NY morning +0.09, evening +0.08). Only NY afternoon is ≈0.
- **Direction:** sells +0.095, buys +0.066. So it's not just the gold trend.
- **Count grows with price:** 0.5 a day in 2016, about 4 a day in 2026, because the $50 levels are close together when the price is 4000.

**Combined with zones (2024 → 2026/11, raw with no model, no limit on open trades):**

| | Total | Sharpe |
|---|---|---|
| Zones (locked) | +89R | 0.88 |
| Round $50 | +163R | 1.87 |
| Both | +252R | 1.71 |

Daily correlation 0.23.

## 3. Other levels
- **5-day high/low break:** +0.077 (2 ATR); positive 2020–25, ≈0 in 2016–19.
- **Week high/low, previous day, pivot:** ≈0.

## Caveats
- The $50 levels were chosen in the owner's earlier project after seeing results. But our test here is on different data (FxPro M1, our own fill) and the comparison test passes clearly.
- The results here allow overlapping trades with no limit on open trades.
- Entry at the next minute's open is worse than a stop order at the level, so this is conservative.

## Next
Build the round-levels engine properly: a limit on open trades, choosing the exit with neighboring settings, and then a monthly filter on top of a pool that's already positive.
