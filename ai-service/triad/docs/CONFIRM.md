# CONFIRM — price-action confirmation lab (pre-registered 2026-11-27, before any result)

User: our rules feel like "only filtering" — test explicit confirmations (candles, closes, retests) as an ENTRY step.
The frozen live stack is not touched; everything here is research files (scripts/confirm_*.py, reports/confirm*.md).

## Candidate sets (same INTRA-5 rows, data/processed/intra5_rows.parquet; signal = close of the candidate's M1 bar)
- **A = INTRA-5 C+D picks** (the model's side), 2017-04 → 2026-11.
- **B = raw trigger side** (every PULLBACK / LEVEL candidate on its trigger's side, no model), same period.

## Confirmations (M5 bars that START after the signal; window = 6 M5 bars = 30 min; else no trade). Mirror for shorts.
| id | confirmation | entry |
|----|--------------|-------|
| C1 ENGULF | M5 bar closing with the trade whose body engulfs the previous (opposite-colour) M5 body | market, next M1 open |
| C2 PIN | M5 rejection bar: wick against the trade ≥ 50% of range and ≥ 2× body, close in the outer third with the trade | market |
| C3 FOLLOW | first M5 close ≥ 0.25 × H1 ATR beyond the signal close, with the trade | market |
| C4 RETEST | price trades back to the signal close, then an M5 bar closes beyond it with the trade | market |
| C5 BREAKCONF | the first M5 bar after the signal is the confirmation candle; buy-stop at its high (sell-stop at its low) for the rest of the window | stop order |
| C6 INSIDE | an inside M5 bar inside the window, then a stop order at its high / low until the window ends | stop order |
| C7 MOMO3 | three consecutive M5 bars closing with the trade | market |

## Template (same as INTRA-5)
- MAIN: stop = 1 × H1 ATR at the original signal, measured from the actual entry. No target, exit at 16:55 NY / 5 min before
  USD high-impact news. TP 2R is reported too.
- SECONDARY ("structural" stop, user's example): C1 / C2 / C5 / C6 use the confirmation candle's far extreme ∓ 0.1 × H1 ATR,
  with the distance clamped to [0.3, 1.5] × H1 ATR.
- FxPro Raw, honest R.

## Comparisons (per set, confirmation and period 2017-23 / 2024-26)
1. **IMMEDIATE**: every candidate of the set entered at once (today's way).
2. **CONFIRMED**: only candidates that confirm, entered at the confirmation.
3. **SAME-IMMEDIATE**: the same confirmed candidates entered at once. CONFIRMED − SAME-IMMEDIATE = the timing effect;
   SAME-IMMEDIATE − IMMEDIATE = the selection effect.
4. **DELAY placebo**: every candidate entered at market after a random delay drawn from that confirmation's own delays.

## Gates
- Set A ("improves INTRA-5"): in BOTH periods CONFIRMED avg R > IMMEDIATE avg R and > DELAY + 0.02; and 2024-26 total R
  ≥ 90% of IMMEDIATE's (otherwise it is only a filter that throws trades away).
- Set B ("creates an edge"): 2024-26 CONFIRMED avg R > 0 with t ≥ 2, > DELAY + 0.02, and 2017-23 ≥ −0.03.
- Seven confirmations × two sets at once: a small-margin pass is a candidate, not a certainty.

## Phase 2 (after phase 1)
Candle-shape features (body ÷ range, upper / lower wick ÷ range, engulfing, pin, inside / outside bar, consecutive bars with
the trade) on M5, M15 and H1 added to the INTRA-5 C+D model; same walk-forward. Gate: 2024-26 and 2017-23 R per trade both
higher than C+D without them, and 2024-26 Sharpe higher.
