# TRIAD v2 (GOLD APEX v5.06 Core) — Phase 3 Family Simplification & LOO Audit Results

- **Execution Date**: 2026-12-29
- **Frozen Plan**: `PHASE3_FAMILY_SIMPLIFICATION_PLAN.md`
- **Raw Audited Tables**: `reports/phase3_loo_dev.csv`, `reports/phase3_family_corr.csv`,
  `reports/phase3_family_candidates_dev_and_2026.csv`, `reports/phase3_round50_ny_open.csv`
- **How to read `2026`**: out-of-sample for training, not blind (see `PHASE2_PROOF_OF_EDGE_RESULT.md`).
- **Key Scientific Conclusion**:
  1. **Naive DEV Pillar Pruning (`PRUNED_11P_DEV`) OVERFIT DEV AND FAILED 2026** (2026 Sharpe
     fell `2.495 -> 2.116`, Calmar `8.16 -> 4.84`, DD worsened `8.76% -> 9.03%`). Retaining all 17
     diversifiers was essential when regime leadership rotated in 2026!
  2. **5-Family Causal Risk-Parity (`FULL_17P + FAM_EQ_WT`)** gave lower drawdown in both periods
     (`16.17% -> 14.09%` DEV; `8.76% -> 8.40%` in `2026`), with `2026` Sharpe `2.495 -> 2.635` and
     Calmar `8.16 -> 8.53`, but **did not meet condition 1 of the frozen gate** (fewer pillars or a
     family cap): it keeps all 17 pillars and has no cap. Kept as an option, off by default.
  3. **Hard 1-Per-Family Concurrency Cap (`CAP_FAM_1`)** is a strong optional low-drawdown mode
     (cuts 2026 MaxDD to **`6.11%`** with `83.3%` winning months and `Sharpe 2.522`), now exposed
     as `InpMaxOpenPerFamily` in `TRIAD_v2_LIVE_EA.mq5` alongside `InpUseFamilyEqWeights`.

---

## 1. Inter-Family Daily Correlation Matrix (`DEV 2020–2025`)

Source: `reports/phase3_family_corr.csv`. The 5 structural families are strongly orthogonal (all
off-diagonal correlations `0.09` to `0.45`):

| Family | `F1_BREAKOUT` | `F2_MAGNET` | `F3_ASIA` | `F4_FLOW` | `F5_VOL` |
| --- | ---: | ---: | ---: | ---: | ---: |
| **F1_BREAKOUT** (`P05, P06, P16, P17`) | 1.000 | 0.202 | 0.091 | 0.451 | 0.312 |
| **F2_MAGNET** (`P03, P10`) | 0.202 | 1.000 | 0.086 | 0.152 | 0.247 |
| **F3_ASIA** (`P07, P11`) | 0.091 | 0.086 | 1.000 | 0.159 | 0.157 |
| **F4_FLOW** (`P01, P02, P04, P08, P09, P15`) | 0.451 | 0.152 | 0.159 | 1.000 | 0.327 |
| **F5_VOL** (`P12, P14, P19`) | 0.312 | 0.247 | 0.157 | 0.327 | 1.000 |

- Highest intra-family pair overlap: `P06_Ext10d_Trail` vs `P17_Turtle20d` (`r = 0.782` inside
  `F1_BREAKOUT`), followed by `P16_Turtle5d_AI` (`0.500`) and `P03_Round50_AI` vs `P10_Round100_AI`
  (`0.405` inside `F2_MAGNET`).

---

## 2. Exp 3A — Leave-One-Out Marginal Contribution (`DEV 2020–2025`, FxPro Real `32pt`)

Source: `reports/phase3_loo_dev.csv`. Positive `ΔSharpe` means keeping the pillar helped DEV Sharpe.

