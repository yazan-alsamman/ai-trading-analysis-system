# INTRA-5 C+D trade management round (pre-registered 2026-11-27, before any result)

Entries are FIXED: the C+D selected trades 2017-04 → 2026-11 (scripts/intra5_cd.py; one side per minute, no cap). Only the
management after entry changes. Stop D = 1 × H1 ATR at entry. Every variant keeps the hard exits (16:55 NY or 5 min before a
USD high-impact release). FxPro Raw costs, honest R = net P&L ÷ D (fixed at entry). Simulated on M1 bars; management
decisions at bar close (M1, or M5 for M8).

| id    | management |
|-------|------------|
| M0    | base: no target (current INTRA-5) |
| TP1   | target +1 D |
| TP2   | target +2 D |
| TP3   | target +3 D |
| P1    | close 50% at +1 D, the rest runs (no target) |
| P1BE  | close 50% at +1 D, stop of the rest to entry + 0.02 D |
| BE1   | stop to entry + 0.02 D once the trade has been +1 D in favour |
| TRAIL | ATR trail: once +1 D in favour, stop trails 1 × H1 ATR behind the best price |
| M8    | the user's AI-service rule (GOLD_EA_OVERVIEW.md): after +1 D in favour (checked on closed M5 bars), stop to entry + cost; then trail to the last confirmed M5 swing (2 bars each side) ∓ 0.1 × ATR(14, M5) whenever that is better and price is beyond it |

## Gate (a variant replaces M0 only if ALL hold)
1. Daily Sharpe higher than M0 in BOTH 2017-23 and 2024-26;
2. 2024-26 return ÷ max DD ≥ M0's;
3. 2024-26 R per trade ≥ M0's − 0.02.
Nine variants at once → a small-margin pass is a probation candidate only.
