# Parked ideas: tested, not adopted, kept for later (user, 2026-11-27)

Each entry: what it is, the evidence, why it is parked, and what to do if we come back to it.

## 1. Candle-shape features for an INTRA-5 v2
- **What:** 27 candle features added to the INTRA-5 C+D model: body, wicks, engulf, pin, inside/outside, run with the trade, range ÷ ATR, on M5 / M15 / H1.
  Code: scripts/confirm_phase2.py; scores in data/processed/confirm_p2_scores_s{0,1,2}.npy.
- **Evidence:** reports/confirm_phase2.md.
  - 2024-26: R +0.195 → +0.231; Sharpe 1.48 → 1.76; ret ÷ DD 5.63 → 6.54; total R 954 → 1,127.
  - 2025-26: Sharpe 2.05 → 2.36.
  - 2017-23: −0.012 → −0.040, so the pre-registered gate FAILED.
  - The most useful features were H1 range ÷ ATR and the H1 wick with the trade.
- **Why parked:** INTRA-5 is frozen (user), and the gain shows only in the current regime.
- **If revived:** check the MT5 tester first (export through scripts/intra5_export_mt5.py --scores). Then do a forward demo next to the live version. Never replace the live version without the user.

## 2. SWING-D, the 1–3 day gold book
- **Evidence:** reports/swing_d.md.
  - 2024→end: +0.228R per trade (t 6.8), and it beats both placebos.
  - The edge is concentrated in 2025 (+0.56). 2026 is −0.03.
  - It is 70–76% long.
  - Correlation is +0.10 with INTRA-5 and +0.10 with v1.2, so the pre-registered gate failed by a hair.
  - Adding it improves the portfolio's return ÷ DD from 7.1 to 8.1.
- **Why parked:** 2026 is flat and the book is long-biased.
- **If revived:** paper observation only. Revisit after 3 months of new data.

## 3. INTRA-5 with a 2R target vs no target
- Covered in reports/intra5_mgmt.md and the MT5 tests in RESEARCH_LOG.
- 2R is the live choice.
- No target gives more return and holds up better if the regime changes. Switch back if the market stops trending.

## 4. Confirmation entries (lesson, not a candidate)
- Waiting for a confirmation costs the move it waits for. Details in reports/confirm.md.
- Structural stops from the confirmation candle win in 2024-26 but lose heavily in 2017-23. Don't reuse them without a new reason.
