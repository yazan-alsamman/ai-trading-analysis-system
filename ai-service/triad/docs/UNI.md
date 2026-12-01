# UNI — INTRA-5 + INTRA-F-6 as ONE system with two templates (registered 2026-11-29, before any result; user request)
**Question:** does one book that lets the model choose, per candidate, between the INTRA-5 template and the INTRA-F template
beat running the two books side by side (BASE2 = INTRA-5 C+D TP2 × 0.5 + INTRA-F F15 × 0.25)?

**Candidates:** the six INTRA-F families (E2-merged rows, 2024-01 → 2026-11), both sides.
**Templates** (market at the next M1 open; 16:55 NY / 5 min before a USD high-impact release; FxPro Raw; no entry when the release
is ≤ 5 min after the signal):
- **T1 (INTRA-5 style):** stop = 1 × H1 ATR, TP 2R.
- **T2 (INTRA-F style):** stop $15, no target, no entry when $15 ÷ H1 ATR < 0.6 (= Phase STOP F15 labels).
R = net ÷ that trade's own stop; every trade is sized to the SAME $ risk, so the R of both templates add up.
Stop-based features (stop_atr, noise, inv) use each template's stop.

**Models:** a C+D model per (family, template) = 12 (3 LightGBM seeds, net R clipped −1.2…4, previous 12 months, training rows
exited before the test month). Scored 2025-01 → 2026-11, traded 2025-04 → 2026-11.

**Selection:** score of (minute, side, template) = its best family score; monthly threshold = the quantile giving K picks per
trading day over the previous 3 months' OOS scores (pool = both templates); ONE trade per minute (the highest score over both sides
and both templates). **PRIMARY K = 12** (≈ 5 + 7, today's activity). K = 8 and K = 16 reported as information.

**Windows:** H1 = 2025-04 → 12, H2 = 2026-01 → 2026-11-05 (both seen before → selection, not a test).

**Measured:** trades/day, R, t, total R, Sharpe, max DD, ret/DD, worst day, share of T1/T2 by H1-ATR band, P-SIDE skill;
daily corr with BASE2 and v1.2. Portfolio with v1.2: UNI scaled to BASE2's daily std over the whole window (report only).

**PASS:** UNI-12 has higher Sharpe AND higher ret/DD than BASE2 in BOTH windows. Otherwise BASE2 (two books) stays.
Files: scripts/uni.py → reports/uni.md.

## Result (2026-11-29) — reports/uni.md → FAIL, the two separate books stay
| | H1 Sharpe / ret/DD | H2 Sharpe / ret/DD |
|---|---|---|
| BASE2 (I5×0.5 + IF×0.25) | 3.03 / 6.70 | 2.83 / 5.52 |
| UNI-12 | 3.04 / 7.99 | 2.60 / 5.34 |
| UNI-8 / UNI-16 (info) | 2.97 / 6.48 · 3.01 / 7.37 | 2.41 / 5.32 · 2.47 / 4.79 |
- UNI-12 is better in 2025 (DD −46 vs −53R) but worse in 2026; corr with BASE2 0.87 → it is nearly the same bet, re-cut.
- The model chose T1 (ATR stop, TP2) 24–30% of the time. By H1 ATR band (UNI-12, both years): < $10 T1 +0.28 vs T2 −0.13;
  $10–15 T1 +0.05 vs T2 +0.50; $15–20 +0.12 vs +0.29; > $20 +0.14 vs +0.11. Post-hoc idea only (not adopted): the $15 template
  fails when ATR < $10 (stop > 1.5 ATR, the trade barely moves in R) — matches Phase H.
