# DAYBOOK — invented daily-horizon ideas on the OTHER markets (registered 2026-11-29, before any result; user: new independent book)
**Why:** every intraday idea on FX / silver / NAS100 failed on cost (a 0.9 H1-ATR stop ≈ 10 FX pips, costs 0.1–0.2R). On a
DAILY horizon the stop is ~1.5 daily ATR, so costs are ≈ 1–3% of R. Different markets + a different horizon → a chance of a book
with ~0 correlation to the gold intraday stack. All ideas below are INVENTED (not taken from published strategies).

**Markets:** EURUSD, GBPUSD, USDJPY, USDCAD, USDCHF, XAGUSD, NAS100 (dev data only, ≤ 2026-01-09; the FX 2026 lockboxes stay
closed). Trading day = 17:00 NY roll. ATR20 = mean daily range of the previous 20 completed days.
**Template:** decision at the last M1 bar ≤ 16:50 NY (H4: Monday's first bar after 18:05 NY Sunday); market at the next M1 open;
stop 1.5 × ATR20; no target; exit at 16:50 NY of the exit day, or the stop. Costs `tsr.costs.INSTRUMENTS`; swap charged
(conservative, both sides pay): FX and silver −2%/yr, NAS100 long −7%/yr, short −1%/yr. R = net ÷ stop.

**Ideas** (each in two pre-registered directions: RIDE = with the stated move, REVERT = against it):
| id | name | rule (signal on day d) | markets | hold |
|---|---|---|---|---|
| H1 | TIRED-CURRENCY | USD-vs-X 5-day move ÷ pair ATR20 for the 5 FX pairs; the X with the largest |z|, if |z| ≥ 1.5 | FX | 3 days |
| H2 | SILENT-TREND | no high-impact release for either currency in the last 3 trading days AND the last 3 daily closes all moved the same way | all | 3 days |
| H3 | YEN-FEAR | NAS100 day move (open→16:50) ≥ 1.5 ATR20 in size → USDJPY in the same direction (RIDE) | USDJPY | 1 day |
| H4 | MONDAY-MEMORY | Friday 15:00→16:50 NY move ≥ 0.3 ATR20 in size → trade Monday in that direction | all | Monday |
| H5 | WEEK-STRETCH | Wednesday 16:50 distance from the week's first open ≥ 1 ATR20 → hold Thursday + Friday | all | to Friday |
| H6 | SHOCK-PAUSE | day d−1 range ≥ 2 ATR20 and day d range ≤ 0.5 ATR20 → direction of day d−1's body | all | 2 days |
| P0 | PLACEBO (nonsense) | every day: long if the calendar day-of-month is even, short if odd | all | 1 day |
= 13 idea cells (+ placebo), each pooled over its markets; per-market numbers reported.

**Windows:** DEV 2018-01 → 2023-12; VAL 2024-01 → 2026-01-09.
**Random placebo per cell:** same market and year counts, random days, random side, hold 1/2/3 days to match (H4 → 1, H5 → 2),
20 seeds → q95.
**A cell is a CANDIDATE if:** DEV net R > 0 with t ≥ 2; DEV R > random-placebo q95; VAL net R > 0 and ≥ 50% of the DEV R;
daily corr (exit date) with the stack (v1.2 + 0.5 × INTRA-5, 2019 → 2025) ≤ 0.10; ≥ 100 DEV trades.
**Next step only for candidates:** a one-shot FX 2026 lockbox test, with the user's approval. If the nonsense placebo passes,
the screen is broken and nothing counts.
Files: scripts/daybook.py → reports/daybook.md.

## Result (2026-11-29) — reports/daybook.md → NO candidate (placebo correctly fails)
- 24,661 trades. Every idea ≈ the cost + swap baseline (nonsense placebo −0.036R, random q95 −0.015…+0.10).
- Large cells: H1 TIRED-CURRENCY RIDE −0.073 (t −3.1) / REVERT −0.022; H5 WEEK-STRETCH RIDE −0.028 / REVERT −0.040.
- Small cells flip between DEV and VAL: H2 SILENT-TREND RIDE −0.06 → +0.39 (43 / 24 trades), H3 YEN-FEAR REVERT +0.15 → −0.08,
  H4 MONDAY-MEMORY REVERT +0.05 → +0.13 (t 0.7 / 0.9). H6 SHOCK-PAUSE almost never fires (2 trades: design too strict).
- Correlations with the stack are ≈ 0 as hoped, but there is no edge to diversify with. FX lockboxes stay CLEAN.
