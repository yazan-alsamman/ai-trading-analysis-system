# CV1 exploration (after the verdict)

Fadi, 2026-12-10: the 90 CV1 shots are exploration only. Nothing here is a test result; any claim
needs CV-5 with a fresh T1. The pixel reader below was developed while looking at these same 90
images, so its numbers here are optimistic.

- `dump_bars.py`: last 150 Binance archive bars per shot (`bars150.json.gz`, kept on Drive
  trading-chart-vision/cv1, sha256 in `results/bars150.sha256`; not committed, Binance data).
- `eval_pixels.py`: scores three readings with the frozen `cv1/score.py`:
  `det` (CV1 detector arm, LLM axis), `det_ocr` (same boxes, axis by OCR),
  `pix` (`chartvision/pixels.py`: OCR axis + candles read by colour + `compute_levels`).

## First run (2026-12-10, `results/`)
| reading | median error (ATR) | <= 0.5 | >= 1 |
|---|---|---|---|
| LLM (CV1) | 0.98 | | |
| det (CV1) | 0.63 | | |
| det_ocr | 0.52 | | |
| pix | **0.22** | 77/90 | 2/90 |

Axis read by OCR on 90/90 (the LLM gave no usable axis on 7). Every cell median <= 0.47.
Pixel ATR is ~0.86 of the archive's (gaps between bars and thin wicks are lost).