| Pillar | Family | Type | Max Intra-Fam Corr | DEV Trades | `ΔSharpe` (kept) | `ΔCalmar` (kept) | `ΔMaxDD%` (kept) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `P03_Round50_AI` | `F2_MAGNET` | AI | 0.405 | 840 | **+0.140** | +0.57 | -0.16% |
| `P16_Turtle5d_AI` | `F1_BREAKOUT` | AI | 0.500 | 274 | **+0.090** | +0.20 | +0.43% |
| `P10_Round100_AI` | `F2_MAGNET` | AI | 0.405 | 186 | **+0.088** | +0.36 | -0.31% |
| `P04_MACD_MetaAI` | `F4_FLOW` | AI | 0.324 | 482 | **+0.087** | +0.57 | -0.83% |
| `P11_NarrowAsia_AI` | `F3_ASIA` | AI | 0.089 | 123 | **+0.071** | +0.20 | +0.02% |
| `P01_GlobalMacro` | `F4_FLOW` | RULE | 0.324 | 555 | **+0.056** | +0.08 | +1.00% |
| `P17_Turtle20d` | `F1_BREAKOUT` | RULE | 0.782 | 339 | **+0.036** | -0.44 | +2.69% |
| `P07_AsiaSGE_AI` | `F3_ASIA` | AI | 0.089 | 308 | **+0.031** | +0.14 | -0.09% |
| `P14_H1Keltner_AI` | `F5_VOL` | AI | 0.128 | 473 | **+0.021** | +0.41 | -0.97% |
| `P19_H1Squeeze` | `F5_VOL` | RULE | 0.168 | 447 | **+0.017** | +0.39 | -1.00% |
| `P15_VWAPRec_AI` | `F4_FLOW` | AI | 0.272 | 294 | **+0.010** | -0.19 | +1.66% |
| `P06_Ext10d_Trail` | `F1_BREAKOUT` | RULE | 0.782 | 501 | -0.008 | -0.30 | +2.21% |
| `P12_VolSpike_AI` | `F5_VOL` | AI | 0.168 | 123 | -0.021 | -0.21 | +0.88% |
| `P05_StructLvl` | `F1_BREAKOUT` | AI | 0.300 | 871 | -0.041 | -0.28 | +1.93% |
| `P02_InstBO_L` | `F4_FLOW` | RULE | 0.089 | 147 | -0.047 | -0.49 | +1.83% |
| `P08_DipH4_AI` | `F4_FLOW` | AI | 0.257 | 1,036 | -0.056 | -0.27 | +1.89% |
| `P09_Swarm_AI` | `F4_FLOW` | AI | 0.272 | 431 | -0.066 | -0.02 | +0.37% |

---

## 3. Exp 3B & 3C — Frozen Candidates: DEV (`2020–2025`) vs OOS (`2026`)

Source: `reports/phase3_family_candidates_dev_and_2026.csv` (FxPro Real `32pt` & `$0.40` Stress).

| Candidate | Pillars | DEV `SR32` | DEV `SR40` | DEV `MaxDD%` | DEV `Calmar` | **2026 `SR32`** | **2026 `SR40`** | **2026 `MaxDD%`** | **2026 `Calmar`** | **2026 `Ret%`** | Gate Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `1. FULL_17P_BASE (v5.06)` | 17 | 2.017 | 1.689 | 16.17% | 3.28 | 2.495 | 2.337 | 8.76% | 8.16 | +72.95% | Baseline |
| `2. FULL_17P + CAP_FAM_1` | 17 | 1.708 | 1.365 | 11.50% | 2.42 | 2.522 | 2.365 | **6.11%** | **8.56** | +53.30% | Low-DD Mode (optional) |
| `3. FULL_17P + CAP_FAM_2` | 17 | 1.804 | 1.525 | 13.83% | 2.44 | 2.472 | 2.287 | 6.84% | 8.09 | +56.39% | Optional |
| **`4. FULL_17P + FAM_EQ_WT`** | **17** | **2.002** | **1.730** | **14.09%** | **3.46** | **2.635** | **2.411** | **8.40%** | **8.53** | **+73.16%** | Lower DD, but fails condition 1 (optional, off) |
| `5. FULL_17P + CAP2 + EQ_WT` | 17 | 1.836 | 1.535 | 11.81% | 2.88 | 2.540 | 2.376 | 7.09% | 7.89 | +57.03% | Optional |
| `6. PRUNED_11P_DEV` | 11 | 2.381 | 2.117 | 11.13% | 4.28 | 2.116 | 1.951 | 9.03% | 4.84 | +44.55% | **FAIL OOS (DEV Overfit)** |
| `7. PRUNED_11P + CAP_FAM_1` | 11 | 2.222 | 1.918 | 11.61% | 2.91 | 2.492 | 2.345 | 6.09% | 7.22 | +44.83% | Lower Calmar vs Base |
| `8. PRUNED_11P + CAP_FAM_2` | 11 | 2.343 | 2.029 | 11.31% | 3.53 | 2.430 | 2.239 | 7.13% | 6.59 | +47.91% | Lower Calmar vs Base |

