# REGIME GATE — on/off switch for TREND and SWARM (TRIAD P1)

Registered 2026-11-29, BEFORE any gate result was computed. From reports/triad_review.md: TREND (INTRA-5 C+D TP2) and SWARM
(INTRA-F) earn in 2024–26 and lose in 2017–23, and their only protection is the 20% DD kill rule. LEVELS (v1.2) is NOT gated.
Frozen live files are not touched. If a gate passes, it becomes part of TRIAD v2 only after the user decides, and only as a
forward-tested switch: the brain keeps paper-trading (shadow) while it is off.

## Test books (2017 → 2026-11)
- **TREND:** data/processed/intra5_cd_tp2_book.parquet (exact C+D TP2 book, 2017-04 →).
- **SWARM-ATR:** Phase H TOP-7 with stop 0.9 × H1 ATR (the same relative stop as $15 now). Main SWARM test book.
- **SWARM-$15:** Phase H TOP-7, literal $15, + skip stop/ATR < 0.6. Reported, not required (in 2017–23 $15 = 3–7 ATR).
- Proxy limits: the Phase H books have 5 families (no PREVBAR) and no arm F (old signals not built before 2025).
  Books rebuilt by scripts/regime_gate_books.py → data/processed/regime_gate_swarm_books.parquet.

## Decision timing
Weekly, at the first bar of the NY trading week (Sunday 18:00 NY). Inputs use only M1 bars before that moment and only shadow
trades that EXITED before it. The state holds for the whole week (trades are assigned by entry time). OFF week = 0R.

## Gate candidates (fixed list, nothing added after results)
| gate | ON when | grid |
|---|---|---|
| G-CA | mean over the last 20 trading days of (median M1 spread + $0.07 commission) ÷ H1 ATR at 16:00 NY ≤ c | c ∈ {0.010, 0.015, 0.020, 0.030, 0.050} |
| G-ATR | mean H1 ATR at 16:00 NY over the last 20 trading days ≥ a ($) | a ∈ {4, 6, 8, 10, 12} |
| G-SHADOW | the brain's own shadow R summed over the last N trading days > 0 | N ∈ {20, 40, 60, 120} |
| G-ER | efficiency ratio of NY-close daily closes over 20 days (abs net move ÷ sum of abs daily moves) ≥ e | e ∈ {0.15, 0.25, 0.35} |
| G-COMBO | G-CA AND G-SHADOW | c-grid × N-grid |

**Walk-forward parameter choice (the procedure is what's tested):** every January from 2019, each gate picks the grid value with
the best gated total R on ALL earlier data (2017-04 → previous December). Ties → the value that is ON more often. The year is then
traded with that value. Evaluation window = 2019-01 → 2026-11 (2017–18 are the first training data only).

## Pass rules (per gate, per book)
1. **Old regime:** gated 2019–23 total R ≥ −0.3 × |ungated 2019–23 total R| (the loss is cut by ≥ 70%).
2. **Keep the current regime:** gated 2024–26 total R ≥ 0.8 × ungated 2024–26 total R.
3. **Placebo:** 2,000 random weekly masks with the SAME number of ON weeks in each calendar year. The gate's 2019–26 total R
   must beat the placebo 95th percentile.
4. **A gate is adopted as a candidate only if it passes 1–3 on BOTH TREND and SWARM-ATR** (the same gate type; parameters per
   brain are fine). SWARM-$15 is reported.
If several pass: pick the one with the higher 2019–26 ret÷DD on TREND+SWARM-ATR combined (0.5 : 0.25 weights).

Also reported: ON share per year, number of switches, current state (week of 2026-11-29), the Oct-2026 drawdown with and without
the gate, and the full grid (fixed parameters, no walk-forward) as description only. Selection strictness here (the 70%/80%
numbers, the placebo) is negotiable; the no-look-ahead timing and the placebo are correctness and are not.

Files: scripts/regime_gate.py → reports/regime_gate.md.

### Amendment (2026-11-29, after a TREND-only dry run — POST-HOC, honest label)
The TREND dry run showed that the per-year placebo (rule 3) cannot judge a gate that switches mostly at the YEAR level (e.g. G-CA:
OFF most of 2019–22, ON all of 2024–26): with the same ON count per year the placebo becomes nearly the gate itself. Rule 3 stays
as registered and its verdict is reported unchanged. Added as information only: a circular-shift placebo (the gate's own weekly
mask shifted by a random 26+ week offset over 2019–26, 2,000 draws), which keeps the ON share and run lengths and tests the timing.
The SWARM books had not been gated yet when this was added.

## Probation decision (2026-11-30, user: "yes")
The user adopted the cost÷ATR gate as a **regime alarm on probation**. The live EAs and frozen services are unchanged.
- Script: `python scripts/triad_regime_alarm.py` (read-only MT5; `--telegram` sends via the .env bot; `--research --asof DATE` for
  history checks). Run once at the start of each NY week (Sunday evening / Monday). Writes data/live/triad_regime.json + log csv.
- ON (cost÷ATR 20d ≤ 0.03) → TREND and SWARM trade normally. OFF → the user switches TREND and SWARM to shadow (paper) by hand;
  LEVELS stays live. The message shows the ATR level where OFF would start (≈ $7.3 at the current $0.15 median spread).
- Parity: matches scripts/regime_gate.py exactly on 2023-06-05 (OFF 0.0686), 2024-04-08 (OFF 0.0314), 2024-04-15 (ON 0.0269),
  2026-11-23 (ON 0.0187). First live run (week of 2026-11-30): ON, 0.0120, H1 ATR $18.96.
- Review: if it ever switches OFF, compare shadow R of TREND/SWARM over the OFF weeks with the ON weeks.
