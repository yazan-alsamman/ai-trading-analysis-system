# PORTFOLIO-2 — portfolio-level levers (registered 2026-11-29, before any result; user request)
**Question:** without a new edge, can the 3-book portfolio (v1.2 + INTRA-5 C+D TP2 + INTRA-F-6 FIX) get a better curve from
(1) not doubling the same bet across INTRA-5 and INTRA-F, (2) sizing by the model score, (3) monthly risk-parity weights?

**Books** (trade level, P&L on the NY entry date):
- v1.2: data/processed/v12_daily_R.parquet (daily only; ends 2026-11-05);
- INTRA-5 C+D TP2: data/processed/intra5_cd_tp2_book.parquet (rebuilt with the intra5_mgmt.py code; daily sum = intra5_daily_R exactly);
- INTRA-F: data/processed/intra_f_stop_books.parquet, variant F15 (Phase F spec).

**BASE** (the current sizes, in v1.2-R units): v1.2 × 1 + INTRA-5 × 0.5 + INTRA-F × 0.25 (= 0.25% / 0.125% / 0.0625%).

**Windows:** H1 = 2025-04 → 2025-12, H2 = 2026-01 → 2026-11-05. Both were seen before → this is a selection; the forward test is the test.

**Levers** (8 variants; each changes only the stated thing):
- **L1a DEDUP-HALF:** walk INTRA-5 and INTRA-F trades in entry order; a trade whose side equals a position of the OTHER book that
  opened ≤ 30 min earlier and is still open gets half its size.
- **L1b DEDUP-SKIP:** the same trade is skipped.
- **L1c CAP-3 / L1d CAP-5:** a trade is skipped if the open same-side risk of INTRA-5 + INTRA-F (v1.2-R units, at entry) plus
  its own would exceed 3 (5).
- **L2a SCORE-I5 / L2b SCORE-IF / L2c SCORE-BOTH:** size × clip(score ÷ median score of that book's picks in the previous 3
  months, 0.5, 2), then ÷ the mean of that multiplier over the previous 3 months' picks (average size unchanged). Causal.
- **L3 ERC:** each month, book weight ∝ 1 ÷ its daily-R std over the previous 63 trading days (one book's std of 0 → keep BASE
  weight), scaled so that the portfolio's ex-ante std (sample covariance of the same 63 days) equals BASE's ex-ante std.

**Measured** (per window): total R, Sharpe (daily, ×√252), max DD, ret/DD, worst day; for L1 the share of trades skipped/halved.

**A lever PASSES if:** Sharpe AND ret/DD are higher than BASE in BOTH H1 and H2.
**COMBO:** all passing levers together (L1 at most one variant: the passing one with the best H1+H2 Sharpe; same for L2), reported;
it is the candidate only if it also passes. If nothing passes → BASE stays.

Files: scripts/portfolio2.py → reports/portfolio2.md.

## Result (2026-11-29) — reports/portfolio2.md → ALL 8 FAIL, BASE STAYS
| | H1 Sharpe / ret/DD | H2 Sharpe / ret/DD |
|---|---|---|
| BASE (1 / 0.5 / 0.25) | 3.45 / 9.37 | 3.08 / 6.76 |
| L1a DEDUP-HALF | 3.58 / 9.25 | 2.76 / 5.42 |
| L1c CAP-3 | 3.11 / 5.54 | 2.66 / 5.91 |
| L2c SCORE-BOTH | 3.31 / 8.62 | 3.03 / 6.45 |
| L3 ERC | 3.50 / 11.72 | 2.58 / 8.08 |
- Dedup / caps cut the DD and the worst day (−15.6 → −10.8R) but cost 20–35% of the profit; the stacked same-side trades are
  where the trend days pay (same lesson as Phase B2 caps, INTRA-5 caps).
- Score sizing: a bit more R, a bit more DD, Sharpe flat → the score ranks picks only weakly inside the selected set.
- ERC puts v1.2 at 2–5× (its daily std is small) → higher ret/DD but a worse 2026 Sharpe and worst day −30R.
- Daily corr (2025-04 → 2026-11-05): INTRA-5–INTRA-F 0.42, v1.2 vs both ≈ 0. BASE is already close to the best mix here.
