# INTRA-REV: gold intraday mean reversion, built to make money where INTRA-5 loses (pre-registered 2026-11-27, before any trade result)

## Why (reports/intra_rev_diagnosis.md)
INTRA-5 (C+D, TP 2R) wins on TREND days and loses on the others. 2024 → end:
- trend ratio |close − open| ÷ range is 0.57 on its ≥ +1R days vs 0.43 on its ≤ −1R days (Spearman ρ +0.15 with its day R);
- in the mid-trend tercile with many TWAP crosses it averages −0.99 / −0.27R a day, and in the high-trend tercile +2.7 to +4.9R;
- the day's high comes later on its winning days (14:00 vs 10:00 NY median).

Failed level breaks are not a discriminator: about 70% of the first close-through breaks close back inside within 15 minutes
on every kind of day. They are still a natural reversion trigger.

**Hypothesis:** fades of stretched or rejected moves earn on the non-trend days that INTRA-5 loses, and the monthly model
(the same machinery as INTRA-5) learns when the day is a range day.

## Candidates (both sides are rows; the model picks the side). Window as INTRA-5: 30 min after the 18:00 NY open → 10 min before the day end.
| code | family | trigger (at an M1 close) | trigger side |
|------|--------|--------------------------|--------------|
| 0 | FAILBRK | a v1.2 first close-through level break (PD/PW/ASIA/H4/ROUND) whose price closes back on the other side of the level within 15 min; the candidate is at that re-close bar (first one only) | back into the range (fade the break) |
| 1 | STRETCH | \|close − today's TWAP\| ≥ 1.0 × H1 ATR and the last 5 min moved back toward the TWAP; 30-min cool-down per side | toward the TWAP |
| 2 | EXTREJ | a new trading-day high (low) was made in the last 15 min and the close is now ≥ 0.4 × H1 ATR below (above) it; 30-min cool-down per side | away from the extreme |

`with_trigger` = 1 for the trigger's side.

## Features
INTRA-5's context features (`tsr.intra5.CTX`), plus:
- `family`, `with_trigger`;
- side-signed distance to the TWAP ÷ H1 ATR;
- distances to today's high and today's low ÷ H1 ATR;
- today's trend ratio so far: |close − day open| ÷ the range so far;
- TWAP crosses so far today;
- failed breaks so far today;
- minutes since today's high and today's low.

## Trade template (fixed, honest)
- **Entry:** market at the next M1 open.
- **Stop:** 0.75 × H1 ATR.
- **Target:** +1.0 × stop.
- **Time stop:** 90 minutes.
- **Hard exit:** 16:55 NY, or 5 min before the next USD high-impact release.
- **Costs and R:** FxPro Raw (`tsr.costs.GOLD_FXPRO_RAW`); R = net P&L ÷ the stop fixed at entry.

## Model and book (identical to INTRA-5 C+D)
- **Model:** 3 LightGBM regressions (pipeline PARAMS, seeds 0/1/2) on net R clipped to [−1.2, 4], mean prediction.
- **Training:** trained monthly on the 12 months before the test month (walk-forward, 2017 → 2026-11).
- **Threshold:** the score quantile that would have selected 5 rows per trading day over the previous 3 months' out-of-sample scores.
- **Book:** one side per entry minute (the higher score), no cap on open positions.

## Placebos (20 seeds)
- **P-SIDE:** the selected minutes with a random side.
- **P-PICK:** the same number of random rows from the same month.

## Gates (2025-01 → end unless stated)
1. Net R per trade > 0 with t ≥ 2.
2. Above the 95th percentile of both placebos.
3. 2024 → end positive.
4. Daily correlation with INTRA-5 (`intra5_cd_tp2_R`, NY calendar date of entry) ≤ 0.10 over 2024 → end.
5. Combined daily book, INTRA-5 TP2 + INTRA-REV at 0.5 and 1.0: higher return ÷ max DD than INTRA-5 alone over 2024 → end (at least one weight).

**Reported:**
- daily Sharpe, max DD, trades/day, R by year;
- INTRA-REV's R on INTRA-5's losing days vs winning days.

One planned run. No tuning after it.
