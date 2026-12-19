# Result: one monthly model on top of the candidate pools (2026-12-12)

- **The plan:** `gold_ai/plans/MODEL_POOLS_PLAN.md` (sha 330b0f22…), frozen before training.
- **Code:** `mp_data.py` (candidates + exit + label), `mp_features.py` (features + leakage tests), `mp_train.py`, `mp_eval.py`.
- **Numbers:** `gold_ai/reports/model_pools_eval.csv`, `model_pools_random.csv`.
- **Candidates:** 198,295 (71 a day): POOL16 + DIP8 + X6 + round $50 with a retouch + the composite strategy.
- **Exit:** 1.25 ATR inside the band + partial at the dynamic target. **Label:** net R clipped to [−1.5, 3].
- **Leakage tests passed:**
  - cutting the data at 2025-03-14 didn't change any feature for the candidates before it;
  - the family's recent performance matched a brute-force calculation on 300 random samples.

## The conditions written before training (2024-01 → 2026-11), main rule W12, top 20%, at most 5 open
| Condition | Result | |
|---|---|---|
| Beats random selection from the same candidates | **+0.030** vs. −0.006 (mean of 50 draws; sd 0.012); **no random draw reached the model** | ✔ |
| Positive after costs | +0.030R/trade, **+130R** | ✔ |
| Positive in two of three years | 2024: **−0.019** · 2025: **+0.078** · 2026: **+0.046** | ✔ |

## The full picture
| | A day | R/trade | Winning days | Profit from the best 10 days | Daily Sharpe | Max drawdown | Buys | R buys / sells |
|---|---|---|---|---|---|---|---|---|
| **Model (main) 2024–26** | 6.0 | **+0.030** | 46.6% | 127% | 0.50 | −92R | 54% | +0.071 / −0.020 |
| Model (main) 2018–23 | 6.2 | −0.036 | 45.2% | | −0.72 | −413R | 55% | −0.052 / −0.016 |
| Random same count 2024–26 | 9.2 | −0.006 | 47.8% | | −0.20 | | | |
| Random same count 2018–23 | 9.4 | −0.059 | 41.9% | | −1.92 | | | |
| All candidates raw 2024–26 | 75 | −0.001 | 45.8% | | −0.05 | | | |
| **Round $50 raw only 2024–26** | 1.6 | **+0.075** | 47.3% | 60% | **1.42** | −32R | 53% | +0.067 / +0.084 |

**For information (not used to choose):**
- W12 top 10%: +0.050, 2.1/day.
- W24 top 20%: +0.028.
- W24 prediction > 0: +0.024, 13.9/day, winning days 48%, Sharpe 0.70, the best 10 days = 83% of the profit.
- W6 is weaker than W12 and W24.

**By pool (main rule, 2024–26):** DIP8 +0.030 (2,674 trades) · X6 **+0.076** · STRONG +0.071 · POOL16 **−0.019**.
**The strongest families:** zscore_dip, down_streak, failed_break, autocorr_switch, r50_retouch, jpy_haven.
**The weakest:** vwap_dip, drop_from_high, orb_london, lvl_pivot.
**Months:** 21 of 35 winning.

## The honest reading
1. **The model learned something real:**
   - it beats random selection from the same candidates by about 3 standard deviations in 2024–26;
   - it beats it in 2018–23 too (−0.036 vs. −0.059), even though there the cost makes everything negative.
   - It passed the conditions we wrote before seeing any result.
2. **But it isn't yet what the owner wants:**
   - 2024 is negative.
   - The daily Sharpe is 0.5 only.
   - The winning days are 47%.
   - **The profit is still concentrated:** the best 10 days give more than the whole total.
3. **The buy bias didn't completely go away** (+0.071 buys vs. −0.020 sells), even though the direction isn't a feature.
   - The reason: directional features like the daily trend favor buys when gold is rising.
   - But the correlation with gold's daily move is low (0.05).
4. **Raw round $50 on its own is still better on the daily Sharpe** (1.42 vs. 0.50) and on the drawdown, with fewer trades.

---

## v1.1: adding COMPRESS (plan `MODEL_POOLS_PLAN_v1.1.md`, sha 8a968c0b…)
**Rebuilding COMPRESS:**
- rebuilt through 2026-11 (`cand_families5.py`);
- it matched all 20,092 minutes of the old file;
- it added about 7.7 candidates a day (79 a day in total).

