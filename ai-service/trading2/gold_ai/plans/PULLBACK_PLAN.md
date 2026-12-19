# Plan: the pullback strategy, raw rules, no model (frozen before any result, 2026-12-12)

**Source:** the owner, from a trader who runs it live. Approximate; the real one has more details.
**Code:** `gold_ai/experiments/pullback.py`. **Data:** gold M1 2016 → 2026-11-05 (key OPEN-SEMI-HOLDOUT, as the other recent work). Focus: 2024-01 → 2026-11.

## 1. The move (impulse), causal
- Zigzag on **completed M5 closes** (complete 5-minute buckets only), reversal threshold k × ATR_H1 (the ATR usable at that M5 bar); `mp_setup._zigzag`, unchanged. k = 1.0 main, 0.5 info.
- For a buy, the up-move at minute m = from the last confirmed zigzag **low** pivot S to the highest M5 close since S (E).
  - If the zigzag's current leg is up: S = its starting low, E = its running high.
  - If it has already turned down: S = the previous low, E = the confirmed high.
  - Sell = mirror.
  - Only M5 bars completed at or before m are used.
- **Why not "completed legs only" (as first suggested):** with k = 1 the zigzag confirms a leg only after a 1 ATR reversal. For a 2 ATR leg that is already a 50% retrace, so confirmation and the 52% entry would be the same event. The running leg is what a trader sees: start of the move → its extreme so far.
- **Move size:** E − S ≥ L × ATR_H1(m). L = 2 main; 1.5 and 3 info.
- **Trend:** trade only in the direction of `cand_families2.trend_sign(b, "4h")` at m (slope of the EMA50 of completed H4 closes over 3 bars).

## 2. Entries
- **Entry 1:** the first minute m (after E was set) whose M1 close is at or beyond the 52% retrace (buy: close ≤ E − 0.52·(E − S)) and still above the 82% level, with a valid entry at m+1 (`cand_lab.entries_ok`: next minute contiguous, no news/ban, spread ok, ≥ 15 min before the forced exit).
  - If the move extends (new E) before entry, the levels move with it.
  - **One setup per move** (per start pivot S, per direction).
- **Entry 2 (2× lot):** after entry 1, while entry 1 is still open, the first M1 close at or beyond the 82% retrace (52% + 30% of the move; the levels are fixed at entry-1 time), with a valid entry at the next minute.
- Fills at the next minute's open. Buys at ask (bid + bar spread + 2 pts safety), sells at bid. Commission $7/lot round trip, per lot.

## 3. Stop, target, exit
- **Stop:** S − 0.1 ATR_H1 (buy; mirror for sells), shared by both entries.
- **Main exit:** each entry has its own target = fill + 0.3 × its own risk (fill − stop).
- **Variant B:** once entry 2 is in, both exit together at the basket's breakeven + 0.3 × entry-1 risk.
- **Forced close** at the day's flat time (16:45 NY, Friday 16:30) at that minute's open.
- Stop first when stop and target are both inside one minute. Gaps fill at the open.
- **Units:** R1 = entry-1 risk. Basket R = (pnl1 + 2·pnl2) / R1, after costs. Trade R = each entry's pnl / its own risk.

## 4. Grid (all reported, nothing chosen on 2024–26)
- L ∈ {1.5, 2, 3} × target ∈ {0.3, 0.5} × k ∈ {0.5, 1.0} × {entry 1 only, entries 1+2 separate targets, entries 1+2 variant B} = 36 configurations.
- **Main configuration:** L 2, target 0.3, k 1.0, entries 1+2 with separate targets.

## 5. Controls
- **No trend filter:** the same geometry with both directions allowed (all 36).
- **Random minutes** (main configuration and the entry-1-only version):
  - for each real setup, a random valid minute in the same month;
  - side = the H4 trend sign there;
  - the same distances in ATR as that setup: stop distance, and the entry-2 distance;
  - the same exits;
  - 20 draws.
  - **Question:** does the 52% pullback location add anything over any minute in trend?

## 6. Measures
- **Per configuration, for 2016–2026 by year and for 2024-01 → 2026-11:**
  - baskets, baskets per day, entry-2 share, win rate;
  - R per basket, R per trade;
  - daily Sharpe (all trading days, empty days = 0), % positive days, best-10-days share;
  - worst basket, worst day, worst month;
  - longest losing streak (baskets), max drawdown, and days to recover from it (or "not recovered");
  - buys / sells.

## 7. Checks
- **Cut test:** setups found on data cut at a date equal those found on the full data before that date.
- **Independent re-walk:** a plain-Python re-walk of 500 random baskets over raw M1 bars must give the same entries, exits and R.
- **3 baskets printed** against the M1 bars: both entries, the stop and the target.
