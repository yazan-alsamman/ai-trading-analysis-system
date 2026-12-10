# Chart reader (CV-5)

Support and resistance read from an uploaded chart screenshot's own pixels, without an LLM.
It is used only when the platform has no candles for the chart (the levels engine was skipped,
`engine_skipped` is set). The vision model still gives the symbol, timeframe, patterns and
summary; its own levels are kept in `model_reading`.

## Evidence

`chart-vision/PREREG_CV5.md` (approved by Fadi at ab19872) and
`chart-vision/cv5/results/RESULTS.md`: on 96 fresh TradingView screenshots of 8 new symbols the
reader's median error was 0.28 ATR (95% CI 0.25 to 0.34) against 1.02 ATR for the production
LLM, Wilcoxon p 2e-16, better in 16 of 16 symbol x timeframe cells. Gold (6 shots, secondary):
0.16 vs 1.12.

Serving cost on the production server (1 CPU): p50 1.26 s, p95 1.508 s. The PREREG asked for
p95 <= 1.5 s; Yazan accepted the 8 ms miss on 2026-12-10, recorded as a deviation in RESULTS.md.

## How it runs

- `chart-reader/` container (onnxruntime + tesseract, no torch, no Ultralytics package), one
  worker, one thread, port 8004, not published. Only the backend calls it.
- `chartvision/pixels.py`, `chartvision/levels.py` and `cv5_read.py` are byte copies of the
  frozen CV-5 files; `tests/test_frozen.py` checks their sha256. Any change to them is a new
  experiment (CV-6) with fresh screenshots and a new PREREG.
- `detector.py` reproduces the Ultralytics 8.3.240 plot-area box with onnxruntime alone.
  `verify_cv5.py IMAGES best.onnx` compares it with the committed CV-5 arms on the 102 shots.
- The served levels are split around the reader's own last close (at most 3 per side). In the
  experiment they were split around the Binance archive close, which is not known when serving.

## Turning it on

1. Copy the v4 `best.onnx` (sha256 `102e1b64...2e1782`) to
   `/opt/trading/models/chart-reader-v4/best.onnx` on the server. Any other file is refused.
2. After the deploy, `docker compose ... ps chart-reader` must be healthy and
   `GET /health` inside the network must show `"model_loaded": true`.
3. Set `CHART_READER_ENABLED=true` in `/opt/trading/.env` and restart the backend.

Off (the default) or unavailable: the model's levels stay, and `reader_skipped` says why.

## Licence

The detector was trained with Ultralytics YOLO (AGPL-3.0), so the repository is licensed under
AGPL-3.0 (`LICENSE`, Yazan's decision 2026-12-10). The source is public, which AGPL requires for
a network service.
