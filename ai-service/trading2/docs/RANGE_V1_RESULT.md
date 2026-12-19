# Range-day engine v1: fading back to VWAP (result)

**Date:** 2026-12-11. **Code:** `python -m gold_ai.experiments.range_build` then `python -m gold_ai.experiments.range_model`. **Table:** `gold_ai/reports/range_v1.txt`.

## The idea
- **Stretch:** price moves at least 1.5 hourly ATRs away from the day's VWAP.
- **Entry:** when it starts to turn back (close back inside 1.25 ATR), enter toward the VWAP.
- **Stop:** beyond the furthest point of the stretch + 0.2 ATR, with a minimum of 1 ATR.
- **Target:** the VWAP (median about 1.1R).
- **Exit:** at the end of the day if neither is hit.
- **Model:** retrained every month on the last 12 or 24 months (fewer trades than zones).

**Checks:** 2 trades checked minute by minute, both correct. About 350 trades a year.

## Result (R per trade after costs)
| | 2018–2023 | 2024–2025/6 | 2025/7–2026/11 | Last 12 months |
|---|---|---|---|---|
| All trades, no model | −0.10 | −0.07 | −0.12 | −0.12 |
| Model W12, pred > 0.1 | −0.04 | −0.06 | −0.04 | +0.05 (73 trades only) |
| Model W24, pred > 0.1 | −0.05 | −0.10 | −0.03 | +0.06 (67 trades only) |

- **Almost every year is negative,** with or without the model. The model's IC is about 0.05; it reduces the loss, but does not turn it into a profit.
- **It works as the opposite of the zones engine** (daily correlation −0.1 to −0.2): it earns a little on the days zones lose, but loses more on the days zones win.
- **Adding it to zones lowers the combined Sharpe** in most periods (2024–2025/6: about 0.21–0.35 instead of 0.57 for zones alone).
- **The range-day measures** (day efficiency, VWAP crosses, trend slope) give no clear separation. A bigger stretch is slightly better, but still negative.

## Decision
**v1 as it stands does not earn,** and it is not worth adding to the zones engine.

## v2 (owner choice): range day from the last 6 hours + a bigger stretch + a closer target
**Code:** `python -m gold_ai.experiments.range_build v2h` (or `v2v`).
- **Range day:** the efficiency ratio of the last 6 completed H1 closes ≤ 0.3 (price moved back and forth without getting anywhere).
- **Stretch:** 2.0 ATR away from the VWAP, entry on the turn back inside 1.75.
- **Two targets:**
  - **v2h:** half-way to the VWAP (median 0.8R).
  - **v2v:** the VWAP itself (median 1.6R).
- v1 still gives exactly the same result after the change. One v2h trade was checked by hand (the half-way target is correct).

| | Trades | R/trade overall | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| v2h (half-way) | 476 (about 45 a year) | −0.09 | −0.07 | +0.03 | −0.08 |
| v2v (VWAP) | 478 | −0.12 | −0.14 | −0.00 | −0.17 |

- **Very few trades** (about one a week), not enough to train a monthly model, so the model was not run.
- **Negative in almost every year,** with either target.
- **The range-day measure itself does not separate outcomes.** Among the v1 trades, R per trade is almost the same at every level of the 6-hour efficiency ratio (from −0.03 to −0.16 with no direction). A stretch of 1.75–2.25 ATR is a little better (−0.05) but still negative.

## Decision
**Fading back to the VWAP has no edge after costs in our data, in either v1 or v2,** and reading range days from the previous hours does not change that. Close this idea; do not keep testing small variants of it.
