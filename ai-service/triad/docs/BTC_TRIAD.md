# BTC-TRIAD: a new track on Bitcoin (opened 2026-12-08)

Goal: build an engine on Bitcoin with the same philosophy as gold TRIAD. That means several brains, each with its own
mechanism. Candidates come from explicit rules and are ranked by a walk-forward model on net R. Results are judged
net of cost, against a placebo, with gates registered before the run. The 2026 lockbox is used once.
**Nothing is copied from the gold brains as-is.** Every brain is rebuilt on BTC and judged on its own.

## Data (already on disk)
- `data/processed/drivers/BITCOIN_M1.parquet`: FxPro BITCOIN CFD, M1, 2016-01 → 2026-01-09.
- `data/lockbox/drivers/BITCOIN_M1.parquet`: 2026-01-10 → 2026-11-23. **Clean, never used.** One shot only.
- The spread column = 0 before 2022 (missing). It must be imputed as a % of price from 2022–25, or design starts from 2022.

## Phase 0 fact: cost sets the horizon
Round-trip cost (1.5 × median spread) as a fraction of a 1 × ATR(20) stop:

| year | H1 | H4 | D1 |
|---|---|---|---|
| 2022 | 0.38R | 0.18R | 0.07R |
| 2023 | 0.44R | 0.21R | 0.08R |
| 2024 | 0.24R | 0.12R | 0.045R |
| 2025 | 0.26R | 0.13R | 0.044R |
| 2026 | 0.26R | 0.16R | 0.06R |

For comparison, gold TREND (1 × H1 ATR) costs ≈ 0.04R. **A copy of gold TRIAD on H1 is dead on cost before it starts.**
The stop has to be about 0.5–1 × D1 ATR, which means holds of a few hours to 1–3 days.
This matches the user's earlier BTC preference: 1–3 days, not 15 days.
Weekend: BTC trades 7 days a week, but the CFD has swap every night. The swap must be in the cost model before any
result counts.

## Proposed brains (draft; changes as the user decides)
| brain | idea on BTC | stop / exit (draft) |
|---|---|---|
| **LEVELS-B** | breaks of PD / PW / Monday range / % round levels (1%) + top x% from a model | 0.75 × D1 ATR, exit at end of window (24–48h) |
| **TREND-B** | pullback inside an H4/D1 trend + price-action confirmation (close back above/below, engulfing) | 1 × D1 ATR, TP 2R |
| **SWARM-B** | several candidate families, TOP-K per day, one regression model | fixed stop as % of price, no TP, time exit |

Regime: from the start, a long/short split and a cost÷ATR(20d) alarm, as in gold TRIAD.
In the swing study, shorts were inconsistent, so each side gets its own gate.

## Validation (frozen before results)
- Design 2017–2021 (imputed spread) → test 2022–2025 (real spread) → lockbox 2026, one shot.
- Walk-forward, 12-month window, monthly retrain, 3 seeds.
- Placebo: random side at the same times + times shifted AFTER the signal (OPP-1 lesson).
- A brain passes if: test net R/trade > 0, t ≥ 2, ≥ 3 of 4 test years positive, and it beats the placebo q95.
- The book passes if: ret/DD of the book > best brain alone.

## Decisions
- 2026-12-08 the user chose the **horizon: hours → 1–3 days** (stop on the D1-ATR scale, time exit ≤ 72h).

## Open decisions (the user's)
2. Symbol and account: FxPro BITCOIN on the same Raw account? The current swap long/short (from MT5) is needed.
3. Is the lockbox spent on the full book, or on each brain alone?

## Phase 1 result (2026-12-08): rule screen, no model (scripts/btc_triad_p1.py, reports/btc_triad_p1.md)
10 families × 8 exits. Swap is a placeholder (−30 / −10 %/yr). Cost ≈ 0.06R design / 0.10R test, swap ≈ 0.03R.
- **Breakout / trend families beat placebo in both periods:** S_DAYEXT7 (break of the 7-day high/low) has excess
  +0.45 / +0.40R at s0.5/h72; L_PW +0.43 / +0.26R. But net test R is thin: DAYEXT7 +0.18R (t 1.5), PW +0.04R.
  The placebo itself loses about −0.2R in the test period (cost + swap + no drift).
- **Only 1 of 80 configs passes the screen:** S_DAYEXT7 s0.5/h72/noTP.
- **Fail:** FADE, PD_FAIL (sweep and reclaim), IMPULSE: below placebo. Mean reversion does not work on BTC at this horizon.
- The 72h hold beats 24h almost everywhere, and a TP 2R hurts. BTC winners run.
- Same lesson as gold: the edge = trend / breakout context. Next step = a walk-forward model that ranks all candidates
  (TRIAD style), fed mostly by breakout families.

