# Pre-registration, trial 9: a move-size model at level locations + OCO stop orders on both sides

- Version 1.0, written 2026-12-07 BEFORE this run (design agreed with the user). Frozen by SHA-256 in
  `research/trials/T9_PREREG.sha256`. Trial 9 of 15.
- Idea (user): find entry LOCATIONS by clear rules, let a model keep the locations where a big move is likely (direction
  unknown), and let the market choose the direction with stop orders on both sides (OCO).
- Evidence against: trial 2 (day-level size forecast + straddle) lost (-0.071R); stop entries on both sides suffer false breaks.
  New here: the size model works per location (each level touch), not per day at fixed times.

## 1. Locations (rule)
- Levels PD / PW / ASIA / H4 / $25 round (LEVELS engine, D:/trading_senior/src/tsr, unchanged).
- Location = the bar i where price first TOUCHES a level (prior close on one side, the bar's high/low reaches it; first per
  trading day, level and value, each approach side), 30 min .. 22 h after the 18:00 NY reopen. Direction is NOT used.
- Data cut 2026-06-30 21:00 UTC (HOLDOUT not read). Costs GOLD_FXPRO_RAW.

## 2. Orders (OCO), A = H1 ATR(24) at bar i, c = close of bar i
- Buy stop at c + 0.5A and sell stop at c - 0.5A, live 60 bars from the next bar. The first leg to fill is the trade, the other is
  cancelled. If both fill in the same bar, the WORSE of the two results is booked (conservative).
- SL 1.0A from the fill, TP 1.5R, exit 5 min before USD high-importance news or 16:55 NY. 1R per trade.

## 3. Size model (direction-free)
- Label big = 1 if within the 120 bars after i the high reaches c + 1.5A OR the low reaches c - 1.5A.
- Features (direction-free): vol_regime, m1_vs_h1_atr, h1_vs_d1_atr, day_range_rel, hour, mins, dow, tickvol_rel, spread_rel,
  group, breaks_before (earlier touches today), pos_in_prev_day, |day_move|, |prev_day_ret|, |trend_h1|, |trend_h4|,
  |slope_h4|, |mom_15|, |mom_60|, |mom_240|, |break_body|, rng30, rng120, dwell60, touch240, touch_day, cross_day,
  minutes to the next USD high-importance release (capped at 1440).
- LightGBM classifier, v1.2 PARAMS. Monthly walk-forward: model for month M trained on locations with i at least 2 days before
  the first day of M; scored 2018-01 .. 2026-06.

## 4. Selection and book
- MAIN: locations whose score is >= the 80th percentile (top 20%) of all OOS scores of the same model from 2018-01 to the start
  of the month (causal). Reported only: top 10%, top 40%, all locations (no model).
- Max 3 open positions; same-bar signals highest score first. Evaluated 2019-01-01 .. 2026-06-30.

## 5. Pass / fail (MAIN). CORE = LEVELS (trial 4) + 0.5 x COMPRESS (trial 6); COMBINED = CORE + 0.5 x this engine
- S0 premise: out-of-sample AUC of the size model >= 0.60 in OLD and in RECENT.
- S1 this engine alone: R per unit risk > 0 in OLD and in RECENT; day-clustered t >= 2 on ALL; R per unit risk on ALL > 95th
  percentile of the random-pick placebo (200 runs, same yearly counts from all location OCO trades, same book).
- S2 cost x2: R per unit risk on ALL > 0.
- S3 independence: daily and monthly correlation with CORE <= 0.10.
- S4 COMBINED better than CORE in OLD and RECENT: return / |max drawdown| higher AND positive months % >= CORE's.
- S5 our bar for COMBINED, ALL and RECENT: positive months >= 70% and R without the best 10% of active days > 0.
Verdict: MEETS OUR BAR (S0-S5), USEFUL ENGINE (S0-S4), FAIL otherwise. Nothing may change after the run.
