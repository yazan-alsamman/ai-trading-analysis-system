# The exit lab v2: dynamic stop and target per trade and per family (2026-12-12)

**The request (owner):**
- The stop and target shouldn't be one fixed rule for everything.
- "No target" isn't acceptable: it concentrates the profit in a few days.
- ATR alone isn't enough: the cost ate the small stops in the old years.
- The judgment is on the current market (2024–2026).

**Code:** `gold_ai/experiments/exit_lab.py`, `exit_choose.py`. **Numbers:** `gold_ai/reports/exit_lab_combos.csv`, `exit_choose.csv`, `exit_choose_picks.csv`.
**Candidates:** the three pools (POOL16 + DIP8 + X6), about 72 a day, raw with no model.

## The rules
- **Stop:**
  - `struct`: beyond the extreme of the last 30 minutes + 0.1 ATR.
  - `atr075`: 0.75 ATR.
  - `atr125`: 1.25 ATR.
  - **All inside a band:**
    - **at least** the larger of 0.5 ATR and the cost ÷ 0.07, so the cost is ≤ 7% of the stop. This floor works on its own across the years: in 2016 it enlarges the stop, in 2026 it has no effect.
    - **at most** 1.5 ATR.
  - No trade is dropped.
- **Target:**
  - `level`: the nearest real level in the trade's direction at least 1R away: today's high/low, yesterday's, the two nearest $50 levels, or the VWAP. Capped at the room left in a normal day (the 20-day median daily range − the range so far).
  - `room50`: half the room left.
  - `fix15`: 1.5R.
  - `partial`: half at the `level` target, the other half to breakeven + costs, then trailing 1R behind the best price.
  - `none`: no target (for comparison only).
  - Everything is closed at the end of the day at the latest.
- **Hand check:** I checked three trades against the raw bars (the stop, the target, the hit time, and the R) and all matched.

## The result 2024-01 → 2026-11 (all candidates, raw)

| Stop | Target | R/trade | Winning trades | **Winning days** | Daily Sharpe | Given back from the best point (R) |
|---|---|---|---|---|---|---|
| struct | none | **+0.040** | 25% | **36%** | 0.75 | **1.79** |
| atr125 | none | +0.034 | 39% | 39% | 0.82 | 1.18 |
| atr125 | fix15 | −0.003 | 44% | 49% | −0.15 | 0.80 |
| atr125 | partial | −0.004 | 46% | 46% | −0.15 | 1.05 |
| atr125 | level | −0.005 | 46% | 48% | −0.22 | 0.76 |
| atr125 | room50 | −0.007 | 47% | **51%** | −0.38 | 0.71 |
| atr075 | (targets) | −0.015…−0.027 | 41–42% | 45–49% | negative | 0.88 |
| struct | (targets) | −0.018…−0.029 | 39–40% | 43–47% | negative | 0.9–1.3 |
| **Per-family choice (walk-forward)** | | **−0.010** | 43% | 47% | −0.48 | |

**Per-family choice by year:** 2024: −0.045 · 2025: **+0.012** · 2026: **+0.006**.

## The reading
1. **What the owner saw in demo is right.**
   - With no target, only 36–39% of days are profitable.
   - **The whole profit comes from 10 days**, and the rest of the days are net negative.
   - The trade gives back on average 1.2–1.8R of the best point it reached.
2. **The dynamic target makes the days steadier,** with winning days 46–51%, and cuts the give-back in half. **But the average turns slightly negative,** −0.003 to −0.03.
   - This means the raw candidates' profit in the current market lives in the big trend days.
   - No target and no stop turns this into a steady edge on its own.
3. **The structural stop (the last 30 minutes) is usually smaller than the floor, so it ends up at 0.5 ATR.** It's the weakest with a target.
4. **The dynamic target usually comes out close: about 1.1–1.4R.** The day's "room left" is mostly small by the time the candidate appears.
5. **Choosing per family** is better than most fixed combos and positive in 2025–2026, **but it isn't positive overall.**
   - The most chosen: atr125 with 1.5R or with partial.

**Conclusion:** exits alone don't create an edge. They decide **the shape** of the profit: spread out or concentrated. The edge must come from the model, which picks the candidates that work.
**For the model stage, I recommend:** a 1.25 ATR stop (inside the band) + partial: half at the dynamic target and the rest trailing.
- It meets the condition of having a real target.
- Its average is close to the best (−0.004).
- It gives back less than no target.
- It keeps part of the big days.
