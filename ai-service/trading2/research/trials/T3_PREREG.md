# Pre-registration, trial 3: tick-level Stop-and-Reverse (SAR) bot

- Version 1.0, written 2026-12-06 BEFORE any SAR trade was simulated on real data.
- Frozen by SHA-256 in `research/trials/T3_PREREG.sha256`. Trial 3 of 15.
- Question from the user: popular bots that are always in the market and reverse on a fixed price
  distance ("catch $1-3 again and again") - do they have an edge on gold after real costs?

## 1. Data
- Tick data `GOLD/*.parquet` (bid/ask, FxPro **Standard** account), research window only:
  2025-01-02 .. 2026-06-30 (HOLDOUT >= 2026-07-01 is not read). Times converted UTC -> server.
- Raw-account prices: mid = (bid + ask)/2 unchanged; Raw spread = max(Standard spread - 0.19, 0.05) $
  (Standard = Raw + ~19 points, research/regime/out/cost_check.txt). Bid/ask rebuilt around the mid.
- Commission $0.07 per oz per round trip (charged $0.035 on every fill).

## 2. Rule (trailing stop-and-reverse)
- Distance d in {0.5, 1, 2, 3, 4} $ (5 configurations, all reported).
- Daily session 01:05 .. 22:45 server. At 01:05 two stop orders: buy at ask >= start_ask + d,
  sell at bid <= start_bid - d (OCO). Once long: track the highest bid since entry (H); when
  bid <= H - d, close the long at that bid and open a short at the same tick's bid (reverse).
  Once short: track the lowest ask (L); when ask >= L + d, close the short at that ask and go long.
  Fills at the triggering tick's price (no extra slippage in the base case).
- At 22:45 the open position is closed at the current bid/ask and the bot stops until the next day.
- No news filter in the main run (as the commercial bots). Secondary: flat from 15 min before a
  category-A event until the end of its block window, then restart with the OCO entry.
- One position at a time, fixed size (no martingale, no grid).
- Trade result: pnl $/oz = side x (exit - entry) - 0.07. R = pnl / (d + 0.07).

## 3. Pass / fail (per configuration; all required)
1. Mean net R per trade >= +0.10, PF >= 1.3, n >= 200.
2. Day-clustered t of the mean daily R >= 2.0.
3. Placebo: mean R per trade above the 99th percentile (5 configurations, Bonferroni-style) of
   50 placebo runs in which, inside each day, the order of 1-minute blocks of mid-price changes is
   randomly permuted (spreads and intra-minute tick paths kept; momentum across minutes destroyed).
   With 50 runs the 99th percentile is the maximum; the actual must exceed it.
4. Stress: Raw spread x2, commission x2 and $0.05 slippage on every fill -> mean R > 0.
5. Stability: positive days >= 55%; total R without the best 10% of days > 0; positive months >= 70%.
A configuration PASSES only if 1-5 all hold. The trial PASSES if at least one configuration passes.
Also reported: gross R (zero cost) per trade - on a price with no momentum it must be ~0.

## 4. Limits stated in advance
- Standard-account ticks with a constant markup removed are an approximation of Raw ticks.
- Fills at the trigger tick ignore queue/latency; the stress test adds $0.05 per fill.
- 18 months of ticks only (no old-regime ticks): the result applies to the current regime.

## 5. Changelog
- 1.0 (2026-12-06): initial version.
