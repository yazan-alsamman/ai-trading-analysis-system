# TRIAD v2 (GOLD APEX v5.06 Core) — Phase 2 Frozen Proof-of-Edge Protocol

- **Protocol Date (Frozen BEFORE Execution)**: 2026-12-29
- **System Under Audit**: **TRIAD v2** (`GOLD_APEX_v5_06_LIVE_EA.mq5`, 17 active orthogonal gold pillars: 12 LightGBM AI-filtered pillars + 5 zero-ML structural rule pillars).
- **Historical Baselines Retained as Trials**: **TRIAD v1** (`T_LEVELS`, `T_TREND`, `T_SWARM`) and **BOOK v1.1** (`MODEL`, `$50`, `ZONES`, `LEVELS`, `COMP`, plus combined `BookV11 = Book5 + TRIAD v1`).
- **Dataset**: Strictly causal FxPro M1 GOLD (`XAUUSD`) + 7 live cross-assets (`XAGUSD`, `EURUSD`, `USDJPY`, `USDCAD`, `USDCHF`, `AUDUSD`, `GBPUSD`) + MT5 Economic Calendar (`2020-01-01` -> `2026-12-29`).
- **Zero-Leakage Split**:
  - **Walk-Forward Development (DEV)**: `2020-01-01` -> `2025-12-31` (expanding annual walk-forward; every year `Y` scored strictly by models trained on `<= Y-1` with zero peeking).
  - **Blind Out-of-Sample (OOS)**: `2026-01-01` -> `2026-12-29` (frozen models trained `<= 2025-12-31`, `rp25_weight_2026` computed solely from `2020-2025` trade frequencies, `calibration_2026.json` seeded strictly `<= 2025-12-31`).

---

## Mandatory Cost & Stress Regimes

Every portfolio and per-pillar test MUST be evaluated under TWO explicit cost schedules:
1. **Standard Institutional Cost (`$0.27/oz` equivalent + real FxPro spread)**:
   - Explicit fixed `$0.27/oz` cost grid (matching `BOOK v1.1` / `TRIALS.md` reference cost) AND FxPro Live Real cost (`max(recorded spread, $0.25) + $0.07 commission + $0.04/side slippage` ≈ `$0.32–$0.38/oz`).
2. **Severe Stress Cost (`$0.40/oz` / `40-pt` floor)**:
   - Explicit `$0.40/oz` fixed cost AND FxPro Stress cost (`max(recorded spread, $0.40) + $0.07 commission + $0.08/side slippage`).

---

## 5 Frozen Scientific Tests

1. **Test 2A — Full Walk-Forward & Blind 2026 Per-Pillar + Portfolio Audit (`$0.27` & `$0.40`)**:
   - Report `Trades`, `Win%`, `Avg R`, `Total R`, `PF`, `Sharpe`, `MaxDD%`, `Calmar`, `Win Months %` for every pillar and the governed portfolio on both `2020–2025` DEV WF and blind `2026` OOS.
2. **Test 2B — Concentration / Top-10 Best Days Removal**:
   - Remove the single 10 highest-return trading days from `2020–2025` AND independently remove the 10 highest-return trading days from blind `2026`.
   - **Pass Gate**: Portfolio net return and `PF` MUST remain strictly positive (`Total R > 0`, `PF > 1.05`) in BOTH windows after deleting the 10 best days.
3. **Test 2C — Matched-Hour Random Entry Baseline (`200` Monte Carlo Seeds)**:
   - For each pillar (and pooled portfolio), generate `200` random-entry replications matching the exact trade count, UTC hour-of-day distribution, direction balance, stop-loss width (`sl_dist`), exit geometry, and cost schedule.
   - **Pass Gate**: TRIAD v2 portfolio MUST beat the 95th percentile of random entries (`one-sided empirical p < 0.05`) under both `$0.27` and `$0.40` costs in BOTH `2020–2025` and `2026`.
4. **Test 2D — AI Filter Ablation (Same Entry Rules WITHOUT LightGBM)**:
   - For all 12 AI-filtered pillars, compare the exact same raw structural entry + exit rules WITH the LightGBM AI gate vs WITHOUT the AI gate (all candidates traded with identical cost & exit rules).
   - **Pass Gate**: Pooled 12-pillar AI-filtered average R (`Avg R`) and `PF` MUST exceed raw unfiltered candidates on BOTH `2020–2025` WF and blind `2026` OOS.
5. **Test 2E — Head-to-Head Same-Days Same-Cost Comparison (`TRIAD v2` vs `BOOK v1.1` vs `TRIAD v1`)**:
   - Align daily returns on the exact shared trading calendar (`2020-01-01 -> 2026-11-25`, split cleanly into `2020–2022`, `2023–2025`, and `2026`) at equalized costs (`$0.27` & `$0.40`) and equalized volatility/risk budgets.
   - Report `Sharpe`, `Sortino`, `MaxDD%`, `Calmar`, `Win Months %`, `Without Top-10 Days`, and daily correlation matrix.

---

## Live Demo Confirmation Rule (Project Standard)

Per the graduation-project governance rule, offline historical evidence passes Phase 2 into live verification; final production verdict still requires **>= 3 months or >= 100 live/demo trades** on the FxPro VPS with Phase-1 single-source decision logging active.
