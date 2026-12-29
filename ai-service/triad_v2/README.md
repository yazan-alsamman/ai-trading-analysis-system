# TRIAD v2 (GOLD APEX v5.06 Core) — Senior Graduation Project Main Engine

**TRIAD v2** is the primary production trading engine of this Senior Graduation Project, built on the
frozen **GOLD APEX v5.06** 17-pillar orthogonal gold (`XAUUSD`) architecture (12 compact LightGBM
AI-filtered pillars + 5 zero-ML structural rule pillars, with live TreeSHAP explainability, Multi-TP
execution choices, personalized Trader DNA Risk Fit, and Phase-1 single-source EA decision logging).

> **Historical Trials & Experiments Preserved for Thesis Auditability:**
> Earlier production candidates — **TRIAD v1** (`../triad/`) and **BOOK v1.1** (`../trading2/`) —
> along with the P3/P4 research baselines (`../docs/phase3/TRIALS.md`) are intentionally preserved
> untouched as historical trials and experimental benchmarks alongside all other tested hypotheses.
> API routes (`/api/v1/apex/*`) and database table names (`apex_*`) keep their stable technical
> namespace for backward compatibility across web, mobile, and VPS services.

---

## Executive Proof-of-Edge Summary (Verified Phase 2 Results)

All models, `rp25_weight_2026` frequency-parity weights, and `calibration_2026.json` buffers are
strictly frozen at `<= 2025-12-31`.

> **How to read `2026`:** it is out-of-sample for model training (trained up to 2025-12-31), but not
> blind: 22 later ideas were also compared on it, and comments in the earlier EA generator already quote
> `2026` results. The final test is the forward demo.

| Metric | DEV Walk-Forward (`2020–2025`, 6y) | OOS (`2026-01-01 -> 2026-12-29`) |
| --- | ---: | ---: |
| **Trades** (governed 17P) | `7,334` | `1,614` |
| **Profit Factor (`$0.27` / FxPro `32pt` / `$0.40` Stress)** | `1.377` / `1.309` / `1.253` | `1.352` / `1.338` / `1.314` |
| **Annualized Sharpe (`$0.27` / FxPro `32pt` / `$0.40`)** | `2.358` / `2.017` / `1.689` | `2.575` / `2.495` / `2.337` |
| **Max Drawdown (`$0.27` / FxPro `32pt` / `$0.40`)** | `14.30%` / `16.17%` / `21.72%` | `8.61%` / `8.76%` / `8.89%` |
| **Calmar Ratio (`$0.27` / FxPro `32pt` / `$0.40`)** | `4.80` / `3.28` / `1.92` | `8.81` / `8.16` / `7.46` |
| **Without Top-10 Best Days (`$0.27` / `$0.40`)** | `+250.2%` (`DayPF 1.468`) / `+148.3%` (`1.266`) | `+10.63%` (`DayPF 1.116`) / `+5.31%` (`1.057`) |
| **vs 200-Seed Matched-Hour Random Entry (`$0.27` & `$0.40`)** | **`+0.126R` excess (`p = 0.005`, 200/200)** | **`+0.088R` excess (`p = 0.005`, 200/200)** |
| **AI Filter Ablation (12 AI Pillars: AI vs Raw Rule @ `$0.27`)** | `PF 1.379` vs `1.095` (`+0.0868R` lift) | `PF 1.307` vs `1.246` (`+0.0117R`, small; 5 of 12 pillars worse with AI) |
| **Phase-3 option, off by default (`FULL_17P + FAM_EQ_WT`; lower drawdown, but did not meet gate condition 1)** | DD `16.17% -> 14.09%`, Calmar `3.28 -> 3.46`, SR40 `1.689 -> 1.730` | DD `8.76% -> 8.40%`, SR32 `2.495 -> 2.635`, Calmar `8.16 -> 8.53` |

---

## Folder Structure & Complete Building Path

