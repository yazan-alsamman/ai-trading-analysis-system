# INTRA-5 DEV 2 — COST-GATE: skip a pick when its ex-ante cost is too large a share of its stop (pre-registered 2026-11-28, before any R result)

Research only; the live stack is not touched.

## Why
reports/regime_fingerprint.md: the regime variable that matters is cost ÷ H1 ATR (0.156 in 2016-23 → 0.024 now). If INTRA-5's
2017-23 loss is mostly a cost wall, a rule that is known at entry (not past performance, unlike the failed ON/OFF switch) would
protect the book if that regime returns, and would barely act in 2024-26.

## Disclosed before the run
Only the COST distribution of the REF picks was looked at (no R): median cost_R by year 2017 0.23, 2018 0.20, 2019 0.17,
2020-23 0.09–0.10, 2024 0.047, 2025 0.033, 2026 0.017. Share of picks above 0.06R: 2017-19 100%, 2020-23 73–93%, 2024 17%,
2025-26 1%. → The gate is close to an era switch; the test therefore asks whether, INSIDE 2017-23, the cheap picks beat the
expensive ones by more than a random skip would.

## Rule
cost_R = (2 × commission/oz + effective spread at the signal bar + 2 × market slippage) ÷ stop (1 × H1 ATR at entry), FxPro Raw.
Main gate **G06: skip the pick if cost_R > 0.06** (≈ one third of the live 2025-26 edge per trade). Applied to the live REF book
(intra5_scores_regens.npy, 5/day threshold, one side per minute, no cap), evaluated with the TP2 exit (data/processed/intra5_dev_tp2_r.npy,
reproduces the live REF numbers). Threshold and selection unchanged (the skipped picks simply are not traded).
Sensitivity (reported, not gated): 0.04, 0.08, 0.10.

## Placebos (20 seeds)
- **P-SKIP**: skip the same NUMBER of picks per month at random (the main one for this test);
- P-SIDE / P-PICK on the kept G06 book (2024→end, 2025→end).

## Gate — G06 is a candidate (user decision) only if ALL hold
1. 2024→end and 2025→end: ret ÷ DD ≥ 0.95 × REF and Sharpe ≥ REF − 0.05 (the gate must not hurt the current regime);
2. 2017-23: kept-pick R per trade > the q95 of P-SKIP kept R, AND kept − skipped R ≥ 0.05 with Welch t ≥ 2;
3. 2017-23 total R and max DD both better than REF;
4. kept G06 book beats both P-SIDE and P-PICK q95 in 2024→end and 2025→end.
Reported: R by cost bucket inside 2017-23 and 2024-26, R by year, kept share by year, and the gross (pre-cost) R of REF 2017-23.
REF (TP2): 2017-23 −0.059 (−624R, DD −706R); 2024→end +0.134, ret/DD 6.22, Sharpe 1.49; 2025→end +0.176, 7.17, 1.98.
