# INTRA-F M8 — the user's M8 management on INTRA-F-6 FIX + arm F (registered 2026-11-29, before any result; user request)
**Why again:** M8 failed on INTRA-5 (docs/INTRA5_MGMT.md, R 0.195 → 0.054). But the user's six enter at the SAME moments as
INTRA-F (INTRA-F-X step 1) and their daily P&L correlates only 0.03 with INTRA-F (reports/compare_six_intraf.md) — the
management alone makes a different bet. So M8 is tested both as a replacement and as a SECOND BOOK on the same entries.

**Entries:** the arm F books (design 2025-04 → 12: data/processed/intra_fx_armf_books.parquet; test 2026-01 → 11-05:
intra_fx_step3_books.parquet, the one 2026 run). Same entry bar, side, $15 stop, 16:55 NY / news hard exit for every variant.
**M8** (identical code to scripts/intra5_mgmt.py `m8`, D = $15): after +1 D in favour on a closed M5 bar, stop to entry + cost;
then trail to the last confirmed M5 swing (2 bars each side) ∓ 0.1 × ATR(14, M5) when better and price is beyond it.
**M0** = the current rule (no target, $15 stop) — re-simulated with the same code path as a check.

**Use A — REPLACE:** M8 replaces M0 if the portfolio (book × 0.25 + INTRA-5 × 0.5 + v1.2) has higher Sharpe AND ret/DD in BOTH
windows.
**Use B — SECOND BOOK:** M0 + M8 on the same entries (each at the INTRA-F size). Kept if the daily corr M0–M8 ≤ 0.50 AND the
portfolio with both books has a higher Sharpe AND ret/DD than the portfolio with M0 alone (equal total vol: the M0+M8 book is
scaled to M0's daily std), in BOTH windows.
Files: scripts/intraf_m8.py → reports/intraf_m8.md.

## Result (2026-11-29) — reports/intraf_m8.md → A FAIL, B FAIL (no target stays)
| | R/trade | win % | portfolio Sharpe | portfolio ret/DD |
|---|---|---|---|---|
| 2025 M0 / M8 / M0+M8 | 0.379 / 0.174 / — | 46.5 / 55.8 | 3.53 / 3.23 / 3.49 | 9.55 / 6.59 / 8.54 |
| 2026 M0 / M8 / M0+M8 | 0.297 / 0.109 / — | 41.5 / 54.3 | 3.18 / 2.96 / 3.10 | 6.85 / 5.79 / 6.20 |
- M8 raises the win rate (+9–13 points) but halves R: it cuts the fat right tail (INTRA-5 lesson again). Daily corr M0–M8 on
  the same entries 0.77–0.88 → not a second bet.
- Correction to the hypothesis: the six's low correlation with INTRA-F (0.03) is NOT from M8. The six trade different picks
  (≈ 3.6/day of their own, often the side INTRA-F does not take; step-1 overlap was measured against all ~38 INTRA-F candidates a
  day, not its ~9 picks), with smaller stops (0.75 × ATR4h / ATR1h) and stop-order entries.
