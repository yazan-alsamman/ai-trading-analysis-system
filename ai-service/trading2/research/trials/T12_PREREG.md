# Pre-registration, trial 12: the compound engine on the HOLDOUT (written 2026-12-08, before the HOLDOUT is opened)

- **Status:** frozen by its sha256 in `T12_PREREG.sha256`.
- **Opening:** the HOLDOUT is opened only after the user's explicit OK in chat.
- **Trial budget:** this is trial 12 of 15.

## The engine (exactly as built in `research/engine/`, plan `BUILD_PLAN.md` v1.2)
- **P1 = LEVELS** (trial 11 arm Y_C):
  - v1.2 candidates and features; LGBMClassifier on win/loss.
  - Yearly expanding retrain: the 2026 model is trained on everything before 2026-01-01.
  - Weights 1R (top 5%) / 2R (top 2%) from the 95th / 98th percentiles of the previous 12 months' out-of-sample scores.
  - SL 1.5 × H1 ATR, no TP, exit at 16:55 NY or 5 min before USD high news; max 3 open.
- **P2 = intraday families:**
  - PULLBACK, DAYEXT, COMPRESS, IMPULSE, PREVBAR, REJECT, STRETCH. Per-family LGBMRegressor on the net 4-h R (clipped −1.5..4), monthly, previous 12 months, 3 seeds.
  - Picks: the best family per minute and the best side.
  - Per-session thresholds (ASIA / LONDON / NY, about 5 per day in total, previous 3 months).
  - 0.5R per trade.
  - **Per-session caps:** 3 open and 4 per side per day, inside each session.
  - **Live kill:** off when the paper book's last 60 trading days sum < 0; back on when its last 20 days sum > 0. The state is carried over from history.
  - Exit E1: no TP, to 16:55 NY or 5 min before USD high news. SL 1 × H1 ATR.
- **No meta-model, no market switch, no agreement sizing, no extra rules.** Idea 1 (no P2 against an open P1) was checked and not adopted (`engine/idea1_result.txt`).
- **Models are walk-forward inside the HOLDOUT:**
  - A month's P2 model trains only on rows whose 4-h exit is before that month.
  - Thresholds use only earlier months.
  - Nothing is re-tuned.
- **Costs:** GOLD_FXPRO_RAW, with cost ×2 for info.

## Period
- **HOLDOUT:** trading days 2026-07-01 .. 2026-11-05 (about 4 months).
- **History** before 2026-07-01 is used only for training, thresholds and the kill state.

## Gates (all must pass)
- **H1:** the engine's mean net R per trade > 0.
- **H2:** the engine's total R > the total R of P1 (LEVELS) alone on the same HOLDOUT days.
- **H3:** the engine's max drawdown (in R, on daily pnl) is less than 2 × the max drawdown of P1 alone.
  - If P1 alone has a drawdown smaller than 5R, the bound is 10R.

## Decision fixed now
- **PASS** → the engine for forward demo is P1 + P2.
- **FAIL of H2 or H3 with H1 passing** → the engine for forward demo is P1 (LEVELS) alone. P2 is kept only as a paper book.
- **FAIL of H1** → P1 alone also goes to forward demo only if P1's own HOLDOUT mean R > 0. Otherwise no engine goes to demo before a new discussion.
- **The forward demo is the real test in every case.** About 4 months is a direction check: the standard error of mean R on about 300 trades is about ±0.07R.

## Reported, information only (no decision uses these)
- **Per engine and per period:** trades/day, win rate, mean R, total R, Sharpe, max DD, positive weeks and months, P2 session split, kill days off, and cost ×2.
- **Engine without the kill.**
- **P2 alone.**
- **Variants recorded as info:**
  - **INFO-A:** stage-3 meta-model picks (E1).
  - **INFO-B:** the base picks with the E5 exit (max 4 h).
  - **INFO-C:** meta-model picks with E5.
  - These were better in 2019–23 and worse in 2024–26; the HOLDOUT shows which held up.
- **Gold's return over the HOLDOUT,** to read P2 against the market direction.
