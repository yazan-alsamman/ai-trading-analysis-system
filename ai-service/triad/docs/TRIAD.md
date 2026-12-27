# TRIAD — the three-brain gold engine (named 2026-11-29)

One name for the whole book. When the user says "TRIAD", it means exactly these three brains, at these versions:

| brain | what it is | version / files | live status |
|---|---|---|---|
| **LEVELS** (v1.2) | breaks of PD / PW / ASIA / H4 / ROUND levels, stacking, weight 2 for the top 2% | `scripts/run_live.py`, EA INTRA5_Bridge magic 550012, 0.25% | demo, frozen |
| **TREND** (INTRA-5) | PULLBACK + LEVEL candidates, C+D (3-seed regression), 1 × H1-ATR stop, TP 2R | `src/tsr/intra5.py`, `scripts/run_intra5.py`, magic 550005, 0.125% | demo, frozen |
| **SWARM** (INTRA-F-6 FIX + arm F) | six families (DAYEXT, LEVEL, IMPULSE, COMPRESS, PULLBACK, PREVBAR), TOP-7, $15 stop, no target, skip stop/ATR < 0.6, news fix, + consensus of the user's 37 old strategies | `src/tsr/intraf.py`, `scripts/run_intraf.py`, `scripts/oldsig_gen.py`, EA INTRAF_Bridge magic 550020, 0.0625% | built, forward test not started |

**Sizing ratio:** LEVELS : TREND : SWARM = 4 : 2 : 1 (0.25 / 0.125 / 0.0625%). On a $10k account the EA skips below-min lots;
"TRIAD-A+" = the same, with every below-min lot opened at 0.01 (reports/account_backtest_2026.md: 2026 +156%, PF 1.43,
equity DD −26.8%, Sharpe 2.06 — research trades, 2026 partly seen).
**Daily correlations (2025-04 → 2026-11):** LEVELS–TREND ≈ −0.07, LEVELS–SWARM ≈ 0.03, TREND–SWARM ≈ 0.42.
**What was tried on TRIAD and closed:** targets / M8 / trailing / TP-HEADS / in-trade exits (LIVE-EXIT), merging TREND+SWARM
(UNI), portfolio levers (PORTFOLIO-2), the six's stops, reversion hedges (INTRA-F-X step 2). See docs/INTRA_F.md, docs/INTRA_FX.md.

**Regime alarm (probation since 2026-11-30):** `scripts/triad_regime_alarm.py`, weekly. cost÷ATR (20d) > 0.03 → TREND and SWARM to
shadow, LEVELS live. See docs/REGIME_GATE.md. Not a version change (no brain changed); TRIAD v1 + alarm.

**TRIAD v2 (2026-11-30, probation):** TRIAD v1 + side cap — no new position when 30 GOLD positions of that side are already open,
all brains together. EAs mql5_v2/INTRA5_Bridge_v2 + INTRAF_Bridge_v2 (v1 files untouched). Details and switch steps: docs/TRIAD_V2.md.
