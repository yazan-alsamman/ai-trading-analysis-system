# Pre-registration, trial 2: volatility-timed straddle / fade ("volatility switch")

- Version 1.0, written 2026-12-06 BEFORE any trade of this rule was simulated.
- Frozen by SHA-256 in `research/trials/T2_PREREG.sha256` before the first run. Any later change = new version.
- Budget: this is trial 2 of 15 (registry `research/design/controls/out/trials.csv`).
- Data: gold M1 (Raw), OOS volatility forecasts from `research/regime/day_types.py`
  (`pred_<check>_y_big_gold+drv+news_lr.parquet`, monthly walk-forward, expanding window from 2016).
  HOLDOUT (>= 2026-07-01) is not loaded.

## 1. Idea (written before results)
The size of the rest of the day is predictable (AUC 0.65-0.70, `REGIME_FINDINGS.md`); its direction
and trend character are not. So trade size, not direction:
- forecast BIG  -> OCO breakout straddle (catch the move, either way);
- forecast QUIET -> OCO fade of the extremes (price expected to stay inside);
- otherwise no trade.
One structure per checkpoint, never more than one open position (no stacking).

## 2. Exact rule
- Checkpoints T in {10:00, 13:00, 16:00} server. Decision bar = last M1 bar before T (`pos`),
  orders live from `pos + 1`. Window length W: 180, 180, 405 bars (to 22:45).
- Forecast p = OOS P(rest-of-day range >= its 20-day mean) for that day and checkpoint.
- Regime label (causal): with q33 / q67 = 33rd / 67th percentile of p over the previous 250 trading
  days of the SAME checkpoint (needs >= 120 previous values): BIG if p >= q67, QUIET if p <= q33.
- Unit u = VU at `pos` (`geometry.label.vu_at`: sqrt(ATR(M5,14) x mean same-hour H1 range, 20 days)).
- STRADDLE (BIG): buy stop at P_T + 1.0u, sell stop at P_T - 1.0u, OCO (first fill cancels the other;
  both in the same bar = the worse outcome). SL 1.0u from the fill, TP 2.0u from the fill.
- FADE (QUIET): sell limit at P_T + 1.0u, buy limit at P_T - 1.0u, OCO. SL 1.0u from the fill,
  TP 1.0u from the fill.
- Pending orders expire after W bars; a filled position is closed after W bars from the fill at the
  latest (time exit), by the engine's forced exits (23:45, Friday 23:30, data gap), or 15 minutes
  before a category-A news event. No entries inside news windows or 23:00-01:00, spread <= 60 pts.
- Sequencing: checkpoints are processed in time order; a checkpoint is skipped if the previous
  checkpoint's position (or pending order) of the same day is still open at T.
- Costs: recorded Raw spread + 2 pts + $7/lot round trip (base). Stress: spread and commission x2.
- Labels: `geometry/label.py label_events` (conservative: SL first inside one bar).

## 3. Windows
- PRIMARY = RECENT 2024-01-01 .. 2026-06-30 (current regime; decides pass/fail).
- OLD-OOS = 2018-07 .. 2023-12 (reported; a pass there earns the label "both regimes").

## 4. Pass / fail on PRIMARY (all required), unit = the BOOK (straddles + fades)
1. Mean net R per trade >= +0.10 and PF >= 1.3, n >= 200 trades.
2. Day-clustered t-stat of mean R >= 2.0 (daily sums of R, t of the daily mean).
3. Placebo: mean R per trade > 95th percentile of 1000 random-day placebos, where each placebo keeps,
   per month and checkpoint, the same number of STRADDLE days and FADE days but draws the days at random
   from all eligible days of that month and checkpoint (same rule, same geometry, same sequencing check).
4. Cost x2: mean R per trade > 0.
5. Stability (days with >= 1 trade): share of positive days >= 55%; total R without the best 10% of
   days > 0; share of positive calendar months >= 70%.
Verdict PASS if 1-5 all hold; FAIL otherwise. Each leg (straddle, fade) is reported alone as secondary;
a leg passing alone is "probation", not validated.

## 5. What a FAIL means
The volatility forecast does not convert into tradeable timing with this geometry. Not allowed after a FAIL:
changing k, TP, thresholds or windows and re-running as the same trial. Any variant is a new trial with
its own pre-registration and counts against the budget.

## 6. Changelog
- 1.0 (2026-12-06): initial version.
