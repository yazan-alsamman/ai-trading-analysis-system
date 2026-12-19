# Plan: freedom to learn direction on the current families (2026-12-12)

**The owner's question:** if we let the model know buy/sell and ride the trend, does the result get better?
The earlier test (ED) was on grid candidates. This one is on v1's candidates (71 a day) with everything else as in v1:
the exit, the label, monthly W12, the settings, seeds 1,2,3, the top-20% rule and at most 5 open.

## The arms
- **M:** v1 as it is (mirror features, the direction not visible). The reference.
- **D:** v1's features + `side` (buy/sell) as a feature.
- **R:** raw features + `side`. Every mirrored directional feature goes back to its raw form:
  - slopes, moves and the VWAP distance multiplied by the direction;
  - the distance to the day's high and low, yesterday's, and the $50 lines as "distance to the top / distance to the bottom" instead of "ahead / behind".
- **T (rule, no AI):** only candidates in the direction of the daily trend (the sign of the D1 EMA50 slope over 3 completed days).
  - Then random selection from them at the same rate per month as M, with the same 5-open cap (mean of 20 draws).
  - Also reported: all of T's candidates raw.

## What we judge on (2024-01 → 2026-11; 2018–2023 shown)
- **If D or R beats M and beats T:** knowing the direction adds something beyond a simple trend rule. ✔
- **If D/R beats M but not T:** the gain is just the trend, and a simple rule does it without a model.
- **If D/R doesn't beat M:** freedom of direction is harmful here too.
- **Reported:** R/trade, daily Sharpe, winning days, the best 10 days' share, by year, buy share by year.