## Phase 2 registration (written 2026-12-08 BEFORE the run): walk-forward ranking model
- **Candidates:** all 10 Phase 1 families pooled (both sides, one per family per side per UTC day or week, as in P1).
- **Template (fixed):** market at the next M1 open, stop 0.5 × D1 ATR, no TP, exit after 72h. This was the P1 best exit, so it is
  post-hoc. s1.0/h72 is reported as robustness.
- **Label:** net R after spread ×1.5 and swap placeholder, clipped −1.2…6.
- **Model:** 3 LightGBM regressions (seeds 0/1/2), mean prediction (TREND recipe). Retrained monthly. Training rows =
  candidates whose exit is before the month start (purged). **Primary window = previous 24 months**; 12 months and
  expanding are info only.
- **Features (causal at the H1 close, signed by side):** family, side, distance to PDH/PDL/PWH/PWL/7-day high/low and the
  24h range position in ATR units, returns over 1/4/24/72h/7d/30d in ATR, close vs D1 EMA20/50 and slopes, ATR/price,
  ATR5/ATR20, H1 body and range in ATR, spread/ATR, hour, weekday.
- **Pick rule:** threshold = the score quantile giving **1 trade/day** on average over the previous 3 months of OOS scores.
- **OOS:** predictions from 2019-01 (first 24 months of training); design OOS 2019–21, test 2022–25.
- **Gates (test 2022–25, primary):** R/trade > 0, trade t ≥ 2, ≥ 3/4 years positive, total R > the q95 of 500 random-pick
  placebos (same number of picks per month from the same candidate pool), and R/trade > S_DAYEXT7 alone (the P1 best rule).
  All 5 → PASS (probation candidate, lockbox still untouched). Otherwise FAIL.

## Phase 2 result (2026-12-08): registered verdict **FAIL** (scripts/btc_triad_p2.py, reports/btc_triad_p2.md)
Primary s0.5/W24, ≈ 1 pick/day: design 2019–21 **+0.41R** (t 5.5, +480R) → test 2022–25 **−0.067R** (t −1.3, −100R,
maxDD −231R). All 5 gates fail. W12 −0.08, expanding +0.009 (≈ 0), s1.0 −0.07 (t −2.3).
- The model learned the 2019–21 bull regime (top gain = ema_gap, ret30d, vol). Test shorts −0.29R vs longs +0.13R.
- The model is worse than S_DAYEXT7 alone (+0.18R): it picks L_PD / PD_FAIL / IMPULSE, which lose.
- Years (primary): 2022 −0.46, 2023 −0.06, 2024 +0.36, 2025 −0.17.
Lesson: on BTC, the pooled ML ranker does not add anything on top of the simple breakout. Do not adopt the model.

## Phase 3 registration (written 2026-12-08 BEFORE the run): BREAKOUT-B, a rule brain with no model
The user chose "breakout brain only". **Honesty note:** P1/P2 have already looked at 2022–25, so no clean test period is
left inside 2017–25. Here we only choose ONE frozen version by a rule written in advance. The real judge = the 2026 lockbox,
one shot, only after the real swap is known and the user says yes.
- **Entries (H1 close, UTC, first per side per day):** D7 = close beyond the high/low of the last 7 days; PW = close beyond
  the previous week's high/low; D7+PW = both, one entry per side per day.
- **Side gate:** none | ema50 (long only if D1 close > EMA50, short only if below) | ema2050 (EMA20 > EMA50 for long, < for short).
- **Exit:** stop 0.5 or 1.0 × D1 ATR, no TP, exit after 72h. **Cap:** at most 3 open positions per side (causal).
- Grid = 3 × 3 × 2 = 18 variants. Costs: spread ×1.5 + swap placeholder (−30/−10 %/yr); swap ×2 is a stress test.
- **Placebo:** random H1 times, same year and same side mix, 300 reps, same exit (uncapped) → q95 of R/trade.
- **Selection (fixed):** eligible = R/trade > placebo q95 over 2017–25 AND ≥ 7 of 9 years positive (2017–25, capped book)
  AND long R/trade > 0 AND short R/trade > 0 (both sides are allowed in every variant).
  Among the eligible, the one with the highest totR ÷ |maxDD| (capped book). On a tie, the simpler one (fewer entries, no gate).
  If none is eligible → BREAKOUT-B FAIL and the BTC track stops.