| 2024–26, main rule | v1 | **v1.1** |
|---|---|---|
| R/trade | +0.030 | **+0.006** |
| Daily Sharpe | 0.50 | **0.11** |
| Beats random selection? | yes (no draw out of 50 reached it) | **no** (26% of draws matched or beat it) |
| By year | −0.019 / +0.078 / +0.046 | −0.032 / +0.015 / +0.047 |

- **COMPRESS's own contribution after selection:** 468 trades, −0.004 (−1.8R).
- **v1.1 fails the first condition.**
- **The more important point:** adding one family dropped the result from +0.030 to +0.006. **That means v1's gain isn't solid.** It changes a lot with a small change in the candidates.

## v1.2: treating the concentration with a daily rule chosen monthly (plan `MODEL_POOLS_PLAN_v1.2.md`, sha 596cec6a…)
**Diagnosis:**
- Days with more than 9 trades lose (−355R in 2024–26). These are choppy days.
- **"The first 3 trades a day" looks very strong in 2024–26** (+0.105, Sharpe 1.20).
- **But it's worse in 2018–23** (−0.052).
- **Its gain comes from the 18:00–23:00 NY evening trades and from buying in the last two years.**

| 2024–26 | v1 as is | **v1 + monthly choice** | Random + the same monthly choice (mean of 20) | v1.1 + monthly choice |
|---|---|---|---|---|
| A day | 6.0 | 3.6 | 3.6 | 3.7 |
| R/trade | +0.030 | **+0.050** | +0.014 | +0.014 |
| Daily Sharpe | 0.50 | **0.67** | 0.22 | 0.19 |
| Profit from the best 10 days | 127% | **112%** | — | 387% |
| Max drawdown | −92R | −75R | −75R | −66R |
| By year | −0.019 / +0.078 / +0.046 | **−0.054 / +0.147 / +0.075** | | −0.006 / −0.048 / +0.079 |

- **On v1:** v1.2 passes its written conditions (higher Sharpe, lower concentration, two positive years out of three).
  - **But the improvement is small:** the best 10 days still bring in more than the whole profit.
  - **2024 got worse.**
- **On v1.1:** it doesn't help (below the random comparison).
- **The chosen rules shift a lot from month to month.** For v1 in 2024–26:
  - first2 for 6 months;
  - stop2 for 11 months;
  - first6 for 7 months;
  - and the rest scattered.

## The honest reading
1. **Treating the concentration with daily rules didn't solve the problem.** It improved the numbers a little, but the profit is still concentrated in a few days.
2. **v1's gain is fragile.** A small change to the candidate list wiped most of it out.
   - So before building more on top of this model, we need to know whether +0.030 is real or just luck in choosing the family list.
3. **The strong pattern found (evening + buying in 2024–26)** is a property of recent gold behavior, not a rule for the model.

---

## How solid is v1? (plan `MODEL_POOLS_ROBUST_PLAN.md`, sha 5f17c241…)
- **41 retrains on 2024-01 → 2026-11:**
  - 5 seed sets;
  - removing each pool on its own (4);
  - removing each family on its own (32).
