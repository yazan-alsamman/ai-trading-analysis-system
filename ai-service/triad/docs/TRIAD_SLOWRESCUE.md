# SLOW-RESCUE — close a "slow, against-us" TRIAD trade when it comes back to profit (registered 2026-11-30, before any result)

**User idea:** a trade that spends a long time against our signal is probably not riding the trend. It often comes back to a small
profit and then turns and hits the stop. So: once a trade has been against us for a long time, close it as soon as it shows the
profit, instead of waiting.

Research only: nothing live changes.

## Rule SR(T, X)
- At T minutes after entry, if the trade is still open AND its mark-to-market is < 0 (close vs entry, in R) → it is "slow".
- From then on, a slow trade is closed the first time price touches entry + X × stop in our favour (limit fill at that level).
  Net R = X − cost (cost = entry-bar spread + $0.07 + $0.05 slip, ÷ stop). If it never touches, the original exit stands
  (stop / TP / 16:55 / news).
- Grid (fixed): T ∈ {60, 120, 180} min × X ∈ {0 (break-even), +0.25R, +0.5R}.

## Books
- TREND (INTRA-5 C+D TP2, 1 × H1 ATR stop): data/processed/intra5_cd_tp2_book.parquet — **2024, 2025, 2026**.
- SWARM: 2024–2025 = Phase H TOP-7 $15 proxy (regime_gate_swarm_books, skip stop/ATR < 0.6); **2026 = the real arm F book**.
- LEVELS: 2026 lockbox trades (no TP), reported only.
2026 has been seen by other tests; this rule never was.

## Measured per cell, brain, year
Slow trades (count, share), rescued trades (touched X), avg original R of the rescued trades vs X − cost, total R change,
daily ret/DD before / after.
**Placebo:** apply the same "close at first touch of +X after minute T" to a RANDOM set of open-at-T trades of the same size
(ignoring whether they are against us), 300 draws → q95 of the total R change. Tests whether "slow / against us" carries information.

## PASS (per brain, per cell)
Total R change > 0 AND > the placebo q95 AND ret/DD not lower — in **each** of 2024, 2025 and 2026.
If any cell passes for a brain → candidate exit rule for that brain (user decision, TRIAD v3 shadow). Otherwise STOP.
Background: earlier in-trade exits (BE, trailing, M8, LIVE-EXIT GIVEBACK) all cut the right tail; this conditional rule was not tested.

Files: scripts/triad_slowrescue.py → reports/triad_slowrescue.md.

### Result (2026-11-30) — reports/triad_slowrescue.md → **STOP (0 of 18 cells pass)**
- A third of trades are "slow" at 60 min (TREND 32–34 %, SWARM 31–47 %). Those that come back to +X do NOT mostly turn and hit
  the stop: their original outcome is on average BETTER than the rescue. Example SWARM 2025, T 60, X +0.5R: 527 rescued trades
  ended at +0.73R on average vs +0.48R if closed → −130R. TREND 2026, T 60, X +0.5R: +0.76R vs +0.48R → −65R.
- R change is negative in 52 of 54 brain-year cells (only TREND/SWARM 2024 at T 180 slightly positive). ret/DD falls in most cells.
- "Slow" does carry some information: closing slow trades costs much less than closing random open trades (the placebo is far
  worse). But slow trades that recover still run on past +X: TRIAD's edge is the right tail, and a slow start does not remove it.
- Same lesson as BE / trailing / M8 / LIVE-EXIT: early exits cut the trend-day runners. Exits stay as specified.
