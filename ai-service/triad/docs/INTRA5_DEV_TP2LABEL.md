# INTRA-5 DEV 1 — TP2-LABEL: train the model on the exit it actually trades (pre-registered 2026-11-28, before any result)

Research only. The live stack (src/tsr/intra5.py, run_intra5.py, run_live.py, intra5_train_live.py, models/*, mql5/*) is not touched.

## Why
The live C+D model is a regression on net R of the NO-TARGET template (clipped [−1.2, 4]), but the demo trades the same picks
with a 2R take-profit. The model is rewarded for trades whose value is the tail beyond +2R, which TP2 cuts off. A model trained on
the TP2 outcome should rank minutes by what the live book actually earns.

## Fixed parts (identical to live C+D)
Candidates, both-side rows and features = data/processed/intra5_rows.parquet (intra5.FEAT). Market entry at the next M1 open, stop
1 × H1 ATR fixed at entry, exit at 16:55 NY or 5 min before the next USD high-impact release. FxPro Raw costs. 3-seed LightGBM
regression (pipeline PARAMS, random_state 0/1/2), mean prediction; monthly, trailing 12 months; threshold for month M = the score
quantile giving 5 rows/trading day over the previous 3 months' OOS scores; one side per entry minute (higher score), no cap.
Evaluation from 2017-04. Every book is EVALUATED with the TP2 exit (the live template).

## Variants
| id   | label | training rows |
|------|-------|---------------|
| REF  | live scores data/processed/intra5_scores_regens.npy (no-target label) | as built (entry month in the 12 months before M) |
| CTRL | no-target net R, clip [−1.2, 4] | entry in the 12 months before M AND exit before the first minute of M (UTC) |
| TP2L | **TP2 net R** (same template with a 2R target), clip [−1.2, 4] | same purge as CTRL |

TP2 R per row is simulated once with tsr.backtest.simulate (tp_r = 2, same orders as the build). Sanity check: TP2 R on the REF
book must reproduce reports/intra5_stop_check.md S1.0/TP2 (2024-26 +0.134). CTRL isolates the label effect from the purge.

## Windows
2017-04 → 2023-12, 2024-01 → end, 2025-01 → end (end = 2026-11-26).

## Metrics
R per trade, t, trades/day, total R, daily Sharpe (√252, all trading days, 0 on no-trade days), max DD on daily equity (R),
ret ÷ DD, worst day; R by year; daily corr with REF. Placebos on the TP2L book, 20 seeds each: P-SIDE (same minutes, random side)
and P-PICK (random rows of the same month's pool, same count).

## Gate — TP2L becomes a candidate (user decision; nothing changes in the demo) only if ALL hold
1. Daily Sharpe > REF in 2024→end AND 2025→end;
2. ret ÷ DD ≥ REF in 2024→end AND 2025→end;
3. 2017–23 R per trade ≥ REF − 0.01;
4. R per trade above the q95 of both placebos in 2024→end and 2025→end, and t ≥ 2 in 2025→end.
REF reference (reports/intra5_stop_check.md): 2024-26 +0.134R, ret/DD 6.22, Sharpe 1.49; 2025-26 +0.176, 7.17, 1.98; 2017-23 −0.059.
One run. If CTRL differs materially from REF, that is reported (purge effect) but the gate is still against REF.
