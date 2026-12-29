# TRIAD v2 (GOLD APEX v5.06 Core) — Phase 3 Frozen Family Simplification Protocol

- **Protocol Date (Frozen BEFORE Execution)**: 2026-12-29
- **Motivation**: Review finding noted that 17 active pillars share structural overlap (e.g., multiple breakout pillars and two round-number pillars) and could fire correlated same-direction bets simultaneously.
- **Strict Zero-Leakage Discipline**:
  - **ALL pruning, family grouping, Leave-One-Out (LOO) selection, and family risk-cap parameters MUST be chosen STRICTLY on DEV (`2020-01-01 -> 2025-12-31`)**.
  - **Blind OOS (`2026-01-01 -> 2026-12-29`) is evaluated ONCE after freezing the candidate configurations.**

---

## 1. Orthogonal 5-Family Grouping of the 17 TRIAD v2 Pillars

| Family ID | Family Name | Member Pillars (17 total) | Core Structural Hypothesis |
|---|---|---|---|
| **F1_BREAKOUT** | Level & Channel Breakouts | `P05_StructLvl`, `P06_Ext10d_Trail`, `P16_Turtle5d_AI`, `P17_Turtle20d` | Structural high/low & multi-day Donchian expansion |
| **F2_MAGNET** | Psychological Round Magnets | `P03_Round50_AI`, `P10_Round100_AI` | Option/dealer strike acceleration through `$50` / `$100` levels |
| **F3_ASIA** | Asia / Session Liquidity | `P07_AsiaSGE_AI`, `P11_NarrowAsia_AI` | Shanghai SGE open flow & narrow-Asia London release |
| **F4_FLOW** | Trend Pullback & Macro Flow | `P01_GlobalMacro`, `P02_InstBO_L`, `P04_MACD_MetaAI`, `P08_DipH4_AI`, `P09_Swarm_AI`, `P15_VWAPRec_AI` | Ex-USD macro demand, H4 trend pullbacks, VWAP reclaim & consensus flow |
| **F5_VOL** | Volatility Expansion & Squeeze | `P12_VolSpike_AI`, `P14_H1Keltner_AI`, `P19_H1Squeeze` | Volatility compression release & asymmetric realized vol breakout |

---

## 2. Frozen Experiments (Selected Strictly on DEV `2020–2025`, Evaluated ONCE on `2026`)

1. **Exp 3A — Leave-One-Out (LOO) Marginal Contribution Audit (`2020–2025` DEV)**:
   - Measure exact portfolio delta (`ΔSharpe`, `ΔCalmar`, `ΔMaxDD%`, `ΔTotRet%`, `ΔPF`) when removing each individual pillar from the full 17P governed book.
   - Identify any pillar whose removal strictly improves BOTH `Sharpe` AND `Calmar` (or reduces `MaxDD%` without hurting return) on DEV.
2. **Exp 3B — Family-Level Risk Cap & Anti-Overlap Budgeting (`2020–2025` DEV)**:
   - Test family-level concurrency & daily risk caps on top of the 17P book (without changing entry signals):
     - `CAP_FAM_1`: Max 1 open same-side position per Family (prevents firing 3–4 breakout or magnet pillars simultaneously in the same direction!).
     - `CAP_FAM_2`: Max 2 open same-side positions per Family + 0.5x decay on 2nd same-family slot.
     - `FAM_EQ_WT`: Family-level risk parity weighting (each of the 5 families scaled toward balanced risk share instead of raw pillar count).
3. **Exp 3C — Pruned Core Candidate (Selected Strictly on DEV `2020–2025`)**:
   - Build a simplified core by dropping any pillar that fails marginal LOO contribution on DEV (`ΔSharpe < 0` when included AND high intra-family correlation `> 0.35`), combined with the winning DEV family risk cap.
4. **Exp 3D — Focused Audit of `$50` Round-Number Magnet at NY Open (`08:00–11:00 NY`)**:
   - Dedicated audit requested in the PR review: isolate `P03_Round50_AI` (and raw `$50` touches) during the NY Open window (`08:00–11:00 NY`) vs Rest-of-Day across `2020–2025` and `2026`, reporting trade count, `Avg R`, `PF`, and `t-stat`.

---

## 3. Frozen Phase-3 Adoption Gate

A simplified/family-capped configuration replaces or becomes the recommended upgrade over full 17P **ONLY IF**, on BOTH `2020–2025` DEV AND blind `2026` OOS:
- **Condition 1**: Fewer active pillars OR strict family concurrency cap active.
- **Condition 2**: `MaxDD%` is strictly lower than full 17P (`MaxDD_new < MaxDD_17P`).
- **Condition 3**: `Sharpe` and `Calmar` are equal or higher than full 17P (`Sharpe_new >= Sharpe_17P - 0.05` and `Calmar_new >= Calmar_17P`), with total return maintained within `>= 90%` of full 17P (or higher at equalized DD).
- If full 17P + Family Cap wins, adopt **Family Cap** cleanly into `TRIAD v2` config/engine; if pruning hurts blind 2026, report the result honestly and retain full 17P with optional configurable family cap!
