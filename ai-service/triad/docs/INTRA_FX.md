# INTRA-F-X — the user's old strategies as candidate families in the INTRA-F machine (registered 2026-11-29, before any result)
Source of the strategies: C:\Users\LENOVO\Desktop\ai-trading-analysis-system\ai-service (read-only; its code is imported, never
edited; its sealed non-gold lockbox files are never read). Prior attempt there (docs/discovery/POOLED_MODEL.md, 2026-11-14):
one Ridge/LightGBM over 59 cells' trades WITH their own exits, accept/reject only → −0.031R, FAIL. This design differs in:
both sides as rows, per-family C+D models, TOP-K, exits chosen per family (below).

## Step 1 — signals on one feed (this step only; no outcome is computed)
- Regenerate every strategy's ENTRY MOMENTS (time, direction, its own structural stop price) on FxPro GOLD M1 2016-01 →
  2026-11-27 with the old project's own signal code: gold_lab (22 names), the six level strategies (gold_live), the 24 level
  families × break/rejection (app/levels), S1–S8 (app/strategies). Exits / outcomes are NOT computed in step 1.
- PARITY (FxPro vs the INZO store, overlap to 2026-01-09): per family, the share of INZO moments matched on FxPro within ±10 min
  and the same direction. A family with match < 70% is dropped (feed artifact, not a market event).
