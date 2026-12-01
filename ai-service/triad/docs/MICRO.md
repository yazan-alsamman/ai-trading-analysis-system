# MICRO — a micro-context detector (user idea, 2026-11-30)

Idea (user): instead of models that end up learning the big trend (TRIAD's profit = ~20 trend days), find good trades from the
CURRENT micro context only (M1 / M5 / M15), so the book earns on normal days too. Stops must stay realistic: 0.3–0.55 % of price
(≈ $7–13 in 2024, $13–25 in 2026), never M5-ATR-sized.

## Step 0 — is there ANY direction information in micro-only features? (registered 2026-11-30, before any result)

**Data:** GOLD M1 2019-01 → 2025-12 (dev data; 2026 not used). Walk-forward by year: train on all earlier years (from 2019),
test 2020, 2021, 2022, 2023, 2024, 2025. Verdict years = **2020–2024**; 2025 reported.

**Moments:** every M5 close from 18:30 to 14:55 NY (so ≥ 2 h remain before 16:55), skipping the 10 min before a USD
high-impact release.

**Distance:** S = 0.4 % of the price at the moment (middle of the user's band).

**Labels (from the next M1 open, until 4 h or 16:55 NY, whichever comes first):**
- **DIR** = 1 if price reaches +S before −S, 0 if −S before +S. Rows where neither is reached are dropped for DIR.
- **MOVE** = 1 if either ±S is reached within 2 h (stage-1 label, direction-free).

**Features — micro only (nothing from H1 / H4 / D1, no daily levels, no day move):**
- returns over 1, 3, 5, 10, 15, 30, 60 min ÷ M5 ATR(14);
- last three M5 candles and the last M15 candle: body ÷ range, upper wick ÷ range, lower wick ÷ range, close location;
- position inside the last 30- and 60-min range; 30/60-min range ÷ M5 ATR (compression);
- M1 return volatility last 15 min ÷ last 60 min; tick volume last 15 min ÷ last 120 min; spread now ÷ 60-min median;
- micro breaks: close beyond the previous 30/60-min high/low; sweep-and-reclaim (last 5 min poked beyond the prior 60-min
  high/low and closed back inside);
- minutes since the 60-min high and since the 60-min low; distance to the nearest $5 and $10 level ÷ S;
- time of day, weekday (not directional).

**Model:** LightGBM classifier (the project's PARAMS), 3 seeds averaged.

**Measured per test year:**
1. DIR AUC, and the q95 of 200 within-year label shuffles (placebo).
2. **Trend-leak check:** DIR AUC inside each 4 h-trend stratum (sign of the 4 h return before the moment, rows split into
   with-up / with-down). If the micro info is only disguised trend, the AUC inside the strata falls to ≈ 0.50.
3. Economics: top 10 % of rows by |p − 0.5|, trade the predicted side with stop = S and target = S → net R = hit − miss − cost ÷ S
   (FxPro Raw cost ≈ spread + $0.07 + slip).
4. MOVE AUC (stage 1), reported.

**GO to MICRO-1 only if ALL hold:**
- DIR AUC ≥ 0.52 AND above its shuffle q95 in ≥ 4 of the 5 verdict years;
- mean within-stratum DIR AUC ≥ 0.515 in ≥ 4 of 5 years (information beyond the trend);
- top-10 % net R > 0 in ≥ 4 of 5 years.

Otherwise **STOP**: micro-only context has no usable direction information on gold at this stop size, and MICRO-1 is not built.

Files: scripts/micro_step0.py → reports/micro_step0.md.

### Step 0 result (2026-11-30) — reports/micro_step0.md → **STOP**
364k moments 2019–2025, 160k with a ±0.4 % hit. DIR AUC 0.486–0.527 (2020–2025), above the shuffle q95 only in 2023; within-trend
AUC the same (0.484–0.527) → 1/5 and 1/5; top-10 % net R negative in EVERY year (−0.02 to −0.08R, hit 46–52 %).
MOVE AUC 0.68–0.81: micro features know WHEN gold will move, not WHERE. The two-stage idea doesn't rescue it: DIR is already
measured only on rows where a move happened. Micro-only context has no usable direction information on gold at realistic stops;
MICRO-1 is not built. Same family of findings as FLOW-T, burst scalps, Phase N and the models→rules programme.
(First run aborted on a µs/ns unit bug in the news/horizon filter; fixed before any result was produced.)

## TIMING check — does micro MOVE information improve TRIAD's own trades? (registered 2026-11-30, before any result)
Research only: nothing live changes. Question: are TRIAD trades entered when a move is NOT expected (low MOVE probability) worse?

**MOVE model:** the Step 0 micro features and MOVE label (±0.4 % of price reached within 2 h), LightGBM (PARAMS, 1 seed), trained
on the Step 0 M5 grid of all years before the test year (from 2019). Scored at each trade's signal bar (the M1 bar before entry;
M5/M15 features from the last completed bucket). The skip threshold = the 20th percentile of the model's predictions on the
PREVIOUS year's grid rows (causal).

**Books:**
- TREND: data/processed/intra5_cd_tp2_book.parquet, years 2024, 2025, 2026.
- SWARM: 2024–2025 = Phase H TOP-7 $15 proxy (regime_gate_swarm_books, skip stop/ATR < 0.6); 2026 = the real arm F book.
- LEVELS: 2026 lockbox trades only (reported, not judged; ~200 trades).

**Filter F20:** skip a trade when its MOVE probability < the threshold. (F40 = 40th percentile, reported only.)

**PASS for a brain (TREND, SWARM), in ≥ 2 of its 3 years:**
1. avg R of the skipped trades < avg R of the kept trades;
2. filtered daily ret/DD > the q95 of 500 random skips of the SAME number of trades in that year;
3. filtered total R ≥ 90 % of the unfiltered total R.
If both brains pass → candidate for a TRIAD v3 *shadow* track (user decision). Otherwise STOP: micro timing doesn't help TRIAD.

Files: scripts/micro_timing.py → reports/micro_timing.md.

### TIMING result (2026-11-30) — reports/micro_timing.md → **STOP**
F20 passed 0/3 years for TREND and 0/3 for SWARM. In 2026 the skipped (low-MOVE) trades were BETTER than the kept ones (TREND
+0.345 vs +0.211R, SWARM +0.439 vs +0.263R); SWARM's R is flat across MOVE quintiles (0.18–0.24); TREND's lowest quintile is weakest
pooled (+0.065R) but not every year. The causal threshold also drifts with the rising volatility (2024–25 skipped 35–45 %, not 20 %).
TRIAD's trades already sit in moving markets; micro MOVE timing adds nothing. The micro thread is closed.
