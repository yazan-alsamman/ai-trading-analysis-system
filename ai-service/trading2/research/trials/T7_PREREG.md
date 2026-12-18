# Pre-registration, trial 7: the LEVELS method on the S&P 500 (#USSPX500) as a third engine

- Version 1.0, written 2026-12-07 BEFORE any S&P 500 level break was simulated. Frozen by SHA-256 in
  `research/trials/T7_PREREG.sha256`. Trial 7 of 15.
- Why: gold intraday ideas are exhausted (30+ partner ideas failed in TRIAD, 6 trials here). The proven method (model-ranked
  level breaks) has never been run on the S&P 500 (it was kept as an untouched holdout in TRIAD's Nasdaq work). Equity level
  breaks earned in gold's losing months (Nasdaq: +32R in v1.2's losing months, monthly corr -0.07).
- Known risk: Nasdaq with this method failed its 2026 one-shot (-0.073R, 31 trades), and S&P is highly correlated with Nasdaq.
  The FxPro commission on #USSPX500 is NOT confirmed (the MT5 specification does not show it; #US30 was confirmed at
  $1.5 per lot per side). Two cost scenarios are fixed below; the verdict that counts is the one matching the confirmed
  commission.

## 1. Data
- `D:/trading_senior/data/processed/drivers/USSPX500_M1.parquet` + `data/lockbox/drivers/USSPX500_M1.parquet` (UTC, spread in
  index points), cleaned in memory with tsr.data.clean using the NAS100 rules (drop the 17:00 NY junk bar, carry zero spreads).
  Cut at 2026-06-30 21:00 UTC (our HOLDOUT not read). Contract: 1 lot = $1 per index point.
- Calendar: the same USD news calendar as gold (dev + lockbox files).

## 2. Method = the frozen v1.2 recipe, unchanged and not tuned on S&P
- Levels PD / PW / ASIA / H4 / ROUND with the index round grid "pct:0.01" (as NAS100 in tsr.costs.INSTRUMENTS).
- First M1 close through a level, 30 min .. 22 h after the 18:00 NY reopen; market entry at the next open; SL 1.5 x H1 ATR(24);
  no TP; exit 5 min before USD high-importance news or 16:55 NY (no overnight, so no swap).
- S&P's OWN LightGBM model (v1.2 PARAMS and features, label r > 0 under scenario A costs), yearly walk-forward (model for year Y
  trained on entries before Y), test years 2018..2026; causal thresholds as trial 4 (95th / 98th percentiles of the arm's own
  OOS scores of 2018..Y-1); top 5% -> 1R, top 2% -> 2R; max 3 open; evaluated 2019-01-01 .. 2026-06-30.

## 3. Costs (contract 1, so $ per lot = index points)
- A (no commission): spread = max(bar spread + 0.3, 0.5) points, slip 0.1 market / 0.25 stop.
- B (commission $1.5 per lot per side): A + 3.0 points round trip.
- Stress (cost x2) of each: spread x2, buffer x2, slips x2, commission x2.
- The model and the picks come from scenario A; scenario B re-simulates the same picks with B costs.

## 4. Books
- CORE = LEVELS (trial 4 main) + 0.5 x COMPRESS (trial 6). SPX book in its own R units (1R / 2R).
- COMBINED = CORE + 0.5 x SPX (1.0 x reported, not gated). Daily R by NY trading day of entry; all trading days of gold
  (days without trades = 0). Windows OLD 2019-2023, RECENT 2024-01 .. 2026-06, ALL.

## 5. Pass / fail, per cost scenario (fixed now)
- S1 SPX alone: R per unit risk > 0 in OLD and in RECENT; day-clustered t >= 2 on ALL; R per unit risk on ALL > 95th percentile of
  the random-pick placebo (200 runs, same yearly counts and 2R/1R mix from the same filled breaks, same 3-position book).
- S2 SPX cost x2: R per unit risk on ALL > 0.
- S3 Independence from CORE: daily and monthly correlation <= 0.10 (ALL).
- S4 COMBINED better than CORE in both OLD and RECENT: return / |max drawdown| higher AND positive months % >= CORE's.
- S5 Our stability bar for COMBINED, on ALL and on RECENT: positive months >= 70% and R without the best 10% of active days > 0.
Verdict per scenario: THIRD ENGINE MEETS OUR BAR (S1-S5), USEFUL THIRD ENGINE (S1-S4), FAIL otherwise.
Nothing in the method, costs, weights or windows may change after the run.
