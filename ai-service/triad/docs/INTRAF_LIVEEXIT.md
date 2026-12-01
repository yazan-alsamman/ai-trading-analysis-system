# INTRA-F LIVE-EXIT — closing an open trade when the evidence says the move is over (registered 2026-11-29, before any result)
User question: while a trade runs in profit, can we tell that the best price is behind us and close it, instead of letting
it fall to the stop? (Autopsy: 82% of losers are full stops; 17–22% of losers were ≥ +1R first.)
**Trades:** the arm F picks (design 2025-04 → 12: intra_fx_armf_books; test 2026-01 → 11-05: intra_fx_step3_books), $15 stop,
16:55 NY / news hard exit. A method only adds an EARLY exit: at a decision bar, exit at the NEXT M1 open (market, FxPro Raw).
**Three methods (3 looks → a pass needs a clear margin):**
1. **FLIP:** exit at the first M1 bar after entry where INTRA-F itself has an OPPOSITE-side row with a score ≥ that month's TOP-7
   threshold (arm F pool scores, same models).
2. **EXIT-MODEL (regression):** at each closed M5 bar with unrealised ≥ +0.5R, predict REMAINING R = R(hold to the normal exit)
   − R(exit at the next open). Exit when the prediction < −0.10R.
3. **GIVEBACK (classifier):** same states; y = 1 if price returns to the entry price before making a new high of MFE + 0.5R
   (0 if the extension comes first or neither happens before the normal exit). Exit when P(y = 1) ≥ 0.65.
**State features (2, 3):** unrealised R, MFE so far, give-back from MFE, minutes held, minutes to the forced exit, 5/15/60-min
momentum in the trade's direction ÷ H1 ATR, new day extreme in the trade's direction (0/1), H1 ATR now ÷ at entry, NY hour,
old-strategy moments same / opposite side in the last 30 min (arm F's 37 families, totals).
**Training (2, 3):** virtual trades = every allowed INTRA-F candidate row (both sides; skip / news rules) with the $15
no-target template; ≤ 6 states per trade sampled (seed 0); LightGBM (pipeline PARAMS, seed 0), monthly on the previous 12
months, trades exited before the month; scored 2025-01 → (test: 2026-11).
**PASS (design 2025-04 → 12):** portfolio (book × 0.25 + INTRA-5 × 0.5 + v1.2) Sharpe ≥ BASE + 0.05 AND ret/DD > BASE.
**Passers only:** ONE 2026 run (2026-01 → 11-05), same rule. Files: scripts/intraf_liveexit.py → reports/intraf_liveexit_<window>.md.

## Design result (2026-11-29) — reports/intraf_liveexit_design_models.md, reports/intraf_liveexit_design_flip.md → ALL 3 FAIL, no 2026 run
| 2025-04 → 12 | R | win % | full stops % | portfolio Sharpe | portfolio ret/DD | closed early |
|---|---|---|---|---|---|---|
| BASE (hold) | 0.379 | 46.5 | 42.4 | 3.531 | 9.55 | — |
| FLIP | 0.343 | 45.5 | 36.8 | 3.438 | 9.22 | 291 / 2,756 |
| EXIT-MODEL | 0.074 | 63.0 | 29.0 | 2.882 | 5.24 | 1,554 |
| GIVEBACK | 0.103 | 61.5 | 29.4 | 3.056 | 5.94 | 1,253 |
- GIVEBACK DOES separate the states (mean p 0.47 when the price really returned to entry vs 0.19 when it did not), and both
  models cut full stops from 42% to 29% and lift the win rate to 62–63% — but R falls by 70–80%: the exits also cut the runners.
  EXIT-MODEL's prediction of the remaining R has no skill (corr −0.08 on test states).
- Note: the panel's own hold path differs from the stored F15 labels by up to 0.09R on some trades (exit-bar detail);
  the picks' BASE R is the stored label (checked); this cannot explain a −0.3R gap.
- Conclusion: in-trade exit timing is closed for INTRA-F — the information about give-backs is real, but every way of acting on
  it costs more of the right tail than it saves (same as targets, M8, trailing, TP-HEADS by a hair).
