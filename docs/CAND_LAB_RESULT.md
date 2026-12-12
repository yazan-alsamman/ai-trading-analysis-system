# Candidate lab: raw candidates + exits, with no model (result)

**Date:** 2026-12-12. **Code:**
- `gold_ai/experiments/cand_lab.py` (the lab and the exit grid) and `cand_families.py` (the entry rules).
- Run: `python -m gold_ai.experiments.cand_lab <family...>`.

**Numbers:**
- `gold_ai/reports/cand_lab_summary.csv` (every family × every exit).
- `cand_lab_round_placebo.csv`.
- `cand_lab_round_variants.csv`.

**Idea:** before any model, we look for entries that are not losing on their own. Every rule is tested against the same exits:
- **Stop:** 0.5 to 4 ATR_H1, or structural.
- **Target:** 1R, 2R, none, or a trail (breakeven at +1R, then 1R behind the best price).
- **Exit time:** after an hour, or at the end of the day.

Costs as always (spread + 2 points + 7$ commission). The baseline is random entries.

**Sources:**
- Rules I wrote: London and NY open breakouts, Asia range break, previous-day sweep, a strong 15-minute candle, VWAP pullback.
- Rules from the owner's earlier project `ai-trading-analysis-system` (read by an agent): level breaks (previous day, 5 days, week, Asia, round $50, pivot) and time momentum at fixed times.

## 1. Most families ≈ random
**Stop 2 ATR, exit at the end of the day:**
- **Random:** −0.041R. That's pure cost.
- **The best "normal" families** (Asia break, London open, VWAP, 15-minute candle): only −0.006 to −0.025.
- **Zones raw:** −0.048.

Their profit in 2024–26 is mostly gold's rise: random buys alone are +0.05.

## 2. Round levels: the first raw candidate that's positive in every period
**The rule:** whenever price crosses a multiple of $50, trade in the direction of the cross. Entry at the next minute's open.

**The comparison test (the most important):** the same levels shifted by $12.5, $25 or $37.5 lose (≈ −0.04, like random). Only the true round levels win, and rounder is stronger:

| Levels (stop 2 ATR, end of day) | R/trade | 2016–19 | 2020–23 | 2024–26 | Positive years |
|---|---|---|---|---|---|
| **$100** | **+0.182** | +0.34 | +0.19 | +0.12 | 10 of 11 |
| **$50** | **+0.099** | +0.12 | +0.10 | +0.09 | 8 |
| $50 shifted by $25 | −0.043 | −0.16 | +0.03 | −0.05 | 4 |
| $25 | +0.009 | −0.04 | +0.05 | 0.00 | 6 |
| $10 | −0.031 | | | | 4 |

**More candidates:**
- Every crossed $50 level, all day: 0.5 a day, +0.12.
- **With a second touch after price moves 1 ATR away: about 1 a day.** With a 2 ATR stop and a 2R target or end of day: **+0.080, positive in all 11 years** (2016 +0.006 … 2026 +0.145).

**Other details:**
- **Hours:** spread across the day (Asia +0.13, London +0.10, NY morning +0.09, evening +0.08). Only NY afternoon is ≈0.
- **Direction:** sells +0.095, buys +0.066. So it's not just the gold trend.
- **Count grows with price:** 0.5 a day in 2016, about 4 a day in 2026, because the $50 levels are close together when the price is 4000.

**Combined with zones (2024 → 2026/11, raw with no model, no limit on open trades):**

| | Total | Sharpe |
|---|---|---|
| Zones (locked) | +89R | 0.88 |
| Round $50 | +163R | 1.87 |
| Both | +252R | 1.71 |

Daily correlation 0.23.

## 3. Other levels
- **5-day high/low break:** +0.077 (2 ATR); positive 2020–25, ≈0 in 2016–19.
- **Week high/low, previous day, pivot:** ≈0.

## Caveats
- The $50 levels were chosen in the owner's earlier project after seeing results. But our test here is on different data (FxPro M1, our own fill) and the comparison test passes clearly.
- The results here allow overlapping trades with no limit on open trades.
- Entry at the next minute's open is worse than a stop order at the level, so this is conservative.

## Next
Build the round-levels engine properly: a limit on open trades, choosing the exit with neighboring settings, and then a monthly filter on top of a pool that's already positive.

