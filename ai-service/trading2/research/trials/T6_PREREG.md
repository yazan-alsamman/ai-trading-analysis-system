# Pre-registration, trial 6: COMPRESS as the partner of LEVELS

- Version 1.0, written 2026-12-07 BEFORE this run. Frozen by SHA-256 in `research/trials/T6_PREREG.sha256`. Trial 6 of 15.
- Why: LEVELS (trial 4) is real but lumpy (61% positive months, all profit in the best 10% of days). Trial 5 showed better
  selection does not fix that. COMPRESS is the only earlier candidate with evidence of earning in LEVELS's losing months
  (diversifiers study: +21.3R in v1.2's 30 losing months, 70% positive, monthly corr -0.10).
- Honest status: COMPRESS was picked in 2026-11 from a screen of many ideas on 2019-2025 (selection bias), and its 2026
  one-shot was weak (+0.058R, 54 trades). 2019-2026H1 is seen data for it.

## 1. COMPRESS rule (copied from D:/trading_senior/scripts/lockbox_candidates.py and docs/SYSTEM_SPEC_COMPRESS.md, unchanged)
- Trading day = 18:00 -> 17:00 NY. Setups known from completed days / weeks:
  NR7 (prior day's range = min of the last 7 days), NR4 week (prior week's range = min of the last 4 weeks),
  VOLC (prior day's ATR5 / ATR20 of true range <= 0.75).
- Event: first M1 close beyond the prior day's high/low (NR7, VOLC) or the prior week's high/low (NR4), 30 min .. 22 h after
  the reopen. Above -> BUY, below -> SELL. At most one trade per trading day (the earliest event).
- Market entry at the next bar's open; SL 1.0 x H1 ATR(24) at the signal bar; TP 1.5R; exit after 48 h at the latest;
  no news exit. Swap as in the original: long -6.3%/yr, short +1.6%/yr (tsr.backtest.apply_swap). Max 3 open positions.
- Costs GOLD_FXPRO_RAW. Data cut 2026-06-30 21:00 UTC (our HOLDOUT is not read); a trade still open there closes on the last bar.

## 2. LEVELS book
The trial 4 main book (research/trials/out/t4_book_main.parquet), unchanged: 1R / 2R units, R per trade = pnl.

## 3. Periods and units
Entries 2019-01-01 .. 2026-06-30. OLD 2019-2023, RECENT 2024-01 .. 2026-06. Daily R by trading day of ENTRY.
Combined book = LEVELS + 0.5 x COMPRESS (0.5R per COMPRESS trade, as in its spec). 1.0 x is reported, not gated.
Correlations use all trading days (zero on days without trades).

## 4. Pass / fail (fixed now)
- C1 COMPRESS alone: mean net R > 0 in OLD and in RECENT, and mean R on ALL > the 95th percentile of the placebo:
  the same breakout rule (first M1 close beyond the prior day's high/low, one per day) on days with NO setup, the same number
  of trades per year drawn at random, same exits and 3-position book, 200 runs.
- C2 Independence: daily corr(LEVELS, COMPRESS) <= 0.10 and monthly corr <= 0.10 (ALL).
- C3 Combined better than LEVELS alone in BOTH OLD and RECENT: total R / |max drawdown| higher AND positive months % >= LEVELS's.
- C4 COMPRESS under cost x2 (spread x2, buffer x2, slips x2, commission x2): mean R on ALL > 0.
- C5 Our stability bar for the combined book, on ALL and on RECENT: positive months >= 70% and R without the best 10% of days > 0.
Verdict: PARTNER MEETS OUR BAR if C1-C5 all pass; USEFUL PARTNER if C1-C4 pass and C5 fails; FAIL otherwise.
Nothing in the rule, weight or windows may change after the run.
