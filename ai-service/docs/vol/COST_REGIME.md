# Cost regime (information for the user, 2026-11-30)

_Code: `app/scoring/cost_regime.py` (`cost-regime-v1`), tests `tests/test_cost_regime.py`.
Fadi: "ACC + regime alarm"._

## What it is

The share of a typical hour's move that the trading cost takes, averaged over 20 days.

- For each New York weekday d:
  - cost_d = the median spread of d's 15m bars + the $0.07 commission;
  - ATR_d = the mean true range of the last 14 1h bars closed by 16:00 New York;
  - x_d = cost_d ÷ ATR_d.
- The value at a moment is the mean of x over the 20 days before that moment's New York date.
  - `low_cost`: 0.03 or below.
  - `high_cost`: above 0.03.
- It changes no setup, state, size or abstention. It is information only.

## Where it comes from

TRIAD's regime alarm (Fadi's other research project, `D:\trading_senior\docs\REGIME_GATE.md`).
There, the model-picked trend books lost in 2019-2023 and earned from 2024. That split matched
this value: it never fell to 0.03 before April 2024. TRIAD adopted it as a weekly alarm on
probation. In its first live run (week of 2026-11-30) it read 0.012.

## What it says about our seven

Source: `lab/results/cost_regime_seven.md`. FxPro GOLD 2016-02 to 2026-11, descriptive.

| State | Trades | Mean net R | t |
| --- | --- | --- | --- |
| high_cost | 5,160 | +0.004 | 0.2 |
| low_cost | 3,303 | +0.079 | 3.5 |

**It is one break in time, not a timing signal.** Gold's value by year:
- 2016-2019: 0.07-0.19.
- 2020-2023: 0.03-0.13. It touched 0.03 for 6 trades in 2020.
- 2024: 0.019-0.045.
- 2025-2026: 0.006-0.028.

So "low_cost" here means "2024 on", and the table cannot separate the regime from other changes in
those years. Our seven earned a little before 2024 as well (+0.10 in 2020, +0.10 in 2023).

**Now (to 2026-11-26):**
- value: 0.0125, `low_cost`;
- mean ATR(1h): $18.59;
- mean cost: $0.22.

The line would be crossed at an ATR(1h) of about $7.3 at today's cost.

## In the service

`VolatilityOutlook.cost_regime` (additive, optional), filled in `/v1/evaluate` (gold, 15m bars)
and `/v1/trade/check` from the same bars as the volatility outlook.

- Its statuses: `ok`, `insufficient_history` (fewer than 20 days), `missing_spread` (a day of the
  20 with no bar spread), `not_supported` (no commission in the instrument config).
- **The backend needs the 15m bars' `spread`.** The contract allows it on every bar but requires it
  only on the decision bar.
- The field and the spread need Yazan's agreement before the backend shows them. This is a
  proposal; contract 0.3.0 is not changed here.
