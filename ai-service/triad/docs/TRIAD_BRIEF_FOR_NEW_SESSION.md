# Brief for a fresh session: build a gold intraday system from zero

You are starting with no code and no prior results. Build your own system in your own way. This brief tells you the problem,
the data, the costs and the test rules. It also gives a few headline numbers from an earlier system (called TRIAD) so you
know the bar to beat, and a list of ideas that were already tried and failed. It deliberately gives NO features, levels,
parameters, thresholds or period-by-period results. Do not try to reverse-engineer TRIAD; design from first principles.

## 1. The goal

- An intraday signal system for **gold (XAUUSD, FxPro MT5 symbol "GOLD")**. Each signal gives direction, entry, stop loss,
  take profit (or a time/rule exit) and a confidence. The end product is an **explicit rule set** a human can read; models
  (ML) are allowed for learning what matters, but the final strategy should be rules or a small, frozen model.
- Holding time: minutes to one day. Scalps and intraday both welcome.
- The user prefers **price-action confirmation entries** (a candle/structure confirmation), not only filters.
- The user wants **original hypotheses** (your own ideas, each with a placebo test), not copies of published strategies.

## 2. Data you have

- **Gold M1 bars, FxPro MT5 export, 2016-01 → now** (OHLC + spread per minute). Server clock is Europe/Athens; the daily
  break is 17:00–18:00 New York. A single fake bar inside the break should be dropped; zero spreads are not real quotes.
- The MT5 bar spread is probably the per-minute minimum, so it understates cost. Median spread ≈ $0.25 (2018–23),
  ≈ $0.10–0.15 (2024+).
- Also available (Dukascopy / MT5): EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, DXY, US T-Bond, XAGUSD, and the indices
  US30, US500, NAS100, GER40, UK100, JP225. An economic calendar (news events) export exists.
- Live: an FxPro **demo** account (Hedge, Raw) driven by MT5 EAs on a Windows VPS.

## 3. Costs (must be in every backtest)

- FxPro Raw: **commission $3.5 per lot per side** (= $0.07 per ounce round trip) + the spread + a conservative buffer.
- Gold point convention of the user: 1 "نقطة" = **$0.10** (not the MT5 point $0.01).
- Rough cost per trade in R on gold: stop $1 ≈ 0.41R, $2 ≈ 0.20R, $3 ≈ 0.135R, $5 ≈ 0.08R, $10 ≈ 0.04R.
  Small stops are almost impossible to make profitable.
- Sanity check your simulator: **random entries must lose exactly their cost**.

## 4. Test rules (non-negotiable)

- **Walk-forward only.** Any model is trained on past data and scored on the next month, retrained monthly.
- **Fix the rule before you run the test.** Write the pass/fail rule (e.g. R/trade > 0, day-clustered t ≥ 2, positive in
  both an old window and a recent window) before seeing results. A post-hoc rule is "probation", never "validated".
- **Use a placebo for every idea** (random side, random time, or shuffled signal) and beat its 95th percentile.
- **Count days, not trades.** Trades on the same day/side are not independent; report day-block or week-block statistics.
- **Hold-out:** all history up to 2026-12 has already been looked at by the earlier work, so it is NOT a clean test for you
  either. Your clean test is **forward data after the day you freeze your system** (paper/demo), or a hold-out you declare
  and never open until the end.
- **Two regimes matter:** results must be shown separately for an old window (e.g. 2017–2023, lower volatility) and a
  recent window (2024 → now, high volatility, trending gold). A system that only works in one must say so.

## 5. Headline results of the earlier system (the bar to beat, no details)

TRIAD is a book of three gold brains that all trade the M1/intraday breakout-and-trend side of gold:

| brain | style (one line) | 2026 research R/trade | note |
|---|---|---|---|
| LEVELS | breaks of reference price levels | ≈ +0.19R, 204 trades | only brain that passed a clean hold-out |
| TREND | ML-scored trend-continuation entries, ATR stop, 2R target | ≈ +0.24R, 1,337 trades | loses in 2017–23 (≈ −0.01…−0.07R) |
| SWARM | ML-ranked mix of several entry families, fixed $ stop, no target | ≈ +0.30R, 1,842 trades | loses in 2017–23 (≈ −0.10R); chosen with 2026 partly seen |

Book-level facts (2026 research, every signal at 0.01 lot on $10k): about +156%, profit factor 1.43, equity drawdown
≈ −27%, daily Sharpe ≈ 2. **But:**

- **Trend-day lottery:** the best ~20 days made all the profit; the other ~190 days together were slightly negative.
  Median day is negative; about 43–45% of days are positive.
- **Two of three brains are regime brains:** profitable only in the high-volatility trending regime of 2024–26.
- **Clustering:** it often holds 30–60 positions on the same side; one sharp reversal hits all of them.
- **First live days (demo, 2026-11-30 → 12-04):** 33 closed trades, 31 stopped out, −7.6% of the account, from two
  whipsaw episodes of about $100 each way. A volatility/cost regime alarm stayed "ON" (it measures only cost/ATR).
- A separate 1-hour directional ML model on gold + 6 indices (DIRML) showed a thin edge (≈ +0.03R/trade, day t ≈ 1.2)
  that is uncorrelated with TRIAD; it is only being recorded forward.

What is missing, i.e. where a new design could add value:
1. Something that earns on **quiet / range days** (TRIAD has almost nothing there).
2. Something that works in **both regimes**, or a regime switch that is decided in advance and tested walk-forward.
3. Faster recognition of **trend breaks / whipsaw**, or a structure that does not stack 30+ same-side positions.

## 6. Already tried and failed (don't repeat unless you have a genuinely new angle)

- Raw level setups without selection (fade or break of previous day/week, Asia range, H4, round numbers): net negative
  after costs. Fading levels is worse than random.
- Deep learning on raw candles (CNN/LSTM-type on raw M1/M5 blocks): no usable information; adding raw input hurt.
- Model variants for the trend brain: longer/shorter memory, recency weighting, rank labels, other thresholds or
  frequencies, wider stops, a minimum floor on quiet days, using score bands, and reversing the lowest scores: all failed.
- Trade management on the trend books: trailing stops, extra targets, in-trade ML exits, merging brains, portfolio caps
  at normal size: none improved the result (caps cut the trend days that make the money).
- Reversion hedges against the trend book: failed.
- For the 1-hour directional model: TRIAD-style top-K selection, net labels and rolling monthly retraining all made it worse.

## 7. What to deliver

1. A short written list of your own hypotheses, each with its placebo and its pass rule, **before** testing.
2. Your simulator with costs, and the random-entry sanity check.
3. Walk-forward results per idea: old window vs recent window, day-clustered statistics, placebo comparison.
4. For survivors: a frozen, explicit rule set (entry, stop, target/exit, sizing), and a forward-test plan.
