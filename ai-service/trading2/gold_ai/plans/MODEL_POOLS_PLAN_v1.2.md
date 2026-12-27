# Plan v1.2: treating the concentration with a daily rule chosen monthly (2026-12-12)

**Builds on the v1 model** (and v1.1 when it's done). No change to the candidates, the features, the training or the predictions.
**The only change:** how the trades are chosen within a single day.

## What we found before writing this plan (an analysis of v1, 2024–26)
- **Days with many trades lose:**
  - 10–13 trades a day: −83R;
  - more than 13 trades: −272R;
  - while days with 3–6 trades earned +475R.
  - The many-trade days are choppy days where the model keeps firing.
- **"Take only the first 3 trades of the day" looks very strong in 2024–26:** +0.105R, Sharpe 1.34.
  - **But it's worse in 2018–23:** −0.058 vs. −0.036 for v1.
  - **The reason:** the early trades are the 18:00–23:00 NY evening trades, and those were +0.114 in 2024–26 (buys +0.167) but −0.052 in 2018–23.
  - That is, **the gain comes from a recent session and buying, not from a fixed rule.** We **don't** fix it as a constant.

## The change: a daily rule the system chooses itself every month
- **The fixed menu** (written now, no additions to it later):
  1. all (as v1);
  2. the first 2 a day;
  3. the first 3 a day;
  4. the first 4 a day;
  5. the first 6 a day;
  6. stop after 1 losing trade in the day;
  7. stop after 2;
  8. stop after 3.
  - "Stop after k losses" = we don't open a new trade after k trades of the same day have hit their stop and **closed before** the new entry time.
- **Monthly choice:**
  - at the start of each month we apply each rule to **the model's out-of-sample predictions** over the previous 12 months;
  - we choose the rule with the highest **daily Sharpe** (the owner's goal);
  - then we apply it to the new month.
  - The first chosen month needs 12 months of history (from 2018-07).
- **The rule is chosen only from past data.**

## Measures and conditions (2024-01 → 2026-11)
- **Same measures as v1, plus:**
  - which rule got chosen each month;
  - comparison with v1 as it is;
  - comparison with every fixed rule on its own (for information).
- **Success:** the monthly choice beats v1 in 2024–26 on:
  1. the daily Sharpe, **and**
  2. the share of profit from the best 10 days (lower is better),
  - **while staying positive in two of the three years.**
- **The random comparison:** the same monthly choice applied to random selection with the same count (from v1's evaluation), so the gain isn't attributed to the daily rule alone.
