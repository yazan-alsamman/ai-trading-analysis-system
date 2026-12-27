# INTRA-NQ — the INTRA-5 C+D machine on Nasdaq 100 (pre-registered 2026-11-27, before any result)

Goal: an intraday book on a DIFFERENT market with LOW daily correlation to INTRA-5 (gold), same honest machine.
Data: FxPro NAS100 M1 2016-03 → 2026-11-23 (`load_bars("NAS100", allow_lockbox=True)`; the Nasdaq lockbox was already spent
on NQ v1.1, so 2026 is not a clean holdout). Costs: `INSTRUMENTS["NAS100"]` (spread × 1.5, no commission).
Round levels: `pct:0.01` grid. No swap (every trade closes by 16:55 NY the same trading day).

## Candidates (both sides are rows; the model picks the side) — identical rules to INTRA-5
- PULLBACK: 60-min move ≥ 0.3 × H1 ATR, 15-min the same way, 5-min against; 15-min cool-down per side.
- LEVEL: first close-through break per trading day of PD / PW / ASIA / H4 / ROUND levels.
- Window: 30 min after the 18:00 NY open → 10 min before the trading-day end. Session-time features use minutes since 18:00 NY
  (DST-aware); nothing reads past the signal bar (lesson: a cash-open feature once leaked the next morning's gap).

## Template
Market entry at the next M1 open; stop = 1 × H1 ATR (fixed at entry); exits 16:55 NY or 5 min before the next USD high-impact
release. MAIN management = no target. SECONDARY = TP 2R (same entries, management only). Honest R = net P&L ÷ stop.

## Model (C+D) and book
3 LightGBM regressions (pipeline PARAMS, seeds 0/1/2) on net no-target R clipped to [−1.2, 4], mean prediction; for each month
M (2017-01 → 2026-11) trained on the 12 months before M. Threshold for M = quantile giving 5 rows/trading day over the previous
3 months' OOS scores (evaluation from 2017-04). One side per entry minute (higher score), no position cap.

## Placebos (20 seeds each, 2025-01 → end): P-SIDE (same minutes, random side), P-PICK (same count per month, random rows).

## Gates (current regime = 2025-01 → end of data), for MAIN; TP2 reported against the same gates
1. Net R per trade > 0 and t ≥ 2;
2. above the 95th percentile of BOTH placebos;
3. 2024-01 → end net R per trade > 0;
4. daily correlation with INTRA-5 (`data/processed/intra5_daily_R.parquet`, column `intra5_cd_tp2_R`, NY date) ≤ 0.10 over
   2024-01 → end;
5. combined daily book (INTRA-5 TP2 + INTRA-NQ at weight 0.5 and at 1.0) has higher return ÷ max DD than INTRA-5 alone over
   2024-01 → end (both weights must pass).
Also reported: daily Sharpe, max DD, trades/day, R by year. ONE run; no tuning after results.
