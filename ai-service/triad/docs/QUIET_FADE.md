# QUIET-FADE: mean reversion on days forecast to be quiet (pre-registered 2026-11-27, before any QUIET-FADE trade result)

## Why
INTRA-5 (C+D, TP 2R) earns on trend days and loses on range days. INTRA-REV failed because it looked for reversion on all days:
its model learned to fade pullbacks inside trend days (corr with INTRA-5 +0.13). QUIET-FADE picks the days IN ADVANCE with the
01:59 NY range forecast and only trades reversion on those days.

The quick check (reports/quiet_fade_check.md) passed its pre-set criterion, but only weakly: INTRA-5 averages +0.33 R/day on the
quietest 40% of days vs +0.92 on the rest (2024 → end). Model-free reversion is −0.052 vs −0.064 R/trade (a difference within
noise), negative on both. Low prior odds. One run.

## Day filter (known at 01:59 NY)
- Forecast: walk-forward ridge (scripts/quiet_fade_check.py → data/processed/quiet_fade_forecast.parquet). Each year Y is predicted
  by a model trained on years < Y. Target = log(rest-of-day range ÷ daily ATR).
- Expected rest-of-day range in $: **E = exp(pred) × daily ATR**.
- Quiet day = forecast in the bottom 2 quintiles of the previous 250 days' out-of-sample forecasts (**quietest 40%**).
- Trading only between 02:00 and 16:55 NY on quiet days.

## Candidates (M1 closes; both sides are rows; the model picks the side)
| code | family | trigger | trigger side |
|------|--------|---------|--------------|
| 0 | TWAPX | \|close − TWAP\| ≥ 0.30 × E (TWAP = the trading day's running mean close since 18:00 NY) and the last 5 min moved back toward the TWAP. 30-min cool-down per side. | toward the TWAP |
| 1 | SESSREJ | London (02:00–11:00 NY) or New York (08:00–16:55 NY) session: a new session high (low) was made in the last 15 min (at least 15 min into the session), and the close is now ≥ 0.10 × E below (above) it. 30-min cool-down per side and session. | away from the extreme |
| 2 | PDFAIL | the close goes through yesterday's high (low) (PDH/PDL, `tsr.features.context_arrays`) and closes back on the inside within 15 min. The candidate is the re-close bar, the first per level per day. | back inside |

`with_trigger` = 1 for the trigger's side.

## Trade template (fixed, honest)
- **Entry:** market at the next M1 open.
- **Stop:** 0.20 × E, fixed at entry (≈ 0.9 × H1 ATR).
- **Target:** +1.0 × stop.
- **Time stop:** 90 minutes.
- **Hard exit:** 16:55 NY, or 5 min before the next USD high-impact release (`tsr.features.next_news_utc`, calendar `load_all`).
- **Costs:** `tsr.costs.GOLD_FXPRO_RAW`, using `tsr.backtest.simulate`. R = net P&L ÷ the stop fixed at entry.

## Features
Everything is known at the signal close:
- INTRA-5 context (`tsr.intra5.CTX`), `family`, `with_trigger`, `side`;
- the forecast `pred` and E ÷ H1 ATR;
- side-signed (close − TWAP) ÷ E;
- the range used so far since 02:00 ÷ E;
- distance to the session high and to the session low ÷ E;
- trend so far |close − 02:00 open| ÷ range since 02:00;
- TWAP crosses since 02:00;
- minutes since the session high and since the session low;
- minutes since 02:00.

## Model and book (the C+D machine, longer window)
- **Model:** 3 LightGBM regressions (`tsr.pipeline.PARAMS`, seeds 0/1/2) on net R clipped to [−1.2, 4], mean prediction.
- **Training:** retrained every month on the **24 months** before the test month (longer than INTRA-5's 12 because quiet days
  are only 40% of days). Only training rows whose trade EXITED before the test month starts are used. A month is skipped if
  fewer than 1,500 training rows remain.
- **Threshold:** the score quantile that selects **3 rows per quiet day** over the previous 3 months' out-of-sample scores (quiet
  days in those months).
- **Book:** one side per entry minute (the higher score), no cap.

## Placebos (20 seeds each)
- **P-SIDE:** the selected minutes, each with a random side.
- **P-PICK:** the same number of random candidate rows from the same month.

## Gates (each checked over 2024-01 → end AND separately 2025-01 → end; all must pass)
1. Net R per trade > 0 with t ≥ 2.
2. Above the 95th percentile of P-SIDE and of P-PICK (avg R).
3. 2017–2023 (from the first modelled month) avg R ≥ −0.03 (checked once).
4. Daily correlation (NY calendar date of entry; 0 on days with no trade; all trading days in the window):
   - with INTRA-5 `intra5_cd_tp2_R` ≤ 0;
   - with v1.2 `v12_R` ≤ 0.10. The v1.2 series ends 2026-11-05, so its window ends there.
5. Portfolio (window ends 2026-11-05): v1.2 × 1 + INTRA-5 × 0.5 + QUIET-FADE × 0.5 must have a higher total ÷ max daily-equity DD
   than v1.2 × 1 + INTRA-5 × 0.5.

**Reported:**
- daily Sharpe, max DD and trades/day;
- R by year and by family;
- QUIET-FADE's R/day on INTRA-5's losing vs winning days.

**Verdict:**
- **PASS** = all gates in both windows.
- Otherwise **FAIL**, with the failed gates named.
- No changes after the run. The live stack is not touched.

Files: scripts/quiet_fade_build.py (rows → data/processed/quiet_fade_rows.parquet) and scripts/quiet_fade_model.py
(→ reports/quiet_fade.md).
