# Plan: a cap on open risk in the same direction (2026-12-12)

**The owner's question:** do repeated entries in the same direction pile up risk on the same bet?
- **What we saw before the plan (a quick look, not chosen from it):**
  - in 2025–26 the crowding was profitable;
  - in 2019–23 it was losing, and keeping only one entry every 30 minutes cut the drawdown from −547R to −170R.
- **The idea:** don't space the entries in time; put a cap on the number of open trades in the same direction across all engines.

## The book
- **All the trades of the seven engines, each trade 1R** (no portfolio weights, so the cap is in plain R units):
  - ours: MODEL (no target), $50, ZONES, LEVELS (P1);
  - TRIAD: TREND, SWARM, read in place from `D:/trading_senior`, nothing copied.
  - TRIAD's LEVELS isn't included: its file is daily only, with no entry and exit times. Our LEVELS covers the same idea.
- **The entry and exit times:**
  - MODEL: `xi` from `preds_notarget`;
  - $50: the same simulation as `book_nt_r50` with the exit index kept;
  - ZONES / LEVELS: `exit_time`;
  - TREND: the entry + (`exit_idx_tp2` − `entry_idx`) minutes;
  - SWARM 2025: the entry + (`exit_idx` − `entry_idx`) minutes;
  - **SWARM 2026 (ARM F, no exit time):** assumed open until 16:55 New York that day (the longest possible, which is conservative).

## The rule
- **The trades are processed in entry-time order.**
  - A new trade is accepted only if the number of open trades in the same direction (all engines together) at its entry minute is less than the cap.
  - Otherwise it's skipped.
- **A skipped trade doesn't count as open.**

## The caps
- **The cap values:** 5, **10 (the main)**, 15, 20, and no cap.
- **Why 10 is the main:** it's about one engine's worth of trades in an active hour. Decided before seeing any result.

## The windows
- **A = 2019-01 → 2023-12:** MODEL, $50, LEVELS, TREND (the rest don't exist there).
- **B = 2025-07 → 2026-11-05:** all six.

## How we read it
**The main cap (10) is useful if:**
1. in A, the daily Sharpe is better than no cap;
2. in B, it keeps at least 90% of the no-cap daily Sharpe;
3. in both windows it cuts the max drawdown by at least 30%.

**Also reported for every cap:**
- trades a day, R/trade, total;
- daily Sharpe, max drawdown;
- the best 10 days' share, the worst day.