- OVERLAP with INTRA-F-6: per family, the share of its moments within ±15 min and the same side of an INTRA-F-6 candidate
  family moment. Families with overlap ≥ 30% are dropped (they re-use INTRA-F's timing).

## Step 2 — tournament (design window 2025-04 → 12; 2024 for training only)
- Rows: both sides of each kept moment. Entry: LEVEL-type families = stop order at the level valid one M1 bar (else market);
  others = market at the next M1 open. Exit 16:55 NY / 5 min before a USD high-impact release; no entry when the release is ≤ 5 min
  away; no entry when the stop < 0.6 H1 ATR.
- Stop per family, chosen on 2024-07 → 2025-03 (before the design window) from S-FIX ($15) / S-ATR (1 × H1 ATR) /
  S-STRUCT (the strategy's own invalidation + 0.1 × M5 ATR, clipped to $6–20): the one with the highest RAW (trigger-side) mean R.
- Target: TREND/BREAK families none; REVERSION families (S2, S6, S6R, S8, RSI2, EMAX_R, rejection behaviours) their own natural
  target (VWAP / middle band / half the move / the strategy's TP), otherwise none.
- Model: C+D per family (3 seeds, previous 12 months, rows exited before the month), 5 picks/day.
- USEFUL if: R > P-SIDE and P-PICK q95 (20 seeds), t ≥ 2, no month > 50% of its R, skill ≥ +0.05, AND mean R on the days
  INTRA-F-6 (F15 book) loses > 0.
- Parallel arm F: INTRA-F-6 F15 with 'consensus' features added (count of the old strategies' moments on the same / opposite
  side in the previous 30 min, by group). Judged like an extension.

## Step 3 — extension and the one 2026 test
- EXT = INTRA-F-6 F15 + the useful families (TOP-7 rule, union pool). ADOPTED on the design window if: portfolio
  (EXT×0.25 + INTRA-5×0.5 + v1.2) Sharpe AND ret/DD > BASE's, and EXT skill ≥ +0.05.
- The adopted version (EXT, arm F, or both if both pass) is frozen and run ONCE on 2026-01 → 2026-11 (INTRA-F-6 was seen in 2026,
  the extension never). PASS there = same rule. No change after the result.
Files: scripts/intra_fx_signals.py (step 1) → reports/intra_fx_step1.md.

### Step 1 result (2026-11-29) — reports/intra_fx_step1.md, reports/intra_fx_overlap_baseline.csv (no outcomes computed)
- 1.0M (INZO) / 1.1M (FxPro) moments, 72 families. Bug found and fixed before reading: µs vs ns timestamps made every overlap 0.
- **Parity:** all 30 REJECTION behaviours, ANC-D, PREV-W, S6, S7, SPREAD, GAP and four of the six (ASIA, LVL4H, PIVW, PWHL:
  0.60–0.68 INZO→FxPro) fall below 70%.
- **Overlap flaw in the registered rule:** INTRA-F-6 has ~38 candidate moments a day, so chance overlap (opposite side or a +3 h
  shift) is already ≈ 0.50. Measured against chance: EVERY break / trend family overlaps INTRA-F-6 above chance on the SAME side
  (excess +0.12 … +0.48: S1, S4, S7, NYMOM, PIVOT/PIVW, ROUND, EMAX, all level breaks) → the user's breakout strategies fire at
  INTRA-F's moments. EVERY reversion / rejection family sits on the OPPOSITE side of INTRA-F's moments (RSI2 0.96, S8 0.97,
  S2 0.95, EXTREME 0.96, EMAX_R 0.84 opposite) → they are INTRA-F's moments traded the other way.
- Registered rule (parity ≥ 70% and same-side overlap < 30%) keeps 2: LAB:EMAX_R, LAB:RSI2.

## AMENDMENT 1 (user, 2026-11-29, after step 1 and BEFORE any outcome of step 2)
The overlap rule is replaced by "same-side overlap not above chance" (same side − max(opposite side, +3 h shift) ≤ 0), with
parity ≥ 70% unchanged. Kept for step 2: **LAB:EMAX_R, LAB:RSI2, S:S2, S:S8, LAB:EXTREME** (the reversion group).
Step 2 details fixed now:
- Rows: each family's moments 2024-01 → 2025-12 ONLY (2026 is not built or scored in step 2), one per minute, both sides. Signal M1
  bar = the last M1 bar before the moment's time; entry at the next M1 open (market). FxPro M1 research bars (factory_common.load).
- Target: the strategy's own target distance |tp − entry| ÷ the chosen stop = tp_r, applied to BOTH sides (symmetric, so P-SIDE
  stays fair); no tp in the source → no target. 16:55 NY / news exit; news ≤ 5 min → no entry; stop < 0.6 H1 ATR → no entry.
- S-STRUCT distance = |source entry − source stop| + 0.1 × M5 ATR(14), clipped $6–20 (same for both sides).
- Stop choice: on 2024-07 → 2025-03, the stop (S-FIX / S-ATR / S-STRUCT) with the highest trigger-side mean R.
- Model and gates as registered; scored months 2025-01 → 2025-12; evaluated 2025-04 → 12. "INTRA-F losing days" = days the
  Phase STOP F15 book's daily R < 0 (2025-04 → 12).
Files: scripts/intra_fx_step2.py → reports/intra_fx_step2.md.

### Step 2 result (2026-11-29) — reports/intra_fx_step2.md, reports/intra_fx_armf.md
- Tournament: no USEFUL family. EMAX_R +0.012R (skill +0.048, one month 99%), RSI2 +0.008R; on INTRA-F's losing days ≈ 0 / −0.06.
  S2, S8, EXTREME: too few rows to train (< 2,000 a year).
- Arm F (37 parity-passing families → 8 consensus features in the six INTRA-F models), design 2025-04 → 12: R 0.366 → 0.379,
  skill 0.292 → 0.301, portfolio Sharpe 3.454 → 3.539, ret/DD 9.335 → 9.517 → **ADOPTED for the one 2026 test.**
  (BASE reproduces Phase STOP F15 exactly: 997.985R.)
### Step 3 — the one 2026 test of arm F (registered now, before it runs)
Same code; scored 2025-01 → 2026-11, traded 2026-01 → **2026-11-05** (the old strategies' FxPro moments end with the export on
2026-11-05, so later consensus counts would be 0; both books cut there). PASS = portfolio (book × 0.25 + INTRA-5 × 0.5 + v1.2)
Sharpe AND ret/DD > BASE's, and arm-F skill ≥ +0.05. No change after the result. File: scripts/intra_fx_step3.py → reports/intra_fx_step3.md.

### Step 3 result (2026-11-29, one run) — reports/intra_fx_step3.md → **arm F PASSES 2026**
| 2026-01 → 11-05 | R | skill | book ret/DD | portfolio Sharpe | portfolio ret/DD |
|---|---|---|---|---|---|
| BASE INTRA-F-6 F15 | 0.279 | 0.260 | 4.73 | 3.516 | 6.807 |
| ARM F (+ consensus) | 0.297 | 0.290 | 5.42 | 3.640 | 6.907 |
Small but in the same direction in both windows (2025 design and 2026 test): +4–6% R, +0.09–0.12 portfolio Sharpe, same max DD.
Adoption into the forward-test spec is the USER's decision: it needs the old project's signal code run live on the terminal's
bars (37 families) to feed the 8 consensus features.

### Arm F added to the forward-test service (user decision, 2026-11-29) — docs/INTRAF_LIVE.md
- scripts/oldsig_gen.py runs the old project's code (its own .venv) on OUR UTC M1 bars (frames via its `aggregate`; the unfinished
  day gets its D1 row as of the 17:00 NY close). Parity: 130-day windows = full run 100% (4 windows); new path = step-1 moments
  180,105 / 180,105. src/tsr/intraf.py FEAT = BASE_FEAT + 8 CONS; trainer and run_intraf.py call it (≈ 5 s per 5-minute close).
- End-to-end (scripts/intraf_parity.py, 2026-11): candidates 10,355 = 10,355; picks to 11-05 live 13 vs research arm F 12,
  12 common (Jaccard 0.92); bar-by-bar = batch (12 = 12).