## 4. More candidates (round two, 2026-12-12)
**What I tried:** crossing more levels where trader orders tend to collect. Every family was also tested against the same levels shifted by ±0.5 ATR_H1 as a comparison. A second touch is allowed after price moves 1 ATR away. **Numbers:** `gold_ai/reports/cand_lab_levels2.csv`.

**Stop 2 ATR, target 2R or end of day:**

| Level | A day | R/trade | Shifted +0.5 | Shifted −0.5 | 2024–26 |
|---|---|---|---|---|---|
| Day open | 1.3 | −0.043 | −0.037 | −0.064 | −0.05 |
| Week open | 0.8 | −0.022 | −0.054 | −0.035 | +0.02 |
| Month open | 0.4 | −0.070 | −0.062 | −0.046 | −0.10 |
| Previous close | 1.6 | −0.043 | −0.042 | −0.068 | −0.02 |
| London open (03:00) | 2.1 | −0.052 | −0.025 | −0.055 | −0.01 |
| NY open (09:30) | 1.6 | −0.082 | −0.096 | −0.071 | −0.04 |
| Previous day high/low | 1.7 | −0.025 | −0.001 | −0.018 | 0.00 |
| Previous month high/low | 0.3 | +0.013 | +0.006 | −0.014 | +0.14 |
| **20-day high/low** | 0.4 | **+0.071** | **+0.091** | **+0.078** | **+0.18** |
| Running day high/low (after 3 hours) | many | −0.019 | | | +0.06 |

**The reading:**
- **All the opens and the previous close = random.**
- **20-day high/low is positive, but its shifted versions are just as positive.** So the exact level doesn't matter; what matters is that price is near the 20-day extreme and moving with it (momentum near the extremes).
  - It's positive mostly since 2020 and strongest in 2024–26 (+0.18).
  - By hour: Asia +0.36 and London +0.13; NY and evening ≈ 0.
- **The round levels are still the only level where the exact spot matters.**

**The survivors so far (raw, with no model):**

| | 2016–2026 Sharpe | 2024+ Sharpe |
|---|---|---|
| Round $50 crossings | 1.14 | 1.87 |
| Momentum near 20-day extremes | 0.71 | 1.75 |
| **Both** | **1.24** | **2.19** |

Daily correlation between them 0.21–0.27. They share the same minute on only 4% of trades.

## 5. Round three: news, multi-day extremes, tick-volume spikes
**Numbers:** `gold_ai/reports/cand_lab_news.csv`, `cand_lab_extremes_tv.csv`.

**USD news** (category A = jobs, CPI, the Fed; B = the rest):
- **The test:** the move 5, 15 or 30 minutes after the release, if it's ≥ 0.5 ATR, followed or faded.
- **The result:** the sign flips with the waiting time and the period.
  - The best: follow category A after 30 minutes, +0.064 (2 ATR stop), positive in 7 of 11 years, but **only 317 trades in 11 years.**
  - Category B is all ≈ 0 or negative.
- **Verdict:** no stable candidate. Note: these entries are inside the normal news window (`allow_news=True`).

**Breaking the high/low of the last N days** (first cross per day):

| N | A day | R/trade (2 ATR, 2R/end of day) | 2016–19 | 2020–23 | 2024–26 | Positive years | Buys | Sells |
|---|---|---|---|---|---|---|---|---|
| 2 | 0.60 | −0.015 | −0.05 | −0.06 | +0.09 | 6 | +0.04 | −0.08 |
| 5 | 0.39 | +0.037 | −0.04 | +0.04 | +0.13 | 8 | +0.09 | −0.03 |
| 10 | 0.28 | +0.095 | +0.07 | +0.06 | +0.18 | 9 | +0.16 | 0.00 |
| 20 | 0.19 | +0.129 | +0.04 | +0.04 | +0.37 | 8 | +0.19 | +0.03 |
| 60 | 0.11 | +0.175 | −0.05 | +0.16 | +0.44 | 7 | +0.25 | 0.00 |

- **The longer the period, the stronger.** This is the same momentum effect as "near the 20-day extreme".
- **But the profit is mostly on buys, and gold tripled from 2016 to 2026.** So part of it is the long-term uptrend. Sells ≈ 0: not losing, but not winning either.
- With a 1R target and a one-hour exit, the 60-day version is positive in every period including sells (+0.16), but it's 0.11 a day only.

