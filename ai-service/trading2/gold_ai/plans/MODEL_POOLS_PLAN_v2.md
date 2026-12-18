# Plan v2: the pools model + "identity card" features for each signal (2026-12-12)

**The idea:** today's features describe the **market** at the moment of the signal, but not **the signal itself**. Two candidates in the same minute look almost identical to the model.
v2 adds features that describe the move that produced the signal, the way a trader sees it with their eyes: how strong the original move was, how deep the pullback is, the trigger candle, and activity.

## What stays exactly as v1 (`MODEL_POOLS_PLAN.md`)
- The candidates (v1's 71 a day, without COMPRESS).
- The exit, the label, training W12 monthly, the settings, the selection rule (top 20%, at most 5 open), and the comparisons.

## What gets added (`mp_setup.py`)
- **All signed with the trade's direction**, all known at the close of the decision minute.
- **Impulse and pullback** (a zigzag on completed M5 closes, at two scales: a 0.5 and 1.0 ATR_H1 reversal), for each scale:
  - the size of the last leg in the trade's direction (ATR) and its duration;
  - the pullback depth as a share of the leg;
  - the pullback duration;
  - the pullback's speed ÷ the leg's speed;
  - are we in a pullback now?
- **Oscillators:**
  - RSI14 on M5 and M15, RSI2 on M15 (as the trade sees it);
  - z-score of 60 minutes;
  - the length of the M5 streak with or against the trade.
- **The trigger candle** (last completed M5 and the M1 minute):
  - body ÷ range with the trade;
  - the wick on the trade's side and the wick against it.
- **Time:** minutes since the day's extreme in the trade's direction, and since the day's extreme against it.
- **Activity:**
  - the tick volume of the last 15 minutes ÷ its median for the same time over the previous 20 days;
  - the last 15 minutes ÷ the last hour.

**Leakage test before training:** the cut test (as in v1) on the new features.

## Seeds
- Because v1 varies with the seeds (+0.018 → +0.036 across 5 seed sets), v2 runs with **3 seed sets** (1,2,3 / 11,12,13 / 21,22,23).
- It's compared with v1 on the same 3 sets.

## What counts as an improvement (2024-01 → 2026-11)
1. The mean of v2 over the 3 sets beats **the best** of v1's 3 sets in R/trade.
2. **And** v2 beats random selection from the same candidates in all 3 sets.
3. **And** its lift over random in 2018–23 isn't lower than v1's.

**Reported for information:**
- the importance of the new features;
- daily Sharpe, concentration, by year, buys/sells;
- by pool.
