# CV1 results (T1, N = 90), run 2026-12-09

PREREG approved by Fadi at 13be875. Checks before any run: 37bf53d (90/90 closes match, none excluded).

## Runs
- **Detector arm**: Colab CPU, ultralytics 8.3.240, onnxruntime 1.32.0, frozen best.onnx (102e1b64...),
  code 236d1cd, 18:53 UTC. Output `detect_t1.jsonl`, sha256 ede5dddd...0f6, 90 rows.
- **LLM arm**: production backend container on the VPS (image tag 812b1ae3c543), prompt chart_v5
  (sha256 73e03ac4...), 18:33-19:0x UTC, one call per screenshot, first answer kept.
  Output `llm_t1.jsonl` sha256 a2b726e206000056c294b57fff566de9ec52045c20607542a64c4a0eb300cba1
  (copied byte-exact from the VPS, in this folder since 0bf3ce5).
  Answered by: nvidia/nemotron-3.5-super-vl:free 81, gemini-3.6-flash 2, none 7
  (6 timeouts, 1 unavailable: hosted failed and the Gemini fallback timed out at 45 s).
- **Scoring**: `run_score.py` (glue; frozen extract/score/levels verified against FROZEN_SHA256SUMS)
  at 00180ae, on the VPS (Binance archive is reachable there). `results.json`, `per_shot.csv` here
  were copied from that run's output. `per_shot.json` is the same table as JSON.

## H-CV1 (primary, 150-bar truth): NOT SUPPORTED
| | value |
|---|---|
| n | 90 |
| median error, LLM | 0.98 ATR |
| median error, detector | **0.63 ATR** (gate: <= 0.5) |
| Wilcoxon (Pratt) one-sided p | 0.00059 (W+ 2840) |
| Hodges-Lehmann shift (LLM - detector) | +0.19 ATR, 95% CI 0.08 to 0.30 |
| block bootstrap CI (12 cells) | 0.08 to 0.29 |

The detector's levels are closer to the true levels than the LLM's, and the difference is
significant, but the pre-registered second condition (detector median <= 0.5 ATR) fails, so H-CV1
is not supported.

## Reported beside it (not gating)
- Cells: HL > 0 in 10 of 12, 0 in PAXGUSDT-4h, -0.008 in XRPUSDT-4h.
- T1a (60): p 0.002, HL +0.21. T1b (30, new symbols): p 0.058, HL +0.14 (CI -0.03 to 0.33).
- By answering model: Nemotron (81) p 0.0005, HL +0.23, medians 0.90 vs 0.58; Gemini (2) too few;
  errors (7): both arms empty (no axis), d = 0.
- Live-price label in range (19): p 0.04, HL +0.21.
- 300-bar truth: p 0.003, HL +0.16, medians 1.07 vs 0.66.
- No usable axis: 7 (exactly the 7 failed calls). False levels (> 1 ATR from every true level):
  LLM 89, detector 54.
- Not pre-registered, sensitivity only: truth without compute_levels' 2-decimal rounding (matters
  for XRP/ADA): p 0.0004, HL +0.19, detector median 0.63. Same conclusion.

## Observations (descriptive)
- The LLM sometimes took the capture-day live price label (2026) as the last candle (e.g. T1-24,
  T1-33, T1-39, T1-40 report a last close near 50,800 on BTC charts ending far from it).
- Operations on the run day: the hosted model failed on 9 screenshots; Gemini answered 2 of them and
  failed on 7 (6 timeouts at 45 s, 1 unavailable); OpenRouter returned 429 (free models per day) near the end of the run.

## Review (Fadi, 2026-12-10)
Fadi re-scored `per_shot.csv` with the frozen score.py (same numbers) and accepted the verdict:
H-CV1 not supported; per PREREG section 8 nothing changes in production. The gate also fails without
the 7 failed calls (detector median 0.58).

- The frozen truth rounds to 2 decimals, which is coarse for XRP/ADA. The unrounded sensitivity
  agrees, so the verdict stands, but any next registration should use the instrument's price precision.
- 81 of 90 LLM answers came from the free Nemotron model, not Gemini, so the result describes the
  production pipeline as it ran on 2026-12-09.

"Lower error than the LLM" may appear only as a secondary finding next to the failed hypothesis
(T1b alone p 0.058). Any follow-up (another gate, model or extraction) is CV-5 with a fresh T1;
these 90 shots are now exploration only.