**Tick-volume spikes** (one minute with volume ≥ 5× and range ≥ 3× its last hour): following and fading both lose (−0.06 to −0.16).

## Summary so far
| Family | A day (all years) | Raw | Note |
|---|---|---|---|
| **Round $50/$100 crossings** | ~1 (4 in 2026) | +0.08…+0.18 | the only one where the exact level matters; both directions; all years |
| **Break of the 10–60-day extremes** | 0.1–0.3 | +0.10…+0.18 | momentum; leans toward buys (gold's uptrend) |
| Zones (locked) | 1.7 after the model | +0.07 after the model | raw −0.05 |
| Everything else (opens, sessions, sweeps, news, volume, time momentum) | | ≈ random | |

## 6. Strategies separate from the current candidates (round four, 2026-12-12)
**The goal (from the owner):** strategies that produce candidates inside the day, raw close to zero, **with low correlation to POOL16** (the 16 families, saved in `gold_ai/experiments/cand_pool.py`).
POOL16 is all breakouts, momentum and levels, so I went to different types: mean reversion, fixed times, the dollar, the weekend gap, pullbacks.
**Numbers:** `gold_ai/reports/cand_new_r4.csv`, `cand_new_r5.csv`. **Code:** `cand_families2.py`, `cand_new.py`.

**Stop 2 ATR, target 2R or end of day (random = −0.049):**

| Strategy | A day | R/trade | 2016–19 | 2020–23 | 2024–26 | Daily correlation with POOL16 |
|---|---|---|---|---|---|---|
| **Dip within the trend (M5 RSI < 25, H4 trend)** | 1.0 | **−0.011** | −0.01 | −0.02 | −0.01 | **−0.18** |
| Fixed-hour effect (learned from the past 250 days) | 0.8 | −0.033 | −0.12 | +0.03 | +0.01 | 0.19 |
| Intraday momentum (open→10:00, entry 14:30) | 0.5 | −0.032 | −0.06 | −0.02 | −0.01 | 0.13 |
| Dollar index lead (gold hasn't moved yet) | 3.9 | −0.042 | −0.09 | −0.03 | −0.01 | 0.39 |
| Bollinger fade M15 | 4.2 | −0.062 | −0.07 | −0.06 | −0.05 | −0.30 |
| Pullback to the H1 EMA20 | 3.5 | −0.063 | −0.15 | −0.02 | 0.00 | 0.16 |
| Weekend gap fade | 0.05 | −0.172 | | | | 0.01 |

**Variants of the dip within the trend** (to make sure it isn't one lucky setting):

| Variant | A day | R (2R/end of day) | R (trailing stop) | Correlation with POOL16 |
|---|---|---|---|---|
| M5, RSI 20, H4 trend | 0.3 | −0.032 | −0.034 | −0.15 |
| M5, RSI 25, H4 trend (original) | 1.0 | −0.011 | −0.010 | −0.18 |
| **M5, RSI 30, H4 trend** | **2.3** | −0.020 | **−0.009** | −0.13 |
| M15, RSI 25, H4 trend | 0.5 | −0.044 | −0.045 | −0.24 |
| M5, RSI 25, H1 trend | 0.8 | −0.022 | −0.023 | −0.09 |
| M5, RSI 25, daily trend | 1.0 | −0.029 | −0.019 | −0.22 |
| **M5, RSI 25, no trend (control)** | 2.1 | **−0.053** | −0.055 | −0.43 |

**The reading:**
- **The dip within the trend is the new family that fits what was asked:**
  - Raw between −0.01 and −0.03 in every variant, every one better than random.
  - Close to zero in all three periods.
  - **Negatively correlated with POOL16**: it makes money on days when the breakouts lose, and the other way round.
  - **The trend filter is what makes it work:** without it, the result is worse than random.
- **Fixed hours and intraday momentum:** slightly better than random, low correlation. Weak, but they can enter the pool.
- **The dollar index:** too correlated with POOL16 (0.39), so it adds little.
- **Bollinger, the EMA pullback, and the weekend gap:** worse than random. Closed.

## 7. More pullback-within-trend ideas (round six) and the second pool DIP8
**Trend everywhere:** the slope of the EMA50 over the last 3 completed H4 bars. **Numbers:** `gold_ai/reports/cand_new_r6.csv`.

| Idea | A day | R (2 ATR, 2R/end of day) | R (3 ATR, end of day) | Correlation with POOL16 |
|---|---|---|---|---|
| Failed break of the last 2 hours' low/high, with the trend | 6.0 | **−0.017** | **−0.005** | 0.16 |
| 4 consecutive M5 bars against the trend | 6.0 | −0.021 | −0.006 | 0.26 |
| RSI(2) on M15 against the trend | 5.3 | −0.025 | −0.008 | 0.13 |
| Price 2 SD from its last-hour mean, with the trend | 9.0 | −0.024 | −0.009 | 0.27 |
| ↳ same without trend (control) | 18.2 | −0.049 | −0.033 | 0.42 |
| Price 1 ATR from the VWAP, with the trend | 4.0 | −0.039 | −0.030 | −0.28 |
| ↳ same without trend (control) | 9.2 | −0.062 | −0.049 | −0.59 |
| Price 1.5 ATR from the day's high/low, with the trend | 9.7 | −0.043 | −0.026 | 0.02 |

**Every idea did better with the trend than without it.** This confirms that the trend filter is where the value comes from.

**The second pool DIP8** (`cand_pool.load_dip`): the 8 pullback ideas from rounds four through six.

| | A day | R (2 ATR, 2R/end of day) | 2016–19 | 2020–23 | 2024–26 | Buys / sells |
|---|---|---|---|---|---|---|
| Random | | −0.049 | | | | |
| POOL16 | 16.8 | −0.027 | −0.06 | −0.03 | +0.03 | buy-heavy |
| **DIP8** | **39.8** | **−0.029** | −0.06 | −0.02 | 0.00 | **−0.032 / −0.026 (balanced)** |
| **Both** | **55.4** | **−0.029** | −0.06 | −0.02 | +0.01 | |

- **Daily correlation between DIP8 and POOL16: 0.11 (0.18 with a 3 ATR stop).** Nearly independent.
- **55 candidates a day over 22 hours,** all near zero. This is the base the model will choose from.

## 8. SMC / ICT ideas and composite technical strategies (round seven)
**The request (owner):** entirely new ideas such as SMC/ICT, or composite strategies with several entry confirmations.
**Exact definitions:** in `cand_families3.py`. They use completed bars only. **Numbers:** `gold_ai/reports/cand_new_r7.csv`.

| Strategy | A day | R (2 ATR, 2R/end of day) | R (3 ATR, end of day) | R (structural stop) | 2016–19 | 2020–23 | 2024–26 | Corr. POOL16 | Corr. DIP8 |
|---|---|---|---|---|---|---|---|---|---|
| Random | | −0.049 | −0.031 | | | | | | |
| FVG retest (M5) | 2.9 | −0.047 | −0.032 | −0.115 | −0.09 | −0.04 | +0.02 | 0.52 | 0.05 |
| FVG + H4 trend | 1.5 | −0.035 | −0.027 | −0.104 | −0.10 | −0.04 | +0.07 | 0.41 | 0.51 |
| Order block (M15) | 0.2 | −0.063 | −0.041 | −0.136 | −0.19 | −0.01 | +0.04 | 0.14 | 0.01 |
| Order block + trend | 0.1 | −0.051 | −0.035 | −0.104 | | | | 0.13 | 0.13 |
| BOS + retest (with the trend) | 3.9 | −0.015 | **+0.001** | −0.133 | −0.07 | −0.02 | +0.06 | 0.47 | **0.69** |
| Liquidity sweep + MSS (M5) | 8.6 | −0.045 | −0.027 | −0.102 | −0.10 | −0.04 | +0.02 | 0.60 | 0.09 |
| Killzone sweeps (London/NY) | 1.4 | −0.052 | −0.027 | −0.159 | −0.06 | −0.03 | −0.07 | −0.24 | 0.11 |
| **Composite: EMA + MACD + RSI + VWAP + H4 trend** | 1.2 | **+0.028** | **+0.030** | | −0.07 | +0.06 | +0.11 | 0.40 | 0.46 |
| Supertrend + ADX + trend | 0.5 | −0.033 | −0.011 | | −0.03 | −0.03 | −0.03 | 0.23 | 0.43 |

**The reading:**
- **Most SMC/ICT ideas, run on their own, behave like random** (FVG, order block, sweep + MSS, killzones).
- **The ones that are better than random are the same things we already have under a different name:**
  - BOS + retest is a pullback within the trend: its correlation with DIP8 is 0.69.
  - FVG and the sweep are highly correlated with POOL16 (0.5–0.6).
- **SMC structural stops (behind the gap or the block) are very bad, −0.10 to −0.16.** The stop is small, so the cost eats it. This matches what we saw before.
- **The composite strategy with several confirmations is the only positive raw one (+0.03):**
  - positive in 7 of 11 years, and its sells aren't losing;
  - but it isn't independent: correlation 0.4–0.46 with the two pools.
- **Conclusion:** we don't need more candidates of the same kinds. 55 a day is enough. New ideas from the same candles mostly overlap with what we have.

## 9. The last search: sources other than gold's candles (round eight) and the third pool X6
**The idea:** after seeing that new ideas from the same candles repeat what we already have, I looked for sources that are different in substance:
- **Other markets:** silver, the S&P 500, and the yen. Their data before 2023 has bad ticks; I cleaned it, and I'm still reading it with care.
- **The London gold fixing times:** 10:30 and 15:00 London.
- **Spread shocks.**
- **A rule that switches by itself between momentum and reversion:** based on the autocorrelation of the last two days.

**Code:** `cand_families4.py`. **Numbers:** `gold_ai/reports/cand_new_r8.csv`.

| Strategy | A day | R (2 ATR, 2R/end of day) | 2016–19 | 2020–23 | 2024–26 | Since 2023 | Corr. POOL16 | Corr. DIP8 |
|---|---|---|---|---|---|---|---|---|
| Random | | −0.049 | | | | | | |
| Gold lagging silver (catch-up) | 4.3 | −0.033 | −0.06 | −0.03 | −0.01 | −0.02 | −0.12 | 0.07 |
| Sharp drop in the S&P 500 → buy gold | 4.1 | −0.032 | −0.09 | −0.02 | 0.00 | −0.01 | 0.15 | 0.05 |
| Strengthening yen → buy gold | 2.7 | −0.027 | −0.03 | −0.04 | −0.01 | −0.03 | 0.32 | 0.03 |
| Follow the move into the PM fix (15:00) | 0.5 | **−0.001** | −0.07 | +0.02 | +0.05 | +0.04 | 0.25 | 0.06 |
| ↳ fade it (for comparison) | 0.5 | −0.056 | | | | | | |
| Follow the move into the AM fix (10:30) | 0.3 | −0.016 | −0.02 | −0.01 | −0.02 | −0.01 | 0.28 | 0.02 |
| ↳ fade it (for comparison) | 0.3 | −0.045 | | | | | | |
| Self-switching rule (momentum/reversion) | 4.1 | −0.037 | −0.10 | −0.02 | +0.04 | +0.01 | 0.15 | 0.00 |
| Spread shock | 0.02 | | | | | | | |

The spread shock is too rare to measure.

**The third pool X6** (`cand_pool.load_named(X6)`): the six families above, without the spread shock and without the fade versions.

| | A day | R | 2016–19 | 2020–23 | 2024–26 | Buys / sells |
|---|---|---|---|---|---|---|
| POOL16 (breaks and momentum) | 16.8 | −0.027 | −0.06 | −0.03 | +0.03 | −0.021 / −0.033 |
| DIP8 (pullbacks within the trend) | 39.8 | −0.029 | −0.06 | −0.02 | 0.00 | −0.032 / −0.026 |
| **X6 (other sources)** | **15.9** | **−0.031** | −0.07 | −0.03 | +0.01 | −0.037 / −0.026 |
| **All three** | **69.5** | **−0.030** | −0.06 | −0.02 | +0.01 | −0.030 / −0.029 |

**Daily correlation between the pools:** POOL16–DIP8 0.11, POOL16–X6 0.31, DIP8–X6 0.07.

**Correlation between the X6 families themselves:** between −0.07 and +0.14. They are almost completely independent of each other. That's the most important thing in this round.

**The end of the search:**
- 70 candidates a day over 22 hours, from three groups that are nearly independent.
- All of them are raw near zero, between −0.03 and 0.00, while random is −0.05.
- The search for candidates is closed here. The next question is the model.
