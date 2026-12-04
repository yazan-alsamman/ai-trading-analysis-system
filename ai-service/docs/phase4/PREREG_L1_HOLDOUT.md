# Registration: one consistency read of L1 against E0 on the secondary holdout

**Status: DRAFT 2026-12-04, awaiting Fadi's approval. Nothing below has run.**
Requested by Fadi on 2026-12-04 (e-mail "Candidate studies for IEEE / the report", answer 2) for
paper 1 (SMC/ICT, IEEE Access). Code: `app/research/l1_holdout.py`
(`python -m app research l1-holdout`), which refuses to run until this file says
`Status: APPROVED` and refuses a second run once `docs/phase4/l1_holdout.md` exists.

## 1. What is read

- **Rules:** L1 exactly as frozen on 2026-10-23 (`app/config/strategy.toml`, `[variants.L1]`;
  48-bar horizon, SL and TP as the setup builder). No rule, cost or parameter changes.
- **Period:** setups whose decision bar closes in the secondary holdout, 2024-07-01 00:00 UTC to
  the lockbox start (2026-01-10, `app/config/research.toml`). Bars are loaded through
  `HistoryExport` up to the lockbox start only; **the lockbox is not read** (the five FX lockbox
  files stay sealed; the XAUUSD file was opened once on 2026-11-05 for GOLD_V1 and is not used
  here either).
- **Instruments:** all six (XAUUSD, EURUSD, GBPUSD, USDJPY, USDCAD, AUDUSD), pooled; XAUUSD
  reported separately; every instrument reported.
- **Data:** the research store (INZO MT5 exports, `data_quality/SOURCE.md` on
  `ai/freeze-rules-v1`), as for H1.
- **Expected size:** 198 labelled L1 setups (`docs/phase3/counts_L1.md`: 2024 H2 73, 2025 122,
  2026 3), about 20 four-week blocks. Setups still open at the lockbox start cannot close and are
  excluded and counted.

## 2. Baseline and statistics (the H1 rule, unchanged)

- **E0:** matched random entries as in `app/research/baselines.py` (same instrument, year and New
  York hour, fair-coin direction, same risk in ATR, same TP rule on the level book, same costs),
  200 replications. Random bars are drawn from the same calendar year, so a 2024 trade can be
  matched to a bar in 2024 H1; this is the H1 design and is kept.
- **Seed:** 20261204, fixed here before any run.
- **Reported:** L1 mean net R (and at 2x costs, and before costs); mean of the 200 E0
  replication means and their 2.5-97.5% range; one-sided p (share of E0 replication means at or
  above the L1 mean, as in `baselines.compare`); paired difference d (each L1 trade minus the
  mean of its own random trades) with a weekly block bootstrap 95% interval (the registered H1
  rule) and, as a sensitivity, a four-week block interval.

## 3. Reading (a consistency check, not a test)

The holdout has about 20 four-week blocks, below the 30-block method condition of
`docs/strategies/PREREG.md`, so this read **cannot confirm or reject H1**. It is reported as:

- **consistent with H1 not supported** if the one-sided p of the pooled L1 mean against E0 is
  at or above 0.05;
- **not consistent** if p < 0.05 (the rules beat random entry on the holdout). The paper then
  reports it as a discrepancy and draws no new conclusion from it.

Nothing is tuned, chosen or changed because of the result.

## 4. Power statement

From the walk-forward read (`docs/phase4/L1-M.md`): paired d has a weekly-block 95% interval of
half-width 0.073 R on 1,058 trades, an effective standard deviation of about 1.21 R per trade.
With about 198 holdout trades the standard error of d is about 0.086 R, so the smallest true
edge found 80% of the time at one-sided 5% is about **0.21 R per trade**, four times the smallest
edge worth having (0.05 R) and larger than any timing edge seen in this research. The most likely
outcome, stated in advance, is "consistent with H1 not supported", which adds little evidence.

## 5. Disclosure of prior exposure

- The holdout was read once before, on 2026-10-31, for the reference rules S1-S8, the management
  families and Addendum 1 (`docs/strategies/holdout.md`). **L1 has never been evaluated on it.**
- Counts only (no outcome) of L1 setups in the holdout were seen in `counts_L1.md` (P3 task 3).
- The team knows that L1 has no edge on 2012-2017 and 2018-2024-06 (H1, H2 not supported).

## 6. Bookkeeping

- `docs/phase3/TRIALS.md`: one line for this read (a consistency check of trial 3's rules on new
  data, not a new configuration; it does not change N = 26).
- Also logged there, as a bookkeeping line on results already read (not a trial): the deflated
  Sharpe ratio of E1 (walk-forward, all 1,058 trades) and of E2's accepted trades at N = 26 and
  N = 10 (`python -m app research paper-dsr`, `docs/phase4/dsr_paper.md`).
