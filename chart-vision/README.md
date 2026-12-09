# chart-vision: our own chart-reading model (v0, exploratory)

A detector (YOLO11n for v0-v1, YOLO11s for v2-v4, about 38 MB as ONNX) that finds, on a chart
screenshot, what the backend's chart engine (`backend/app/vision/engine.py`) computes from real
candles: confirmed swing highs and lows, the support and resistance levels, the last candle and the
candle pane. The goal is to read charts of any instrument without the hosted vision model, and to
replace it step by step.

**Nothing here is served.** Serving needs a registration (what is measured, on which split, what
passes) approved by Fadi. No direction or outcome is labelled or learned.

## How the labels are made

`chartvision.dataset` takes real candles, cuts random windows (60-220 bars, 5m to D1), draws each one
in a random style (themes, colours, sizes, fonts, grid, price tag, moving averages and volume as
distractors, JPEG and downscaling) and writes YOLO labels from `levels.py` on exactly the bars drawn.
`levels.py` is a copy of the engine's level code; `tests/test_levels.py` checks it against the
engine's own source on every run, so the two cannot drift apart.

Classes: `swing_high`, `swing_low`, `support`, `resistance`, `last_candle`, `plot_area`. With two
price labels read from the axis (the hosted model already returns `price_axis`), every box maps back
to a price.

## Data rules

- Candles: public Binance klines (`python -m chartvision.binance`, PAXG for gold plus BTC/ETH/BNB, 2018-2023) when Dukascopy is down, public Dukascopy bid candles (`python -m chartvision.dukascopy`, 2012-2023 by default:
  1h/4h/D1 from the monthly hour files, 5m/15m from two random 6-week M1 blocks a year), the ai-service
  research store (`--store`), or any CSV with `ts_utc,open,high,low,close`. None goes into git.
- Any input with a bar on or after 2026-01-09 22:00 UTC (the lockbox start on the server clock) is
  refused, not trimmed.
- Splits by a window's last bar: train 2012-2021, val 2022-2023, test 2024 to the lockbox. The test
  split is built only with `--test N`, once, after the registration.

## Run

    pip install -r requirements.txt
    python -m chartvision.dukascopy --out build/candles
    python -m chartvision.dataset --csv-dir build/candles --out build/ds --train 20000 --val 2000
    pytest -q

Training and ONNX export: `train_colab.ipynb` (Colab GPU; downloads the candles itself).

## First numbers (2026-12-03, smoke run, not a result)

200 images, 3 epochs on CPU, only to check the pipeline: export works, the ONNX file is 10.3 MB,
input 960 x 960, 0.20 s per image on one CPU thread, peak memory 260 MB for the whole process.
The production server has about 2.7 GB free and no swap: a separate container with a 512 MB limit
fits; inside news-nlp it does not (831 of 1200 MB already used).

## Next

1. Train on Colab, look at val mAP per class.
2. A small set of real screenshots (TradingView, MT5, phone) labelled by hand, to measure the gap
   between drawn and real charts.
3. A registration for Fadi: metrics (level error in ATR, swing recall), the test split, the bar to pass.
4. Only then: a `chart-vision` container (ONNX Runtime, 512 MB) and a backend switch next to the
   hosted model, with Arabic text from the engine's templates.