- **When a family is removed:** the features that depend on it (crowding, agreement, the pool's performance) are rebuilt without it.
- The first set reproduced v1 exactly (+0.0296).

| Group | Runs | Lift over random > 0 | Smallest lift | Median lift | Largest lift | Median model R/trade | Median daily Sharpe | 2024 positive |
|---|---|---|---|---|---|---|---|---|
| Seeds | 5 | **5** | +0.024 | +0.031 | +0.041 | +0.026 | 0.43 | 0 of 5 |
| Removing a pool | 4 | **4** | +0.017 | +0.033 | +0.044 | +0.016 | 0.27 | 0 of 4 |
| Removing a family | 32 | **32** | +0.014 | **+0.031** | +0.054 | +0.023 | 0.39 | 4 of 32 |

**The written conditions:**
- the lift is positive in all seed runs ✔;
- 3 of 4 pools or more ✔ (4/4);
- 29 of 32 families or more ✔ (32/32);
- median ≥ +0.02 ✔ (+0.031).
- → **v1's gain counts as solid under the conditions we wrote.**

**But be careful:**
1. **The model's own R/trade** is between +0.007 and +0.042 depending on the run. Part of the "lift" comes from random selection being negative.
2. **2024 is negative in 37 of 41 runs.** The gain is mostly from 2025–2026.
3. **Removing any family doesn't kill the gain, but adding COMPRESS (v1.1) cut it to about +0.008.**
   - Our explanation: COMPRESS added 10% new candidates of a different kind, so it changed the training mix.
   - So the model is sensitive to **what we add**, not to **what we remove**.
- The daily Sharpe stays low (0.2–0.7) whatever we do.

---

## v2: "identity card" features for each signal (plan `MODEL_POOLS_PLAN_v2.md`, sha edcbd804…)
- **28 new features** (`mp_setup.py`): the impulse and the pullback at two scales, RSI and the z-score with the trade, the trigger candle, time since the day's extremes, and tick-volume activity.
- **The fork session:**
  - confirmed no leakage (the cut test), and checked the zigzag by hand on 600/600 rows;
  - measured the ceiling: 2024–26 v1 0.019 → v1+setup 0.022 (random placebo 0.014), so the ceiling barely rose (`docs/MP_SETUP_CEILING_RESULT.md`).

| 2024–26 | v1 (3 seed sets) | v2 (3 seed sets) |
|---|---|---|
| R/trade | +0.030 / +0.018 / +0.026 | +0.019 / +0.029 / +0.026 (mean **+0.025**) |
| Lift over random | +0.035 / +0.024 / +0.033 | +0.028 / +0.038 / +0.036 |
| Daily Sharpe | 0.50 / 0.30 / 0.43 | 0.32 / 0.49 / 0.45 |
| 2024 | **−0.019 in all three** | **+0.014 / +0.029 / +0.017** |
| 2025 | +0.078 / +0.046 / +0.057 | +0.017 / +0.017 / +0.031 |
| 2026 | +0.046 / +0.040 / +0.054 | +0.028 / +0.040 / +0.031 |
| Lift over random 2018–23 | +0.024 / +0.030 / +0.022 | **+0.038 / +0.039 / +0.047** |

**The written conditions:**
1. The mean of v2 (+0.025) beats the best of v1 (+0.030)? ✘
2. Beats random in all three sets? ✔
3. Lift in 2018–23 not lower than v1? ✔ (higher)
- → **v2 isn't an improvement under the main condition.**

**What changed, though:**
- **v2 spread the profit more evenly over the years:** the three years positive in all three sets, while v1 always loses 2024.
- v2's lift in the old years is clearly higher.
- But the total and the daily Sharpe didn't go up.
- **The new features took 21% of the model's importance.** The strongest of them: the duration of the original move (`z10_imp_min`) and its size.

---

## Freedom to learn direction (plan `MODEL_POOLS_DIR_PLAN.md`, sha f44d57ee…)
**The arms:**
- **M** = v1 (mirror);
- **D** = v1 + buy/sell;
- **R** = raw features + buy/sell;
- **T** = a no-AI rule: only candidates in the direction of the daily trend.

| 2024–26 | Per day | R/trade | Winning days | Best 10 days | Daily Sharpe | Buy % (2024/25/26) | By year (2024/25/26) | 2018–23 |
|---|---|---|---|---|---|---|---|---|
| M | 6.0 | +0.030 | 46.6% | 127% | 0.50 | 56/68/38 | −0.019 / +0.078 / +0.046 | −0.036 |
| D | 5.9 | +0.031 | 46.7% | 126% | 0.52 | 58/69/36 | −0.022 / +0.082 / +0.051 | **−0.024** |
| R | 6.0 | **+0.036** | 48.9% | 102% | **0.62** | 60/**81**/44 | −0.037 / **+0.155** / +0.010 | **−0.060** |
| T + random at the same count | 8.6 | +0.024 | 48.8% | 144% | 0.52 | 75% | −0.022 / +0.072 / +0.035 | −0.058 |
| **T all candidates with the trend (raw)** | **44** | **+0.029** | 46.1% | 91% | **0.69** | 77% | −0.021 / +0.087 / +0.013 | −0.054 |

**The reading:**
1. **D ≈ M:** knowing buy/sell on top of the mirror didn't change anything in 2024–26 (it's within seed noise: v1 ranges 0.018–0.036). It's slightly better in 2018–23.
2. **R** is the best on paper in 2024–26, **but all of its gain is from 2025:**
   - 81% buys;
   - +0.155 in 2025;
   - while 2024 is −0.037 and 2026 +0.010;
   - and in 2018–23 it's the worst (−0.060).
   - This is exactly "riding a year's trend", the same pattern as ED and P2.
