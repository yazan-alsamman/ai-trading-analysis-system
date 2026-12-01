# Data foundation (Phase 0)

## Source
- `data/raw/GOLD_M1_201501020000_202611052359.csv`: FxPro MT5 "Export bars", tab-separated. The file holds daily bars for 2015-01 to 2015-09, then H1 bars, and true M1 bars only from 2016-01. Only the M1 part is used.
- `data/XAUUSD_manifest.json` stores SHA-256 hashes of the raw file and both parquet outputs.

## Time
- The server clock is **Europe/Athens** (UTC+2/+3 on EU DST dates). We checked this on 2,253 of 2,263 daily reopens, which land at exactly 18:00 New York.
- All stored timestamps are **UTC**. Each one marks the bar's open minute.

## Cleaning rules (applied the same way to dev and lockbox)
1. Drop bars before 2016-01-01, the non-M1 history.
2. Drop the single bar printed at **17:00 New York** inside the daily maintenance break. There were 1,215 such bars, all with zero spread and off-market prices, and they caused 87% of the range outliers.
3. A spread of 0 is not a real quote, so it is replaced by the last real spread. This affects about 0.3% of bars, mostly in early 2016 and at reopens.
4. Real news spikes are kept, for example the NFP/CPI bars and the 2017-06-26 flash crash. The backtester has to handle them, not the data layer.

## Spread caveat
The MT5 bar `<SPREAD>` field is a single value per minute and is likely the minimum, so it understates the real cost. The median fell from about $0.25 (2018–2023) to about $0.10 (2024+). Phase 1's cost model must add a conservative buffer and the account's commission.

## Lockbox
- **Start: 2026-01-10 00:00 UTC.** File: `data/lockbox/XAUUSD_M1_lockbox.parquet`, holding 292,698 bars through 2026-11-05. The file is marked read-only.
- `tsr.data.load_bars()` refuses any range past the lockbox start unless `allow_lockbox=True` is passed. Only the final evaluation may pass that flag, and only once, after the strategy, model, thresholds and trade management are frozen.
- If the lockbox gets used for any decision, it stops being a test set. In that case we need fresh forward data (paper trading) instead.

## Dev set
`data/processed/XAUUSD_M1.parquet` has 3,540,134 bars covering 2016-01-03 → 2026-01-09 UTC. Quality report: `reports/phase0_data_quality_XAUUSD.md`.
