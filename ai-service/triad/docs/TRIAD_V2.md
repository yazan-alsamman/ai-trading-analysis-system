# TRIAD v2 — TRIAD v1 + a side cap of 30 (user decision 2026-11-30, probation)

**The only change from TRIAD v1:** a new position is NOT opened if the account already holds **30 open GOLD positions on that side**,
counting all three brains together (magics 550012 LEVELS, 550005 TREND, 550020 SWARM). The skip reason is `side-cap` in the done
files. The brains, signals, stops, exits and sizes are unchanged. The regime alarm (docs/REGIME_GATE.md) still applies.

**Why (reports/triad_stress.md):** TRIAD is always one-sided and held up to 64 same-side positions in 2026. A real crash move
($219 in 5 min, 2026-01-29) against a full cluster ≈ −$14k on a $10k fixed 0.01-lot account. Cap 30 on the 2026 book: net
$16,857 → $15,794 (−6.3%), same max DD (−$3,662), that hypothetical worst case $14.0k → $6.6k. The decision rule was chosen
AFTER the results (post-hoc, $-based shock), so this is probation, not a validated improvement.

**Order of brains doesn't matter:** live, each EA checks the cap on its own, so LEVELS cannot be given priority. Simulated:
LEVELS-first $15,794, SWARM-first $15,765, 20 random orders $15,767–$15,828.

## Files (v1 files are NOT changed)
| v2 file | copy of | change |
|---|---|---|
| `mql5_v2/INTRA5_Bridge_v2.mq5` (.ex5) | `mql5/INTRA5_Bridge.mq5` v1.50 (frozen) | + `InpSideCap` (30), `InpCapMagics`, `SideCount()`, version 2.00 |
| `mql5_v2/INTRAF_Bridge_v2.mq5` (.ex5) | `mql5_intraf/INTRAF_Bridge.mq5` v1.00 | same |

Compiled with the FxPro MetaEditor: 0 errors, 0 warnings (2026-11-30). Not yet attached to any chart, and not yet run in the tester.

## How to switch a terminal to v2 (the user does this)
1. Copy both `.ex5` (or `.mq5` and compile) into `<terminal data>\MQL5\Experts\`.
2. On each chart replace the v1 EA by its v2 twin with the SAME inputs as now (magic, risk %, TargetR, files). Add only
   `InpSideCap = 30`. Open positions keep running; v2 manages them because the magic and global-variable names are the same.
   - LEVELS: INTRA5_Bridge_v2, magic 550012, 0.25%, TargetR 0, file v12_signals.csv
   - TREND:  INTRA5_Bridge_v2, magic 550005, 0.125%, TargetR 2
   - SWARM:  INTRAF_Bridge_v2, magic 550020
3. **All three brains must trade the SAME account**, or the cap only counts the brains on that account.

## Limits / what to watch
- The research numbers assume every signal opens (TRIAD-A+, 0.01 lot). With the % sizing EA on a $10k account most LEVELS/TREND
  signals are skipped as below-min lot, so the cap will rarely bind there. That is the P3 (sizing) question.
- The Strategy Tester runs one EA at a time, so it cannot test the cross-brain cap. The research simulation is the reference.
- Probation review: count the `side-cap` skips and compare their shadow R with the opened trades at 3 months.