3. **The surprise is the simple rule:**
   - all candidates in the direction of the daily trend, with no model, give +0.029 and Sharpe 0.69 in 2024–26, at 44 trades a day;
   - that's the same level as the model.
   - **That means most of what the model "chooses" in 2024–26 can be got with one trend rule.**
- **The verdict per the plan:** R beats M and T in R/trade, but the gain is inside the seed noise, comes from one year, and is clearly worse in the old years. → **Freedom of direction doesn't add anything reliable.** The gain is the trend.

---

## The model with no target (plan `MODEL_POOLS_NOTARGET_PLAN.md`, sha 200d7a36…)
**The setup:**
- Same stop (1.25 ATR), **no target**, closing at the end of the day at the latest.
- The recent-performance features were rebuilt on the new outcomes.
- Everything else as in v1.

| 2024–26 | Per day | R/trade | Winning days | Best 10 days | Daily Sharpe | Total | Max drawdown | By year (2024/25/26) | R buys / sells |
|---|---|---|---|---|---|---|---|---|---|
| v1 partial target | 6.0 | +0.030 | 46.6% | 127% | 0.50 | +130R | −92R | −0.019 / +0.078 / +0.046 | +0.071 / −0.020 |
| **Model, no target** | 5.4 | **+0.079** | 42.5% | **80%** | **0.95** | **+313R** | −87R | **+0.051 / +0.139 / +0.047** | +0.147 / +0.002 |
| Random, no target (mean of 50) | 8.8 | +0.029 (sd 0.015) | 42.7% | 293% | 0.56 | +188R | −156R | | +0.068 / −0.019 |
| All candidates raw, no target | 75 | +0.037 | 38.6% | 97% | 0.90 | | −861R | +0.007 / +0.052 / +0.054 | |

- **Against random:** no random draw out of 50 reached the model's R/trade, and 6% reached its Sharpe.
- **2018–23:** model −0.036 vs. random −0.045 (24% of draws reached it). A weak gain in the old years.
- **Details for 2024–26:**
  - 24 winning months out of 35; the worst month −57R, the best +78R;
  - the worst day −20R, the best day +31R;
  - the total without the best 10 days: +62R.
- **Where the profit comes from:**
  - 57% of the chosen trades are in the direction of the daily trend: **+0.150**;
  - against the trend: −0.017;
  - buys +0.147, sells +0.002.

**The verdict per the plan:** it beats v1 on the daily Sharpe (0.95 vs. 0.50) and beats its random baseline. → **No target + model is better than partial + model** in 2024–26.
- The concentration (the best 10 days' share) got **lower**, not higher, compared with v1, but the winning days dropped from 47% to 42%.

**Caution:**
- Most of the profit is from buys and from trades with the daily trend in a rising market.
- In 2018–23 the gain is weak.

---

## How solid is the model with no target? (plan `MODEL_POOLS_NOTARGET_ROBUST_PLAN.md`, sha a3904777…)
- **41 retrains on 2024-01 → 2026-11.** The first set reproduced the result exactly (+0.079, Sharpe 0.95).

| Group | Runs | Lift over random > 0 | Lift (smallest / median / largest) | Model R/trade (smallest / median) | Daily Sharpe (smallest / median) | 2024 / 2025 / 2026 positive |
|---|---|---|---|---|---|---|
| Seeds | 5 | **5** | +0.026 / +0.046 / +0.069 | +0.060 / +0.079 | 0.71 / 0.95 | 5 / 5 / 4 |
| Removing a pool | 4 | **4** | +0.034 / +0.069 / +0.112 | +0.061 / +0.091 | 0.77 / 0.98 | 3 / 4 / 4 |
| Removing a family | 32 | **32** | +0.036 / **+0.070** / +0.100 | +0.064 / +0.095 | 0.74 / **1.11** | **32 / 32 / 30** |

**The conditions:** 5/5 ✔, 4/4 ✔, 32/32 ✔, median +0.070 ≥ +0.02 ✔ → **solid.**
- And clearly stronger than v1:
  - the smallest model R/trade in any run is +0.060;
  - the smallest daily Sharpe is 0.71;
  - 2024 is positive in 40 of 41 runs (v1: 4 of 41).
- **For information only (not chosen, it was seen after the result):** removing POOL16 gave +0.140 and Sharpe 1.49. POOL16 weighs the model down here too.
- **The weakest year is 2026:** negative in 3 runs out of 41 (between −0.016 and −0.029).