## Phase 3 result (2026-12-08): BREAKOUT-B frozen by the registered rule (scripts/btc_triad_p3.py, reports/btc_triad_p3.md)
**Chosen: D7+PW / ema50 / stop 0.5 × D1 ATR / 72h / no TP / cap 3 per side.** 15 of 18 variants were eligible.
2017–25: 589 trades (≈ 65/yr, 209 short), **+0.34R/trade** (t 3.1), +200R, maxDD −25R, ret/DD 7.95, Sharpe 1.04,
7/9 years positive. Long +0.45R, short +0.14R. Placebo q95 +0.11R (mean −0.02). Swap ×2 → +0.29R.
Runner-up D7/ema50/s0.5 is almost the same (ret/DD 7.74): PW adds little.
**Warnings:** 2017 alone = +57R (29% of the total). 2021 −3R and **2025 −14R** are negative in every variant
(2025 = chop/regime). These years were all already seen, so this is NOT validation.
**FROZEN for the lockbox.** The 2026 one shot needs: (1) the real FxPro BITCOIN swap, (2) the user's yes.
Lockbox gate (registered now): R/trade > 0 AND beats the 2026 placebo q95 (random times, same side mix). Short 2026 period
(≈ 50–60 trades) → t is not required; the result is for go/no-go to a demo forward test.

## Phase 4 registration (written 2026-12-08 BEFORE the run): a second brain, invented ideas
The user asked: "why don't we find something else, additional?" Goal = a brain that earns DIFFERENTLY from BREAKOUT-B.
All 10 ideas are INVENTED (from general knowledge of BTC market structure), and none of them was tested in P1–P3.
Decisions at H1 closes (UTC).
| id | name | rule (side) |
|---|---|---|
| I1 | WEEKEND-FADE | Sun 23h close: weekend move (vs Fri 21h close) > 0.5 D1 ATR → opposite side |
| I2 | WEEKEND-FOLLOW | the same trigger, same side as the move |
| I3 | US-OPEN-FOLLOW | NY 09:00–10:00 hour (Mon–Fri), body > 0.25 ATR → same side |
| I4 | ASIA-UNDO | 12h UTC close: move since 00h UTC > 0.5 ATR → opposite side |
| I5 | BIGDAY-CLOSE | previous UTC day range > 1.8 ATR, close in top/bottom 20% → same side, entry 00h |
| I6 | BOX-WAKE | 72h range < 0.8 ATR, first H1 close outside that box → same side (once per day) |
| I7 | STREAK-FADE | 5 daily closes in a row the same way → opposite side at 00h |
| I8 | TURN-OF-MONTH | last day of the month 23h → long |
| I9 | EXPIRY-UNWIND | last Friday of the month 16h UTC: move since Monday 00h > 0.5 ATR → opposite side |
| I10 | THIN-SPIKE-FADE | H1 candle > 0.4 ATR at 20–23h UTC or on the weekend → opposite side (once per day) |
Exits (2 per idea, 20 cells): E1 = stop 0.5 × D1 ATR, 72h; E2 = stop 1.0 × D1 ATR, 24h. No TP. Same costs and swap placeholder.
**Gates per cell (all must hold):** design 2017–21 R > 0 and > placebo q90; test 2022–25 R > 0 and > placebo q95;
≥ 3/4 test years positive; correlation of daily R with BREAKOUT-B < 0.3. Placebo = random H1 times, same year and same
side mix, 300 reps. A cell that passes → probation candidate for a 2-brain book (judged then on book ret/DD).

## Phase 4 result (2026-12-08): **0 of 20 cells PASS** (scripts/btc_triad_p4.py, reports/btc_triad_p4.md)
- Fades / reversion (I1, I4, I7, I10) lose in the test (−0.06 to −0.41R), as in P1.
- Calendar ideas (I8 turn of month, I9 expiry) are positive in design but not in the test.
- Closest miss: I2 WEEKEND-FOLLOW. Test +0.20 / +0.18R, 3/4 years, corr ≈ 0.05–0.08 with BREAKOUT-B, but design ≈ 0 /
  negative and below the placebo. Watch list only.
- I3 US-OPEN-FOLLOW test +0.14 / +0.06R, but only 2/4 years and below the design placebo.
Conclusion: from price alone, BTC has only one real edge at this horizon = trend/breakout (BREAKOUT-B).
A cost of ≈ 0.1R per trade kills the thin ideas.

## BREAKOUT-B under the user's operational criteria (2026-12-08, info)
win 30.9%, PF 1.49 (avg win +3.3R / loss −1.0R), positive months 53% (102 months), top 10 trades = 63% of the total R.
By year: PF 0.76 (2025) … 2.37. → a lumpy "few big winners" curve, the opposite of what the user wants operationally.
