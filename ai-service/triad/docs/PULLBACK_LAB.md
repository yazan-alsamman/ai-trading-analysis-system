# Pullback lab — strong move → pullback → return to the move's extreme (gold)

Fixed 2026-11-27 before any look at this question (user idea 1 of 2026-11-27). A SEPARATE strategy, not part of v1.2.

**STATUS: CLOSED at the LAB stage (2026-11-27, user).** Limit depths, turn signals, level stops + 2R, 26 end-of-pullback features
with a model, M5 / M15 / H1, reversal and fixed wide stops all lose (reports/lab_pullback*.md). CONFIRM 2021–23 and TEST 2024–25
were never opened.

## Idea
After a strong move (not a single candle), price pulls back and then returns to the end of the move (a retest of the impulse
high / low). Enter during or at the end of the pullback; target = the impulse extreme (no farther); find WHERE / HOW a pullback
ends (depth, old support/resistance, rejection candles, slowing, volume, …) instead of a fixed 30% / 50%.

## Fair baseline (why a high "it came back" rate is not enough)
Entering at depth f of the impulse with the stop at the impulse origin and the target at the extreme, a random walk reaches the
target first with probability ≈ 1 − f (50% at a 50% pullback, 30% at 70%). A pattern must beat that by more than the costs.

## Definitions (LAB stage, may be varied inside the LAB)
- IMPULSE (up; down mirrored): within ≤ 120 min, price rises ≥ 2 × H1 ATR from the lowest low of that window to a new 120-min high;
  the leg extends while new highs come. PULLBACK starts when price falls ≥ 20% of the leg from its high.
- OUTCOME: RETEST = price trades back to the impulse high before trading below the impulse origin (same bar → failure);
  otherwise FAIL, or NONE by 16:55 NY.
- Entries studied: limit at depth f (30–70%), and "end-of-pullback" triggers found in the LAB.

## Years (same roles as docs/PATTERN_LAB.md; CONFIRM and TEST years were never opened for lab questions)
| role | years |
|---|---|
| LAB (free exploration) | 2016–2020 |
| CONFIRM (each check counted; bar rises after 3 checks of a family) | 2021–2023 |
| TEST (sealed, one look at the end) | 2024–2025 |
Note: the ADD study (reports/v12_adds*.md) already saw 2019–2025 outcomes of "pause > 1 ATR then resumption" INSIDE v1.2 trades.
That overlaps this question for those years; a candidate that is basically that rule must be judged mainly on TEST.

## Gates
CONFIRM: same sign as in the LAB, ≥ half the LAB edge, t ≥ 2 (2.5 after 3 checks of one family).
TEST (once): avg net R ≥ +0.05, t ≥ 2, ≥ 100 trades over 2024–25, reach-rate above the random-walk baseline.
