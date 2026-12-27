# ORTHO — a model trained to learn what is NOT trend (registered 2026-12-02, before results; user request)

**Question:** every free model on gold intraday re-learns trend context (corr 0.4–0.9 with TRIAD). If the model is never
rewarded for trend — the label is the trade's R MINUS what the trend explains — and gets no trend inputs, is anything left?

## Rows
Every M15 close, 00:30 → 21:50 NY session minutes (same window as INTRA-5), BOTH sides, 2016 → 2026-11-26.
Trade template (short horizon so the trend's fat tail is not the payoff): market at the next M1 open, SL 1 × H1 ATR, TP 1R,
time stop 120 min, closed at 16:55 NY / 5 min before USD high-impact news. FxPro Raw costs. Label r = net R.

## Trend component (removed)
TREND-ONLY model: LightGBM (strong regularisation) on the side-signed trend inputs only — trend_h1, trend_h4, slope_h4, mom_15,
mom_60, mom_240, day_move, prev_day_ret — fitted on each training window. **Residual label = r − trend-only fit.**

## ORTHO model
LightGBM regression on the residual label, 3 seeds, walk-forward by year on the previous 36 months (rows exited before the year),
scored 2019 → 2026-11. Inputs WITHOUT any trend/momentum input: hour, mins, dow, vol_regime, m1_vs_h1_atr, h1_vs_d1_atr,
day_range_rel, candle_body, tickvol_rel, spread_rel, pos_in_prev_day, ahead_1/2, behind_1/2 (levels), rng_15, rng_60,
minutes to the next USD high-impact release, distance to the last M15 swing behind / ahead (ATR). Side enters only through these
side-signed inputs.
**Book:** per minute the higher-scoring side; take rows above the threshold that gives 3 picks / trading day on the previous
3 months' OOS scores (INTRA-5 method); no position cap. Trades are judged on their REAL net R (not the residual).

## Controls / placebos
- **PLAIN:** same inputs, raw r label (does the residual trick matter?).
- **RANDOM-SIDE:** ORTHO's picked times, random side, 200 draws → q95.
- **TREND-ONLY picks:** top 3/day of the trend-only model (what trend alone gives on this template), for correlation.
- Correlation (daily R) with TRIAD: LEVELS (v1.2), TREND (INTRA-5 C+D TP2), SWARM (2025+), and the combined book
  (LEVELS 1 + TREND 0.5 + SWARM 0.25, v1.2 units).

## Verdict (fixed now)
- **Design 2019–24:** ORTHO mean net R > 0 and > RANDOM-SIDE q95.
- **Test 2025–26:** mean net R > 0 in 2025 AND 2026, > RANDOM-SIDE q95, daily t ≥ 2, |corr| with combined TRIAD ≤ 0.10, and
  TRIAD + ORTHO (ORTHO scaled to TRIAD's daily vol × 0.5) has higher Sharpe than TRIAD alone.
- **PASS** = all. **PROBATION** = all except t ≥ 2. **FAIL** otherwise. FAIL here = strong evidence there is no non-trend
  intraday gold edge reachable with these inputs.
- Prior stated now: QUIET-FADE, RANGE-SPENT, INTRA-REV, SMC, micro, flow all failed → expect FAIL.

Files: scripts/ortho.py → reports/ortho.md.
