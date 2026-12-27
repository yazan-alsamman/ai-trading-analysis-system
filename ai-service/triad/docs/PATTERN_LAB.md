# Pattern lab — "the level as a magnet": predict that price is on its way to a level, and trade toward it (gold)

Fixed 2026-11-27, before any look at the data for this question (user idea, clarified twice).

**STATUS: CLOSED after the LAB stage (2026-11-27).** No pattern beat the random walk after costs (reports/lab_magnet.md).
CONFIRM (2021–23) and TEST (2024–25) were never opened and remain sealed for this question.

## Idea
A SEPARATE strategy, not part of v1.2 and not a filter or add-on to it. We know the important levels (v1.2's: previous day
high/low, previous week high/low, Asia high/low, previous 4 h block high/low, $25 round numbers). Price often travels to such a
level and breaks it. Question: does the WAY price is moving (its pattern in the last minutes/hours) tell us it is heading to a
level? If so, enter toward the level and take profit at the level (the level is the magnet / target).

## What is new vs earlier work
reports/level_magnet*.md (2026-11-24) found that for RANDOM minutes the nearer level is reached about as often as a random
walk predicts (no magnet), and that a simple trend score tilts it by only 1–2 points; level-to-level trades lost
(−0.16 / −0.10R). This lab does not use random minutes: it searches for approach PATTERNS that do predict the trip.

## Events and the fair baseline
CANDIDATE = a minute (checked every 5 min, 02:00–15:00 NY) when the nearest level in one direction is 0.5–2.5 × H1 ATR away and
no other level lies in between. Trade = toward that level, TP just before it (level − 0.05 ATR), SL at distance s on the other
side (s tried in the LAB, e.g. equal to the distance, or 1 ATR), out at 16:55 NY.
Fair baseline: for a random walk, P(reach the TP before the SL) = s ÷ (d + s). A pattern is only interesting if it beats this
probability by more than the costs.

## Pattern families to try in the LAB (examples, not a limit)
speed and straightness of the move toward the level (efficiency ratio), pullback sizes during the move, higher lows / lower
highs toward the level, coiling, candle size growth, tick-volume trend, how far it has already travelled, how many levels it has
already broken today in that direction, the level type and distance, time of day, H1/H4 trend, earlier touches of that level.

## Year roles (gold, FxPro M1)
| role | years | rule |
|---|---|---|
| **LAB** | 2016–2020 | free exploration: any pattern, any setting, any number of tries |
| **CONFIRM** | 2021–2023 | each candidate checked here; every check counted; after 3 checks of one family the bar rises |
| **TEST (sealed)** | 2024–2025 | opened ONCE, at the end, for the final frozen candidates only |
| 2026 | lockbox already used | information only |

## Gates
- CONFIRM: same sign as in the LAB, at least half the LAB effect, t ≥ 2 (t ≥ 2.5 after 3 checks of one family).
- TEST (once): avg net R ≥ +0.05, t ≥ 2, ≥ 100 trades over 2024–25, and the reach-rate beats the random-walk baseline.
  Correlation with v1.2 is reported (lower is better for running both), not a gate. Anything else = FAIL and the idea is closed.
