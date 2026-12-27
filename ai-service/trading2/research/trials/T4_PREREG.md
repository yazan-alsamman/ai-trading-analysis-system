# Pre-registration, trial 4: TRIAD's LEVELS brain (v1.2) on all history

- Version 1.0, written 2026-12-07 BEFORE this run. Frozen by SHA-256 in `research/trials/T4_PREREG.sha256`. Trial 4 of 15.
- Request from the user: take the existing LEVELS engine and test it on all historical data, for a sample much
  larger than the 204 lockbox trades.
- Honest status: this is a RE-TEST of a known engine, not a new idea. 2019-2025 was the earlier work's development
  data (features, stop k = 1.5, top 5%/2% bands were chosen there), and 2026-01..11 was its one-shot lockbox.
  So no part of 2016-2026 is clean for this engine. A larger sample here gives a more precise estimate and shows
  stability by year, not a clean out-of-sample proof. The clean test stays forward (demo).

## 1. Engine (used as is, read-only)
- Code `D:/trading_senior/src/tsr` (pipeline.py, setups.py, levels.py, features.py, backtest.py, portfolio.py),
  run with that project's own Python environment. Spec: `D:/trading_senior/docs/SYSTEM_SPEC.md` v1.2. Nothing in it is changed.
- Events: first M1 close through PD / PW / ASIA / H4 / $25 round levels, 30 min .. 22 h after the 18:00 NY reopen.
- Entry next bar open with the break; stop 1.5 x ATR(24) of H1; no TP; exit 5 min before USD high-importance news
  or 16:55 NY. Label r > 0. LightGBM with the frozen PARAMS and features (`tsr.features.event_features`).
- Costs: the engine's own GOLD_FXPRO_RAW (bar spread + $0.05, min $0.08, slip $0.02 market / $0.05 stop,
  $0.07/oz commission round trip). This is more conservative than our usual model (bar spread + $0.02).
- Selection: top 5% of scores -> 1R, top 2% -> 2R; up to 3 open positions; same-bar signals highest score first.

## 2. Data and periods
- Gold M1 of that project (dev file 2016-01 .. 2026-01-09 + lockbox file 2026-01-11 ..), cut at
  2026-06-30 21:00 UTC (= 2026-07-01 00:00 server). Our HOLDOUT (2026-07-01 .. 2026-11-05) is NOT used.
- Calendar: dev + lockbox calendar files of that project.
- Walk-forward, retrained yearly (as the frozen spec): the model for year Y is trained on all trades with entry
  before Y-01-01 and scores year Y. Test years 2018 .. 2026 (2026 = Jan-Jun).
- Thresholds, CAUSAL (main run): for year Y, the 95th / 98th percentiles of all walk-forward scores of the
  test years 2018 .. Y-1. 2018 is only a reference year, so the evaluated sample is 2019-01-01 .. 2026-06-30.
- Secondary run (as the earlier work did, not causal): thresholds = 95th / 98th percentiles of walk-forward
  scores 2019-2025. Reported only.
- Windows: OLD = 2019-2023, RECENT = 2024-01-01 .. 2026-06-30, ALL = both.

## 3. Measures (R = result / planned risk at entry)
- Weighted: R per unit risk = sum(w*r) / sum(w), total R, max drawdown (from 0), worst day.
- Flat: mean r, PF, win rate.
- Days: daily sum of w*r on days with at least one trade; day-clustered t; positive days %; R without the best
  10% of days; positive months % (months with trades); share of total R from the best 20 days.
- Model lift: mean r of all filled breaks (no model) in the same window.
- Placebo (200 runs): for each test year, the same NUMBER of trades picked at random from that year's filled
  breaks (same counts of 2R and 1R), through the same 3-position portfolio. Statistic: R per unit risk.
- Cost x2: all trades re-simulated with spread x2, buffer x2, slips x2, commission x2; the same selected trades.

## 4. Pass / fail (fixed now)
A. "The edge is real across history" (REPLICATED), all required:
  A1. R per unit risk > 0 in OLD and in RECENT separately.
  A2. Day-clustered t >= 2.0 on ALL.
  A3. R per unit risk on ALL > placebo 95th percentile.
  A4. Cost x2: R per unit risk on ALL > 0.
B. "Better and more stable than TRIAD" (OUR BAR), all required on ALL and on RECENT:
  B1. Flat mean r >= +0.10 and PF >= 1.3.
  B2. Positive days >= 55%.
  B3. R without the best 10% of days > 0.
  B4. Positive months >= 70%.
Verdict: REPLICATED if A passes; MEETS OUR BAR only if A and B both pass; otherwise FAIL.
No parameter of the engine is tuned in this trial. If A passes and B fails, the engine is a real but unstable
edge (lottery shape), which is exactly what the user wants to beat, not to copy.
