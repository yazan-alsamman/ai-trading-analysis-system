# CV-5 results (PREREG_CV5, approved by Fadi at ab19872)

Run once, 2026-12-10, on T5 (96 shots, 8 new symbols x 4h/D1) and G5 (6 PAXGUSDT 4h, secondary).
Order: shots taken and hashed (fa078d3), checks before any run (74b0ece), detector arm in Colab
and reader arm in Claude's sandbox (tesseract 5.3.4) committed before the LLM answers were seen
(9f03749), LLM arm in the production backend container (17:34-17:47 UTC), scoring with the frozen
`cv5/run_score.py` on the Binance public archive (294 month files fetched in Colab). Frozen code
checked against `cv5/FROZEN_SHA256SUMS` at every step. Arm outputs: `ARMS_SHA256SUMS`.

## H-CV5: SUPPORTED

| | T5 (n = 96) |
| --- | --- |
| Reader median error | **0.28 ATR**, bootstrap 95% CI **0.25 to 0.34** (gate: upper end <= 0.5) |
| LLM median error | 1.02 ATR |
| Wilcoxon one-sided (LLM - reader > 0) | W+ 4549, p 2.4e-16 (gate: < 0.05) |
| Hodges-Lehmann shift | 0.72 ATR, CI 0.63 to 0.82; block bootstrap over 16 cells 0.61 to 0.83 |
| Cells with HL > 0 | 16 of 16 (reader median per cell 0.10 to 0.49) |

Both conditions hold. Nothing was excluded: legend close matched the archive on 102 of 102.

## Beside it (not gating)

- 4h: reader 0.30 vs LLM 1.15 (n 48, p 3e-9). D1: 0.27 vs 0.89 (n 48, p 6e-9).
- Live-price label in range (n 27): reader 0.29 vs LLM 1.21, p 1.3e-5.
- 300-bar truth: reader 0.39 vs LLM 1.05, HL 0.64, p 1e-15.
- Split around the reader's own read last close (no archive close, as in production): reader 0.28,
  HL 0.72, p 4.5e-16. The reader's last close is off the archive close by a median 0.04 ATR
  (90th percentile 0.24; worst T5-94 at 2.9 ATR).
- By answering model: Nemotron 94 (LLM 1.01 vs reader 0.28, p 5.5e-16), Gemini 1 (T5-49),
  no answer 1 (T5-35, timeout, scored as empty, error 2).
- No usable axis: LLM 1, reader 0. False levels (> 1 ATR from every true level): LLM 112, reader 37.
- Reader above 0.5 ATR on 19 of 96 shots; worst T5-94 (1.29, wrong last close), T5-40 (1.14).
- **G5 gold (n 6, about 4 distinct windows, sanity check only)**: reader 0.16 vs LLM 1.12,
  every shot reader <= LLM (G5-04 close: 0.51 vs 0.54).

## Not done yet

- Serving cost (section 6): p50/p95 of the reader on the production server, one thread; the
  serving requirement is p95 <= 1.5 s. Needs a timed run on srv1614440.
- Licence (section 8): the reader still uses the Ultralytics v4 model for the plot area, so serving
  needs the AGPL choice of PREREG_CV1 section 8.
- Deviation to report: images are 1408 x 636, not 638 (`t1_CAPTURE_NOTE.md`).

Per shot: `t5/per_shot.csv`, `g5/per_shot.csv`; full numbers: `t5/results.json`, `g5/results.json`.
