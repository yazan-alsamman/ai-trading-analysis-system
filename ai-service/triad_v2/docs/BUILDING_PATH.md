# TRIAD v2 — Complete Senior Graduation Project Building Path

This document records the full, chronological scientific and engineering evolution of the trading
intelligence component of this Senior Graduation Project — including rejected experiments, preserved
historical engines, and the exact path that produced **TRIAD v2 (GOLD APEX v5.06 Core)**.

---

## Stage 0 — Early Baselines & Honest Negative Results (`ai-service/docs/phase3/TRIALS.md`, Trials #1–#60+)

- **P3 Rules-Only & P4 Meta-Labeling (`2026-10`)**: Evaluated naive indicator/structure entries (L1,
  S1–S8) and LR/LightGBM/MLP meta-models (`2018–2024`). None survived realistic transaction costs
  after multiple-testing correction; all recorded honestly as unvalidated.
- **Discovery Map & Commercial Gold Scans (`2026-11`)**: Tested 210 markout cells, 24 level families,
  order blocks, Heikin-Ashi, value-area re-entries, pullback fades, ORB, and volatility-scaled exits.
  Key positive structural leads that survived reality checks: **multi-day level breakouts**,
  **psychological round numbers (`$50` / `$100`)**, and **no-cap runner exits** (fixed small targets
  consistently cut right-tail gold trends in half).

---

## Stage 1 — Preserved Historical Engine #1: **TRIAD v1** (`ai-service/triad/`)

- **Architecture**: 3 independent Python/MT5 engines (`LEVELS`, `TREND / INTRA-5`, `SWARM / INTRA-F`,
  magics `550012`, `550005`, `550020`).
- **Role Today**: Preserved intact in `ai-service/triad/` as an experimental baseline and thesis
  reference.
- **Head-to-Head Benchmark (`2020–2025` shared days @ `$0.27`)**: `Sharpe 1.169`, `MaxDD 20.72%`,
  `Calmar 0.80` (stronger in `2026` high-trend regime: `Sharpe 3.079`).

---

## Stage 2 — Preserved Historical Engine #2: **BOOK v1.1** (`ai-service/trading2/`)

- **Architecture**: 5-engine gold portfolio (`MODEL`, `$50`, `ZONES`, `LEVELS`, `COMP` = `BOOK5`),
  commonly evaluated alongside `TRIAD v1` (`BookV11` = 8 engines total). Extensive frozen-plan
  experiment archive indexed in `ai-service/trading2/INDEX_EXPERIMENTS.md` (> 60 preregistered plans).
- **Key Lessons Inherited into TRIAD v2**:
  - Cross-market raw feature dumping without structural framing hits a prediction ceiling (`MP_XMKT_RESULT.md`).
  - Waiting for >= 2 families to agree simultaneously reduces coverage and hurts returns (`CONSENSUS_RESULT.md`).
  - `$50` psychological magnets and no-cap/runner exits carry durable structural edge.
- **Role Today**: Preserved intact in `ai-service/trading2/` as an experimental benchmark. Note that
  `2023–2026` served as BOOK v1.1's primary design regime (`Sharpe 1.462` on `2020–2025`, `3.787` on `2026`).

---

## Stage 3 — Building **TRIAD v2** (GOLD APEX v1 -> v5.06 Core)

Designed from the ground up for **strict causality (`<= 2025-12-31`)**, **native zero-DLL MQL5
execution**, **real FxPro 32pt & 40pt stress survival**, and **live account risk governance**:

1. **v1–v3 Core & Structural Archetypes (`apex/`)**:
   - Built strictly causal `O(1)` M1/M5/M15/H1/H4/D1 feature state + NY trading-day clock
     (18:00->17:00 NY, US DST + US early-close holiday aware).
   - Validated core macro & breakout edges (`P01_GlobalMacro` ex-USD intrinsic gold demand across
     7 live FX/Silver pairs, `P02_InstBO_L`, `P03_Round50_AI` 22f LightGBM, `P04_MACD_MetaAI`).
2. **v4 Brain v2 — 36 Features & Dual-Head Walk-Forward (`apex_v4/`)**:
   - Expanded to 36 strictly causal features (7 live cross-assets + 3 synchronized H1 synthetics:
     `EURJPY`, `GBPJPY`, `GSR`).
   - Added `P05_StructLvl`, `P06_Ext10d_Trail`, `P07_AsiaSGE_AI`, `P08_DipH4_AI`, `P09_Swarm_AI`
     scored by compact regularized LightGBM (`150–200` trees, `depth=3`, `6–8` leaves) with daily-rolled
     strictly causal `side='left'` percentile calibration buffers (`<= 800` samples).
