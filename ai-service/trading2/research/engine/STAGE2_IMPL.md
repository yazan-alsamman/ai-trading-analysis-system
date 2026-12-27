# Stage 2: implementation choices (written 2026-12-08 BEFORE the run)

- **Plan:** `research/BUILD_PLAN.md` v1.1 (sha d45aaecd…). P3 is removed, so the engine is P1 + P2.
- **Code:** `research/engine/stage2.py`.
- **Outputs:**
  - `out/s2_trades_<variant>.parquet`
  - `out/s2_result.txt`
- **Inputs:**
  - stage-1 `out/s1_p2_rows.parquet` and `out/s1_pairs.parquet`;
  - the P1 book `trials/out/t11_book_Y_C.parquet` (trial 11 Y_C: 1R / 2R, max 3 open, already capped).
- **Exit:** every P2 trade uses E1, as the plan orders.

## P2 picks (same in all variants)
1. **Real P2 families only;** CONTROL is not traded. The score is the stage-1 prediction `p`.
2. **One pick per minute:** the best family per (minute, side), then the best side per minute.
3. **Per-session threshold:**
   - Sessions in NY time: ASIA 18:00–03:00, LONDON 03:00–08:00, NY 08:00–16:50.
   - Each month M uses the previous 3 months. The session share = that session's share of all scored minutes, and nd = the number of trading days.
   - k_s = round(5 · nd · share_s). The threshold is the k_s-th highest score of that session in those 3 months.
   - A minute is picked if its score ≥ its session's threshold for its month.
4. **Variant filters** (applied to the picks, before agreement sizing and caps):
   - **S0:** none.
   - **S1:**
     - Keep a pick only if its side equals the sign of gold's 63-trading-day return, known at the start of the day.
     - That return compares the last close of the previous trading day with the last close 63 trading days before it.
     - A zero return means no P2 trades that day.
   - **S2:**
     - S1, plus no P2 trades on day d if the median `cost_r` of all real P2 scored minutes over the previous 20 trading days is > 0.08.
     - This is trial 10's rule; it needs ≥ 5 of those days to have data.
5. **Sizing:**
   - **A0:** 0.5R.
   - **A1:** 1R if another pick of a *different* P2 family on the *same side* has its signal in the 30 minutes before (strictly earlier). Otherwise 0.5R.
     - "Pick" = passed the session threshold and the variant filter, before caps.
6. **Caps:**
   - Sort by entry time, then score.
   - At most 3 P2 trades open, and at most 4 P2 trades per side per trading day.
   - This is the **paper book**.
7. **Live P2 kill:**
   - The decision for day d uses only the paper book's daily pnl of earlier days.
   - **ON → OFF** when the last 60 trading days' sum < 0. **OFF → ON** when the last 20 trading days' sum > 0.
   - It starts ON. Fewer than 60 days of history means it stays ON.
   - Live P2 = paper trades on ON days.
   - Every variant is also reported without the kill (info).

## Engine and metrics
- **Engine:** P1 book + live P2. They are independent: hedging is allowed, and caps are per source.
- **Trading days:**
  - A trading day = NY time + 6 h, normalised.
  - Days = all days with any scored P2 minute, Saturdays removed.
  - Daily pnl is zero-filled.
- **Periods:**
  - Judging (RECENT) 2024-01-01 .. 2026-07-01, with halves H_a 2024-01..2025-06 and H_b 2025-07..2026-06.
  - Five half-years for the filter.
  - OLD 2019–23 is info only.
- **Definitions:**
  - **Mean R per trade:** the unweighted mean of net `r` over all engine trades (P1 + P2).
  - **Win rate:** the share of trades with net r > 0.
  - **Sharpe:** the annualised daily Sharpe (√252) of engine daily pnl.
- **Rule 0 (as in the plan):**
  1. **Filter:** mean R > 0 on RECENT, and > 0 in at least 4 of the 5 half-years.
  2. **Default S0+A0.** An alternative replaces it only if it passes the filter, its Sharpe ≥ default + 0.3, and its Sharpe is higher in both H_a and H_b.
     - Among several such, the highest Sharpe wins.
     - If two are within 10% of each other in Sharpe, the higher win rate wins.
     - If the default fails the filter, the highest-Sharpe passer is chosen.
- **Also reported per variant:**
  - trades/day and the P2 session split;
  - positive days, weeks and months;
  - give-back after big days (`portfolio_study` definition: top 5% days, next 20 days ÷ that day);
  - max drawdown;
  - max open risk (peak sum of w of open trades);
  - daily correlation with SWARM and TREND;
  - cost ×2 total;
  - P2-only R;
  - the median of all 6 variants.

## Re-run under plan v1.2 (2026-12-08)
- **Caps change** (step 6): the caps (3 open, 4 per side per day) now apply within each session separately. The session is the session of the trade's entry.
- **Everything else is unchanged.**
- **The v1.1 run is kept:**
  - `out/s2_result_v1.1.txt`
  - `S2_RESULT_v1.1.md`
