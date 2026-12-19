# INTRAF_Bridge (MT5) — INTRA-F EA

The file is `mql5_intraf/INTRAF_Bridge.mq5`. It is copied into both terminals and compiled with 0 errors and 0 warnings. It is a
separate copy of INTRA5_Bridge. The live INTRA-5 and v1.2 EAs are not changed.

**Differences from INTRA5_Bridge:**
- `InpFixedLot` = 0.01 by default (0 → risk-% sizing with `InpRiskPct`);
- `InpTargetR` = 0 (INTRA-F has no target);
- magic 550020;
- its own files (`intraf_signals.csv`, `intraf_done.csv`, `intraf_signals_hist.csv`);
- comment prefix `IF_` and exit-time global variables `IFX_`, so it never clashes with INTRA-5 on the same terminal;
- the stop comes from each signal's `sl_dist` ($15).

## Strategy Tester (2026 picks)
1. View → Strategy Tester. Expert: `INTRAF_Bridge`. Symbol `GOLD`. Modelling: 1 minute OHLC. Dates 2026-01-01 → 2026-11-27.
2. Inputs:
   - `InpTesterFile` = `intraf_signals_hist_top7.csv` (or `_separate.csv` / `_consensus.csv`);
   - `InpFixedLot` = 0.01, or 0 together with an `InpRiskPct` of your choice;
   - `InpTargetR` = 0.
3. Research expectation (Raw costs, 0.01 lot = $15 per R): TOP-7 2,080 trades, +0.189R per trade (≈ +$5,900); SEPARATE 6,325 trades,
   +0.089R (≈ +$8,400).

## Strategy Tester — INTRA-F-6 (six families, + PREVBAR), 2026
These files use the same inputs as above, with `InpTesterFile` set to one of them. The research figures are information only (2026 was seen):
- `intraf_signals_hist_top7_6.csv`: 2,036 trades, +0.213R per trade (≈ +$6,500 at 0.01 lot), max DD ≈ −$1,700;
- `intraf_signals_hist_separate_6.csv`: 7,242 trades, +0.104R;
- `intraf_signals_hist_consensus_6.csv`: 4,176 trades, +0.132R.

## Live
Not built. The EA reads `intraf_signals.csv`, but no Python service writes it yet. That is only needed if INTRA-F is adopted.
Signals use the same format as INTRA-5's `run_intra5.py`.