```text
ai-service/triad_v2/
├── README.md                                      # Main engine overview (this file)
├── docs/
│   ├── BUILDING_PATH.md                           # Full chronological Senior Graduation Project journey
│   ├── PHASE2_PROOF_OF_EDGE_PLAN.md               # Frozen preregistered Phase-2 protocol
│   ├── PHASE2_PROOF_OF_EDGE_RESULT.md             # Full audited Phase-2 evidence & Head-to-Head vs TRIAD v1 / BOOK v1.1
│   ├── PHASE3_FAMILY_SIMPLIFICATION_PLAN.md       # Frozen preregistered Phase-3 5-family protocol
│   └── PHASE3_FAMILY_SIMPLIFICATION_RESULT.md     # Full LOO, 5-family risk-parity & NY-Open $50 audit
├── mql5/
│   ├── TRIAD_v2_LIVE_EA.mq5                       # Production EA (Phase-1 JSONL Decision Log + Phase-3 Family Risk)
│   ├── GOLD_APEX_v5_06_LIVE_EA.mq5                # Frozen v5.06 baseline EA
│   ├── GOLD_APEX_v5_06_1K_EA.mq5                  # $1K micro-account auto-graduation edition
│   ├── apex_v5_models.mqh                         # Bit-exact embedded LightGBM C++/MQL5 model trees (< 1e-10 parity)
│   ├── apex_v501_extra_models.mqh                 # Stage-1 v5.01 extra model trees
│   ├── Export_APEX_2026_Full.mq5                  # Reproducible FxPro MT5 data + calendar exporter
│   └── vps_deploy/install_apex_vps.ps1            # Isolated Windows VPS MT5 installer
├── research/
│   ├── apex/                                      # Core v1-v3 causal feature, simulator & pillar library
│   ├── apex_v4/                                   # Brain v2 (36f) dual-head walk-forward library
│   ├── apex_v5/                                   # Brain v3 (44f) & FxPro 32pt/40pt cost models
│   ├── scripts/                                   # Complete training, walk-forward, export & governor audit scripts
│   ├── build_triad_v2_ea.py                       # Reproducible TRIAD_v2_LIVE_EA.mq5 generator
│   └── run_phase2_phase3_audit.py                 # Reproducible Phase-2 & Phase-3 verification suite
└── reports/
    ├── phase2_portfolio_summary.csv               # Governed portfolio ($0.27 / Real32 / $0.40)
    ├── phase2_per_pillar_costs.csv                # Per-pillar DEV & 2026 metrics ($0.27 / Real32 / $0.40)
    ├── phase2_no_top10_days.csv                   # Concentration robustness (without Top-10 best days)
    ├── phase2_random_baseline.csv                 # 200-seed matched-hour random entry baseline
    ├── phase2_ai_ablation.csv                     # 12 AI pillars WITH vs WITHOUT LightGBM
    ├── phase2_head_to_head_triad_book.csv         # Same-days same-cost TRIAD v2 vs BOOK v1.1 vs TRIAD v1
    ├── phase2_head_to_head_corr.csv               # Daily correlation matrix across engines
    ├── phase3_loo_dev.csv                         # 17-pillar Leave-One-Out marginal contribution (DEV)
    ├── phase3_family_corr.csv                     # 5-family daily correlation matrix
    ├── phase3_family_candidates_dev_and_2026.csv  # 8 Phase-3 simplification candidates (DEV & 2026)
    ├── phase3_round50_ny_open.csv                 # Dedicated $50 Round-Number Magnet NY Open audit
    └── v5_history/                                # Historical v5 stage summary CSVs
```

---

## Live Platform Architecture (Phase 0 + Phase 1 Complete)

1. **Execution & Single Source of Truth (MT5 Windows VPS)**:
   - `TRIAD_v2_LIVE_EA.mq5` executes on FxPro MT5 (`GOLD`, Magics `5101..5119`) and atomically appends
     every `ACCEPTED` and `REJECTED` decision to `Common\Files\triad_v2_decisions.jsonl`.
2. **Read-Only Sidecar (`ai-service/apex_vps/`)**:
   - With `APEX_SIGNAL_SOURCE=ea_decision_log`, `EaDecisionTailer` tails `triad_v2_decisions.jsonl`
     with crash-safe offset/rotation persistence, attaches live TreeSHAP + Multi-TP plans, and
     guarantees **0 published subscriber signals without a matching EA decision**.
   - All MT5 timestamps are centrally converted from `Europe/Athens` (EET/EEST DST) to UTC, `DATR`
     rolls daily, `H4(360)+H1(600)` warm up on restart, and `PositionLifecycleWatcher` computes
     commission-inclusive weighted partial-close `realized_r` with JSON disk persistence.
3. **Platform Serving (`ai-service/app/apex_core/` & `backend/app/services/apex_*.py`)**:
   - FastAPI `/v1/apex/*` (TreeSHAP, grounded AR/EN explainer with anti-hallucination verifier,
     Multi-TP, Trader DNA Risk Fit, Radar/What-If, and real `/v1/apex/models/reload` hot-swap).
   - Backend `/api/v1/apex/*` (WebSocket live updates, Telegram/Push/Inbox alerts, 15m stale signal
     expiry, signed adverse slippage, calibrated CUSUM health monitor `< 2.5%` false-positive rate,
     and Admin Champion-vs-Challenger governance).

## Reproducing the Full Phase-2 & Phase-3 Benchmarks

```powershell
# Requires Python 3.11 + lightgbm + numba + pandas + pyarrow and local FxPro parquet dataset
set TRIAD_V2_DATA_ROOT=d:\t
py -3.11 ai-service\triad_v2\research\run_phase2_phase3_audit.py
```

Raw multi-GB `.parquet` tick/M1 stores and compiled `.ex5` binaries are intentionally kept out of git
(matching `ai-service/triad/` and `ai-service/trading2/`).
