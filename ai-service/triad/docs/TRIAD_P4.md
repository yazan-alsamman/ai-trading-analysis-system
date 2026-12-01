# TRIAD P4 — a diversifier for the non-trend days (registered 2026-11-30, before any result)

Problem (reports/triad_review.md): TRIAD's best 20 days of 2026 make +370R, the other 190 days −31R. A useful partner must earn
when TRIAD does not — low daily correlation and positive on TRIAD's flat/losing days — not just be positive.

## Part 1 — DIRML (user's lab model, 2026 already read once → descriptive / probation evidence only)
- Source: `Desktop\ai-trading-analysis-system\ai-service\lab\results\dirml_final_2026_preds.parquet` (F1 phase 3 forecasts,
  trained before 2026-01-01; 2026 read once by the lab on 2026-11-19: F1 "holds" at +0.155 V/position, t 1.17).
- **Proxy book (the lab's own diagnostic rule):** each half-hour row with |pred_f1| > 3 × cost_r is a 1-hour trade in the forecast's
  sign; net = sign × y2 − cost_r (V units). R = V ÷ 6 (the lab's 6 V stop). Equal risk per trade. Sets: ALL markets, GOLD only,
  INDICES only. Not the exact position-level book (no hold/flip, no stop/target).
- **Placebo:** the same rows with a random side (200 draws) → q95 of total R.
- **Measured vs TRIAD** (2026 TRIAD book at the 4:2:1 weights in LEVELS-R units, NY trading days 2026-01-01 → 2026-11-05):
  daily corr; DIRML R on TRIAD's 20 best days and on the other days; DIRML R on TRIAD's losing days; combined ret/DD when DIRML is
  added at a weight that gives it ¼ of TRIAD's daily volatility.
- **Probation-candidate rule:** total R > placebo q95 AND daily corr ≤ 0.10 AND R on TRIAD's non-top-20 days > 0 AND combined ret/DD
  > TRIAD alone. Passing = candidate for a forward demo next to TRIAD (the lab already has `lab/live/dirml_live.py`), not adoption.

## Part 2 — USDJPY SWARM (INTRA-F-6 TOP-7 on USDJPY)
Dev near-miss (Phase M: +0.139R, t 3.6, corr with gold −0.07, but one month = 58%). The USDJPY 2026 lockbox is CLEAN. A one-shot
2026 test spends it, so it runs ONLY if the user says yes after Part 1. No result is computed now.

Files: scripts/triad_p4.py → reports/triad_p4.md.

## Part 2 registration (2026-11-30, user: "yes, run it" — written BEFORE the lockbox is read)
**One-shot test of the USDJPY 2026 lockbox** (2026-01-11 → 2026-11-23, 323,685 M1 bars, read-only file). After this run the USDJPY
lockbox is USED.
- **Spec = Phase M unchanged** (scripts/intra_f_mm.py): six families in ATR units, stop = 0.9 × median H1 ATR of the previous 250
  days (monthly), no target, 16:55 NY / news exit, FxPro costs from tsr.costs, a C+D model per family (3 seeds, previous 12 months,
  training rows exited before the month), TOP-7 threshold from the previous 3 months. Only the dates change: rows 2024-01 →
  2026-11, scored 2025-01 → 2026-11, **TEST = 2026-01 → 2026-11**. Judged book: **TOP-7** (SEPARATE reported).
- **Strict verdict (Phase M rule):** R > 0, t ≥ 2, R > P-SIDE q95 and P-PICK q95 (20 seeds), no month > 50% of total R, skill ≥ +0.05.
- **Probation verdict (feedback-strictness track):** R > 0 AND R > P-SIDE q95 AND daily corr with TRIAD 2026 ≤ 0.20 AND TRIAD +
  USDJPY (at ¼ of TRIAD's daily volatility) ret/DD > TRIAD alone.
- Otherwise: FAIL, USDJPY SWARM closed.
Files: scripts/usdjpy_swarm_lockbox.py → reports/usdjpy_swarm_lockbox.md (outputs kept apart from the Phase M files).

### Part 2 result (2026-11-30) — reports/usdjpy_swarm_lockbox.md → **FAIL (strict and probation); USDJPY lockbox USED**
TOP-7: −0.131R/trade (t −4.4), −275R, 7.5/day, 4 of 11 months positive, DD −389R; SEPARATE −0.079R. RAW trigger side −0.105R.
Independent of TRIAD (corr −0.02) but adding it at ¼ vol cuts TRIAD ret/DD 6.50 → 4.55. The 2025 near-miss did not hold: April 2026
alone −234R, August +152R. USDJPY SWARM closed; INTRA-F's machine has no edge on FX.