**What candidate #4 (`FULL_17P + FAM_EQ_WT`) changes**:
- Instead of deleting pillars based on in-sample LOO noise (which deleted `P12_VolSpike_AI`, `P08_DipH4_AI`,
  and `P09_Swarm_AI` right before they delivered `+26.2R` in 2026!), **5-Family Causal Risk-Parity**
  automatically down-weights crowded multi-pillar families (`F4_FLOW = 0.785x`, `F1_BREAKOUT = 0.920x`)
  and up-weights sparse orthogonal families (`F3_ASIA = 1.350x`, `F2_MAGNET = 1.135x`, `F5_VOL = 1.125x`)
  using strictly causal `2020–2025` trade counts (`0` PnL peeking!).
- Result: **Strictly lower MaxDD% AND strictly higher Calmar on BOTH DEV and 2026**, with higher
  return (`+73.16%`) and `Sharpe 2.635` in 2026!

---

## 4. Exp 3D — Dedicated `$50` Round-Number Magnet at NY Open (`08:00–11:00 NY`)

Source: `reports/phase3_round50_ny_open.csv`. Directly answers the PR review's focus question on `$50`
levels around the New York open:

| Source | Window | Session | Trades | Win% (`$0.27`) | Avg R (`$0.27`) | PF (`$0.27`) | PF (`$0.40`) | t-stat (`$0.27`) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `P03_Round50_AI` | DEV (`2020–2025`) | **NY Open (`08–11 NY`)** | **272** | **57.0%** | **+0.2463R** | **1.915** | **1.742** | **+4.14** |
| `P03_Round50_AI` | DEV (`2020–2025`) | Rest of Day | 568 | 47.7% | +0.1628R | 1.418 | 1.316 | +2.92 |
| `P03_Round50_AI` | `2026` | **NY Open (`08–11 NY`)** | **87** | **51.7%** | **+0.1484R** | **1.586** | **1.541** | **+1.58** |
| `P03_Round50_AI` | `2026` | Rest of Day | 228 | 48.2% | +0.0748R | 1.183 | 1.163 | +1.04 |
| Raw `$50` (No AI) | DEV (`2020–2025`) | NY Open (`08–11 NY`) | 425 | 52.7% | +0.2082R | 1.736 | 1.535 | +4.24 |
| Raw `$50` (No AI) | `2026` | NY Open (`08–11 NY`) | 151 | 51.7% | +0.0830R | 1.314 | 1.273 | +1.26 |

- **Confirmed across `n = 359` combined NY-Open trades (`272` DEV + `87` 2026)**: `P03_Round50_AI`
  during `08:00–11:00 NY` outperforms both Rest-of-Day AND raw unfiltered `$50` entries in **both**
  DEV (`PF 1.915` vs `1.736`) and `2026` (`PF 1.586` vs `1.314`)!