3. **v5.00–v5.03 Brain v3 (44f) & FxPro 32pt/40pt Real-Tick Hardening (`apex_v5/`)**:
   - Added 8 microstructure/regime features (asymmetric down/up realized vol, M15 squeeze length,
     4h box compression, 6-FX USD rates/breadth/safe-haven, morning VWAP persistence & efficiency).
   - Added placebo-verified v5 pillars: `P10_Round100_AI`, `P11_NarrowAsia_AI`, `P12_VolSpike_AI`,
     `P14_H1Keltner_AI`, `P15_VWAPRec_AI`, `P16_Turtle5d_AI`, `P17_Turtle20d` (0-ML rule),
     `P19_H1Squeeze` (0-ML rule).
   - Disabled `P13_Squeeze` (failed MT5 real-tick verification; replaced by `P19_H1Squeeze`) and
     `P18_H4Don18_AI` (pruned in v5.04 for cleaner 17-champion core).
   - Added physical volatility gate (`VG28`: `DATR >= $28` & `>= 120 bps`), morning chop efficiency
     gate (`>= 0.25`), pre-news 5m exit/blackout, and bit-exact MQL5 header exporter (`< 1e-10` parity).
4. **v5.04–v5.06 Engineering & Payoff Champion (`Track 1 + Track 2 + Track 4`)**:
   - **Track 1**: Soft-SL Taper (`0.95% -> 1.60%` @ `0.65x`), Causal Zero-PF Frequency Parity (`RP25`,
     `1 / N^0.25` strictly from `2020–2025` trade counts), Dynamic 20d Relative Spread Guard (`1.75x`),
     and Rolling 60d Closed-Balance DD Shield (`5% -> 0.70x`).
   - **Track 2 (`T2-3`)**: Asymmetric `30%` TP1 partial close at `1.20R` + BE + `1.00R` trailing runner
     (`P03_Round50_AI` kept as pure EOD runner), plus Risk-Free Breakeven Pyramiding.
   - **Track 4 (VPS & Micro Accounts)**: GlobalVariables restart persistence, live slippage telemetry,
     and `$1K` Auto-Graduation Edition (`GOLD_APEX_v5_06_1K_EA.mq5`).

---

## Stage 4 — v6 22-Hypothesis Research Sprint on 2026 (`2026-12`)

> **How to read `2026`:** it is out-of-sample for model training (trained up to 2025-12-31), but not
> blind: 22 later ideas were also compared on it, and comments in the earlier EA generator already quote
> `2026` results. The final test is the forward demo.

- Tested **22 post-v5.06 improvement hypotheses** across 3 disciplined sprints (new exit tweaks,
  macro/cross-asset overlays, session trims, semi-annual & quarterly retraining cadences).
- **Result**: Frozen `v5.06` (`<= 2025-12-31`) defeated every tweak AND defeated both semi-annual
  (`SR 1.95`) and quarterly (`SR 2.22`) retraining on full-year `2026` (`SR 2.50`, `PF32 1.34`,
  `PF40 1.31`, `MaxDD 8.76%`). Retraining faster added variance without adding OOS edge.
- Multi-asset companion exploration (`#Japan225`, `#Germany40`, `WTI`, `USDJPY`) remained modular
  behind `APEX_ACTIVE_SYMBOLS` (default `XAUUSD` only).

---

## Stage 5 — Production Platform Hardening (Phases 0, 1, 2 & 3)

Following an independent architectural and statistical code review (`PR #168 / #170`):

- **Phase 0 (`PR #174`, 15/15 CI Green)**: Fixed all 8 synchronization & accounting bugs in the Python
  sidecar & backend — `Europe/Athens` EET/EEST DST conversion, broker-clock deal discovery + ticket
  lookup, continuous daily `DATR` roll, 60-day `H4(360)+H1(600)` restart warmup, commission-inclusive
  weighted partial-close R + disk persistence, bidirectional correlation + 15m stale signal expiry,
  signed adverse slippage, full EA execution gates, live `ca_gsr_1d`, honest pure-rule labeling
  (`percentile_score=None`), calibrated CUSUM (`< 2.5%` false positive), and real `/v1/apex/models/reload`.
- **Phase 1 (Single Source of Truth)**: Upgraded `TRIAD_v2_LIVE_EA.mq5` (`0 errors, 0 warnings`) to
  emit `triad_v2_decisions.jsonl` on every `ACCEPTED` & `REJECTED` decision, and wired `EaDecisionTailer`
  so subscriber `signal_detected` events come **exclusively** from verified EA executions (`0` unbacked
  signals).
- **Phase 2 (Proof of Edge)**: Passed all 5 frozen offline gates across `2020–2025` WF and
  `2026` at both `$0.27` and `$0.40` stress (see `PHASE2_PROOF_OF_EDGE_RESULT.md`).
- **Phase 3 (Family Simplification)**: Grouped all 17 pillars into 5 orthogonal families; proved naive
  DEV pillar pruning overfits `2026`, whereas **5-Family Causal Risk-Parity (`FAM_EQ_WT`)**
  reduces drawdown and raises Calmar on **both** DEV (`16.17% -> 14.09%`) and `2026`
  (`8.76% -> 8.40%`, `Sharpe 2.495 -> 2.635`), but it did not meet condition 1 of the gate (fewer
  pillars or a family cap). It is an option in `TRIAD_v2_LIVE_EA.mq5`, off by default, alongside optional
  family concurrency caps (see `PHASE3_FAMILY_SIMPLIFICATION_RESULT.md`).
