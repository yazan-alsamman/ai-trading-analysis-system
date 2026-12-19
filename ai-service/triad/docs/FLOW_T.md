# FLOW-T — short gold trades from tick flow (pre-registered 2026-11-27, before any result)

Data: FxPro GOLD ticks, data/ticks/GOLD (489 days, 2025-01-02 → 2026-11-23; bid/ask/flags). Quote updates = ticks whose flags
contain BID (2) or ASK (4); exact duplicates dropped. Minute features are aligned to the M1 research bars (factory_common.load).
Why now: cost ÷ H1 ATR is ≈ 0.024 in this regime (0.156 in 2016-23), so short holds are no longer eaten by costs.

## Invented flow features (per closed minute; side-signed where directional)
- **intensity:** quote updates in the minute ÷ the mean of the previous 60 minutes ("burst"); also 5-minute version.
- **imbalance:** (bid upticks − downticks) ÷ (upticks + downticks) over 1, 5, 15 minutes.
- **efficiency / absorption:** |net bid change| ÷ path length (Σ|Δbid|) over 1 and 5 minutes (low = many ticks, little progress).
- **late push:** imbalance in the last 20 s of the minute minus the first 40 s.
- **longest run:** the longest same-direction uptick/downtick run in the minute ÷ upticks + downticks.
- **spread:** mean and max spread in the minute ÷ the 60-minute median spread.
Plus the INTRA-5 context features (trend H1/H4, momentum, volatility regime, levels ahead/behind, time).

## Candidates and template
- Candidate minute: burst ≥ 2.0 OR |5-minute imbalance| ≥ 0.25; 5-minute cool-down; 30 min after the 18:00 NY open → 10 min
  before the day end. Both sides are rows; the model picks the side.
- Entry next M1 open; stop 0.5 × H1 ATR; target 1R; time stop 30 minutes; also 16:55 NY / 5 min before USD high-impact news.
  FxPro Raw costs (bar spread + buffer + commission). Honest R.

## Model and selection
- 3-seed LightGBM regression on net R clipped to [−1.2, 1.2]; trained monthly on the previous 6 months (data is short).
- Threshold for month M: the quantile that gives 5 rows per trading day over the previous 2 months' OOS scores; one side per
  minute; no cap. First tradable month 2025-09 (6 months of training + 2 months of OOS scores) → test 2025-09 → 2026-11.

## Gates (test period 2025-09 → end)
1. Net R per trade > 0 with t ≥ 2;
2. above the 95th percentile of both placebos (P-SIDE, P-PICK; 20 seeds);
3. both halves of the test period positive (the sample is short);
4. daily correlation ≤ 0.10 with INTRA-5 (intra5_cd_tp2_R) and with v1.2 (data/processed/v12_daily_R.parquet);
5. the 3-book portfolio (v1.2 1R + INTRA-5 0.5 + FLOW-T 0.5) has higher return ÷ max DD than v1.2 + INTRA-5 over the test period.
One run. Frozen live stack untouched.
