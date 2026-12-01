# SMC-CD: SMC events as candidates in the C+D machine (pre-registered 2026-11-28, before any result)

## Why
The user's SMC test was judged by detection accuracy, not by trading. Our corrected tests found every SMC definition ≈ random:
- reports/smc_definitions.md;
- ICT full sequence;
- Silver Bullet;
- engine E2;
- sweep map.

The one angle not yet tried is the machine that made INTRA-5 work:
- each event is a candidate, with BOTH sides as rows;
- a LightGBM regression on net R, retrained every month on the trailing 12 months;
- the model picks the side and the context.

Prior odds are low: every reversal-type candidate set (INTRA-REV, FB1, E2) taught the model trend context, which correlates with INTRA-5 / v1.2.

## Candidates (`tsr.smc`; the decision is at the close of the TF candle; trading window as INTRA-5: 30 min after the 18:00 NY open → 10 min before the day end)
The best definitions from reports/smc_definitions.md, fixed:

| code | family | definition | trigger side |
|------|--------|------------|--------------|
| 0 | SWEEP | M5, n = 2: `sweep_events`, same-bar reclaim, penetration 0.1–1 ATR(M5) | against the sweep |
| 1 | SWEEP_EQ | M15, n = 2: the same, equal highs/lows only (`equal_tol` 0.15) | against the sweep |
| 2 | BOS_DISP | M15, n = 5: `structure_events` mode wick, displacement ≥ 1 ATR(M15), BOS rows | break direction |
| 3 | CHOCH | M5, n = 3: `structure_events` mode close, CHoCH rows | the new direction |

## Features
- INTRA-5 context `tsr.intra5.CTX`;
- `family`, `with_trigger`, `side`;
- penetration in TF ATR (0 for non-sweeps);
- side-signed (close − event level) ÷ H1 ATR;
- swing age in TF bars;
- TF ATR ÷ H1 ATR.

## Trade template (= INTRA-5 C+D live template)
- **Entry:** market at the next M1 open.
- **Stop:** 1 × H1 ATR.
- **Target:** TP 2R.
- **Exit:** 16:55 NY, or 5 min before the next USD high-impact release.
- **Costs:** GOLD_FXPRO_RAW. R = net ÷ the stop fixed at entry.

## Model and book (C+D, unchanged)
- **Model:** 3 LightGBM regressions (PARAMS, seeds 0/1/2) on R clipped to [−1.2, 4], mean prediction.
- **Training:** monthly, on the 12 months before the test month. Only training rows that EXITED before the test month are used.
  A month is skipped if fewer than 2,000 rows remain.
- **Threshold:** the score quantile selecting 5 rows per trading day over the previous 3 months' out-of-sample scores.
- **Book:** one side per entry minute, no cap.

## Placebos (20 seeds)
- **P-SIDE:** the same minutes, each with a random side.
- **P-PICK:** the same number of random rows from the same month.

## Gates (each over 2024-01 → end AND 2025-01 → end unless stated)
**Standalone "does SMC have an edge":**
- G1: net R > 0 with t ≥ 2.
- G2: above the q95 of both placebos.
- G3: 2017–23 ≥ −0.03R (once).

**Partner (same as QUIET-FADE):**
- G4: daily correlation with INTRA-5 `intra5_cd_tp2_R` ≤ 0, and with v1.2 ≤ 0.10 (to 2026-11-05).
- G5: the portfolio v1.2 × 1 + INTRA-5 × 0.5 + SMC-CD × 0.5 has a higher ret/DD than v1.2 + INTRA-5 × 0.5 (to 2026-11-05).

**Verdicts:**
- "SMC edge" = G1–G3.
- "Partner" = G1–G5.

**Reported:**
- R by year;
- R by family;
- the with-trigger share;
- daily Sharpe and max DD.

One run, no tuning after it. The live stack is not touched. Files: scripts/smc_cd_build.py, scripts/smc_cd_model.py, reports/smc_cd.md.
