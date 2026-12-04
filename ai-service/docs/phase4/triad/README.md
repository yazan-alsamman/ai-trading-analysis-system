# TRIAD exploratory study used in paper 1

`smc_definitions.md` is copied unchanged from Fadi's TRIAD research folder (`reports/smc_definitions.md`,
generated 2026-11-23 by `scripts/smc_definitions.py`).

- **132 definitions x 2 periods = 264 cells:** BOS 24, CHoCH 24, SWEEP 48, and OB (range/body) and
  FVG retests after BOS or CHoCH, 6 each (36). Variants: M5/M15, swing n = 2/3/5, close vs wick,
  with/without displacement >= 1 ATR, same-bar vs <= 3-bar reclaim, any vs 0.1-1 ATR penetration,
  any swing vs equal highs/lows.
- **Periods:** OOS 2019-2022 and VALID 2023-2026 (gold only).
- **Yardstick:** trade the predicted direction with a symmetric bracket (stop 1 x H1 ATR, target
  1R, at most 240 minutes); random entry is about 0 gross. Net = after FxPro Raw costs.
- **Data:** TRIAD's FxPro gold history, not the INZO research store of the main study. An
  exploratory screen, not registered, and not one of the 26 registered trials.
- **Result:** almost every cell is within -0.04 to +0.07 R gross. Single-period |t| reaches 4.9
  (close-based BOS on 5-minute bars, swing n = 2, 2019-2022, negative: a reversal tendency, not
  continuation); 24 of 264 cells have |t| > 1.96, and none of the five with t > 1.96 stays positive
  in the other period (the best definition positive in both periods has t about 1.7). After costs,
  2 of 264 cells are above zero (at most +0.012 R). No tradable edge.
- **Code:** the screen's script (`scripts/smc_definitions.py`) is in Fadi's TRIAD folder and is not
  part of this repository; this report is included as a report only (paper 1).