# Nasdaq 100 from scratch — research design (draft for user approval, 2026-11-26)

Why a new path: NQ v1.1 was gold's v1.2 copied onto Nasdaq (gold levels, gold label, gold exits). It looked good in
2019–25 (+0.15 to +0.25R) and failed a small 2026 test (31 trades, −0.07R). Hints from that work: Nasdaq prefers tight
stops with a fixed target (moves revert more), cash-session levels beat gold's Asia range (+24–32%), and the edge sat in
confluence picks. This path designs for Nasdaq first instead of copying gold.

## 0. Data, splits and the holdout problem (fixed BEFORE any new look)
- Instrument: FxPro `#USNDAQ100` M1, 2016-03 → today (~23 h/day, cash session 09:30–16:00 NY drives it).
- **Every NQ year has already been seen** through the level-break work. A new design can still be judged honestly if:
  - **DESIGN years:** 2016-03 → 2021-12 only. All description, idea selection and tuning happen here.
  - **CHECK years:** 2022-01 → 2025-12, looked at only for designs frozen on the design years (one look per frozen design,
    every look counted).
  - **2026 NQ:** already used twice; shown only as information, never as a gate.
  - **Independent market:** FxPro `#USSPX500` (S&P 500) M1 2016 → 2026, never used for any trade research (only as a
    feature driver). A frozen NQ design must also work on S&P 500 with NO re-tuning → this is the main holdout.
  - **Forward:** after a PASS, demo/observation in the live service.
- Costs: NQ spread ×1.5 as before (re-checked by year and by hour, cash vs overnight); S&P 500 the same way.
- US cash calendar: holidays and half days (13:00 close) handled; DST via New York time.

## 1. N1 — how Nasdaq actually moves (description only, design years)
No trading, no gates. Answers decide what kind of strategy to build.
- Where the movement is: share of the day's range and of directional move by NY hour; overnight vs cash; first 30/60 min,
  lunch, last hour (15:00–16:00).
- Trend or reversion, by session and horizon: variance ratio and return autocorrelation for 5/15/30/60 min; continuation
  after the first hour's direction; how often the day closes near its high/low (trend days) vs mid-range.
- The opening: gap size distribution, gap fill rates by size, opening-range (5/15/30 min) break follow-through vs failure.
- Levels: reaction at previous cash high/low/close, overnight high/low, round numbers, VWAP — touch → continue or reject.
- Regime: how all of this changes with volatility (VIX-like proxy: NQ's own D1 ATR percentile) and by year.
Output: reports/nq_n1_microstructure.md + a short list of what Nasdaq does that a strategy could use.

## 2. N2 — Nasdaq-native candidate events (design years)
Built only from what N1 shows, both directions where N1 says reversion: e.g. opening-range break AND failed break,
gap-and-go AND gap fill, overnight high/low break and rejection, previous cash H/L/C, VWAP re-tests, last-hour drive.
Each event family: raw direction screen (+1 before −1 ATR, net of cost), placebo minutes, count per year.
Gate to continue (per family): raw or simple-rule edge with t ≥ 2 on design years, ≥ 300 events/year (enough for a model).

## 3. N3 — model as a teacher, then rules (design years walk-forward 2019–2021, training from 2016)
- One model per surviving family (v1.2 method), exits chosen for Nasdaq (tight stop + target vs runner, tested on design years).
- Explain it (SHAP, distilled tree, error profile) → 3–5 explicit rules.
- Compare model picks vs rules vs placebo (random entries with the same filter — the channel lesson).
- Freeze: one spec per family (rules version preferred if within ~70% of the model's edge).

## 4. N4 — the verdict (one look each)
1. NQ CHECK years 2022–2025: PASS = avg net R ≥ +0.05, t ≥ 2, ≥ 100 trades, max DD within 1.5× the design-years DD.
2. S&P 500, same frozen spec, no re-tuning, 2016–2026: PASS = avg net R > 0 with t ≥ 1.5.
3. Both pass → observation in the live service; the user decides real money after forward trades.
- Every test counted; families that fail N2 or N3 do not reach N4.

## What is NOT carried over from gold
gold's level set, gold's label (wide stop, no TP), gold's news exit (re-tested for Nasdaq), gold's percentile thresholds.
What is carried over: walk-forward discipline, costs, the model-as-teacher → rules workflow, placebos, seed checks.
