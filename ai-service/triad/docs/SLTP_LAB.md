# SLTP-LAB — an AI model that picks SL and TP per signal (registered 2026-12-01, before any result; user request)

**Question:** given a signal (entry time + side, chosen by someone else), can a model that sees the market structure
(swing highs/lows, strong levels, volatility, context) choose a better SL/TP pair than the brain's fixed default?
The model decides EXITS only. It never changes which trades are taken.

**Account balance is NOT a model input** (decided at design time). Balance does not change where price structure is;
it only sets the lot size (lot = risk $ ÷ SL distance). In a backtest the balance grows with time, so as an input it would
act as a disguised "year" feature. Sizing stays a separate rule after the SL is chosen. All results are in R per planned
risk = $ at a fixed $ risk per trade.

## Signals
- **Train + main test:** TREND (INTRA-5 C+D TP2 book, `data/processed/intra5_cd_tp2_book.parquet`), 2017-04 → 2026-11.
  Default exit = SL 1 × H1 ATR, TP 2R, 16:55 NY / 5 min before USD high-impact news.
- **Transfer test (signal-agnostic claim):** SWARM arm F picks 2025-04 → 2026-11 (`intra_fx_armf_books` + `intra_fx_step3_books`),
  model trained on TREND only. SWARM's own default ($15 SL, no TP) is the baseline there.
- LEVELS (v1.2) has no stored per-trade book here, so it is not included.

## Candidate menu (all causal, known at the signal bar close; entry = next M1 open, FxPro Raw costs)
- **SL (7):** A06 / A10 / A15 = 0.6 / 1.0 / 1.5 × H1 ATR; SW15_1 / SW15_2 = beyond the 1st / 2nd most recent confirmed M15
  swing (2-bar fractal) on the stop side and beyond price; SWH1_1 = beyond the most recent confirmed H1 swing; LVL = beyond the
  nearest strong level behind price (PD/PW/ASIA/H4/ROUND $25, day high/low so far). Buffer 0.1 × H1 ATR. A structure SL is
  valid only if its distance is 0.3–3 × H1 ATR.
- **TP (5):** NONE, 1.5R, 2R, 3R, NXT = just before (−0.05 ATR) the nearest strong level or H1 swing ahead, valid if ≥ 0.5R.
- 35 pairs per signal, each simulated on M1 (`tsr.backtest.simulate`), label = net R per planned risk.

## Model
One LightGBM regression on (signal × candidate) rows, target net R clipped −1.2 … 6, 3 seeds (mean). Inputs: the 24 INTRA-5
context features + structure distances (M15/H1 swings behind/ahead, levels behind/ahead, day extremes, all in H1 ATR) +
the candidate's description (SL kind, TP kind, SL in ATR, TP in ATR). Walk-forward: retrained monthly on the previous
24 months of signals that had exited before the month started. Scored 2019-04 → 2026-11.
**Choice rule:** take the pair with the highest predicted R; leave the default (A10/TP2) unless the best beats it by ≥ +0.05R.

## Baselines and placebos
DEFAULT (book as is) · BEST-FIXED (the single pair with the highest mean R on 2017-04 → 2024-12, then fixed) ·
RANDOM (a random valid pair per signal, 200 draws → q95) · ORACLE (hindsight best, upper bound only) ·
FLIP placebo (same entry times, opposite side: does the model "fix" bad signals? It should not) ·
RULES (depth-3 tree distilled on design-period choices, user's models → rules rule).

## Verdict (fixed now)
- **Design window 2019-04 → 2024-12:** MODEL mean R > DEFAULT, > BEST-FIXED, > RANDOM q95.
- **Test window 2025-01 → 2026-11:** same three, plus MODEL − DEFAULT daily-R paired t ≥ 2, higher daily Sharpe, and
  MODEL − DEFAULT > 0 in 2025 AND in 2026 separately.
- **PASS** = all of the above. **PROBATION** = design passes, test beats all baselines and is positive in both years, but t < 2.
  **FAIL** otherwise. SWARM transfer is reported, not gated.
- Caveat stated now: TREND entries in 2025–26 were seen before (book tuning); these exits were not.

Files: `scripts/sltp_lab.py` → `reports/sltp_lab.md`; labels cached in `data/processed/sltp_lab_*.parquet`.
