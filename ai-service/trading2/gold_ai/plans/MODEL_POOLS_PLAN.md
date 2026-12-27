# Plan: one monthly model on top of the candidate pools (frozen before any result, 2026-12-12)

**The owner's goal:** a model that really learns, isn't biased toward anything, and is honest. It's judged first on the current market (2024–2026).
This plan is fixed by its sha256 before the first training. Any later change gets written as a new version with its reason.

## 1. Candidates
- **The three pools:** POOL16 + DIP8 + X6.
- **Plus the strong ones:**
  - round $50 crossings with a retouch (`r50_retouch`);
  - the composite strategy (`composite_macd`).
- **Not included, and why:**
  - **The LEVELS book:** the owner allowed it only up to 2025-06.
  - **The P2 book:** it isn't raw candidates. It's another model's picks from the nine families, 68% buys, and it failed its holdout test (T12).
  - **COMPRESS and DAYEXT:** their files end at 2026-06. Their gain was small (+0.013 / +0.003), and rebuilding them would add new risk.
- **Duplicates:** the same minute and the same direction from more than one family = **one row**.
  - The family = the first family the row was found in.
  - A feature counts how many families agree on it.

## 2. One fixed exit, and the label
- **Stop:** 1.25 ATR_H1 inside the band: at least max(0.5 ATR, cost ÷ 0.07), at most 1.5 ATR.
- **Exit:** half at the dynamic target (the nearest real level ≥ 1R, capped at the room left in the day), and the other half to breakeven + costs, then trailing 1R. Everything is closed at the end of the day. (`exit_lab.py`)
- **The label:** the net R of this exit, clipped to [−1.5, +3].

## 3. Unbiased by design
- **The model doesn't see the direction (buy/sell) as a feature.**
- **Every directional feature is signed with the trade's direction:** positive = in the trade's favor.
  - So the model can't learn "buying is better because gold rose over the years". It learns only from the market state, the same way for both directions.
- **We report:** buys vs. sells, and the correlation of the daily profit with gold's daily move.

## 4. Features (all known at the close of the decision minute)
| Group | Features |
|---|---|
| Identity | family (categorical), pool, number of agreeing families, NY hour, weekday |
| Trade shape | stop ÷ ATR, cost ÷ stop, target ÷ stop, room left in the day ÷ ATR; signed distance to: today's high/low, yesterday's high/low, the nearest $50, the VWAP |
| Trend (signed) | EMA50 slope on H1, H4 and D1 in ATR units; moves over 15 min, 1 h, 4 h and since the day's open in ATR |
| Volatility | ATR ÷ its 20-day median; today's range so far ÷ the median daily range; 1-hour volatility ÷ 1-day volatility |
| Crowding | candidates in the last 30 min in the same direction / the opposite direction; distinct families in the same direction in the last 60 min |
| Recent family performance | mean R of the family's last 20 **closed** trades before the decision minute; mean of the pool's last 50 closed trades |
- **Excluded in this version:** features from other markets (their data before 2023 has bad ticks). They're tested later as an addition.
- **Leakage tests before training:**
  - cut test: the features up to time T don't change when we cut the data at T;
  - the family's "recent performance" uses only trades closed before the decision minute.

## 5. Training
- **Monthly walk-forward:** each month the model is trained on the previous **12 months** (the main choice). 6 and 24 months are reported for information.
- The trades close the same day, so nothing leaks over the month boundary.
- **LightGBM regression,** settings fixed with no tuning: 300 trees, learning rate 0.03, 15 leaves, min 200 rows per leaf, 0.8 rows / 0.8 features, lambda 1. Average of 3 seeds.

## 6. Which trades we take
- **The main rule:** the prediction ≥ the 80th percentile of the model's predictions on its training window, and at most 5 trades open at once (whoever comes first).
- **For information:** prediction > 0, and the 90th percentile.

## 7. Evaluation (2024-01 → 2026-11 the main one; 2018–2023 shown)
- **Measures:** R/trade, trades a day, share of winning days, share of profit from the best 10 days, daily Sharpe, max drawdown, results by year and by month, buys/sells, correlation with gold's move, and each pool's and family's contribution.
- **Comparisons:**
  1. all the raw candidates;
  2. **random selection of the same number of trades from the same candidates in the same month** (the most important comparison: does the model choose better than chance?);
  3. round $50 on its own, raw;
  4. the locked zones engine.
- **What counts as success (written now):** in 2024–2026,
  - the model beats random selection from the same candidates in R/trade;
  - **and** it's positive after costs;
  - **and** it's positive in at least two of the three years.
