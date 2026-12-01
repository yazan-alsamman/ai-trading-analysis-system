# ORACLE-SKIP + oracle diagnostics (registered 2026-12-01, before results; user request)

Builds on SLTP-TRAIL (docs/SLTP_TRAIL.md): same trades, same checkpoints and action labels
(`data/processed/sltp_trail_<set>_{trades,cp}.parquet`).

## Idea 1 — ORACLE-SKIP: a fast-fail entry filter
**Label FAST_FAIL = 1** if (a) the trade hit its SL within 60 min of entry, or (b) the hindsight oracle's best single edit is
CLOSE at the 30- or 60-min checkpoint with gain > 0. Otherwise 0. The label uses the future only for TRAINING.
**Model:** LightGBM classifier at the signal bar on the 24 INTRA-5 context features + the template (initial SL in ATR, has TP),
3 seeds. Trained on TREND trades (A10/R2 and A15/NONE templates), walk-forward by year on the previous 36 months of trades
exited before the year. Scored 2019 → 2026-11. Applied to TREND (A10/R2), LEVELS (v1.2) and SWARM ($15/NONE).
**Rule:** skip a signal if its FAST_FAIL probability is above the 80th percentile of the previous year's out-of-sample TREND
predictions (≈ skip 20%). 10% and 30% are reported as sensitivity, not gated.
**Control R-SKIP:** same features and windows, LightGBM regression on final R (clipped −1.2…4), skip the lowest-predicted 20%
(same threshold method). This tells whether the oracle label adds anything beyond a plain R label.
**Placebo:** RANDOM-SKIP of the same number of trades per window, 200 draws → q95 of total R.
**Verdict per brain (test 2025-01 → 2026-11), on total R of the kept book (daily sums):**
PASS = kept total > KEEP-all and > RANDOM-SKIP q95, the skipped trades' daily R sum < 0 with t ≤ −2 (i.e. kept − all t ≥ 2),
gain in 2025 AND 2026, gain in design 2019–24 for TREND/LEVELS, and ORACLE-SKIP ≥ R-SKIP.
PROBATION = all except t ≥ 2. FAIL otherwise. If ORACLE-SKIP passes but is below R-SKIP → "skipping helps, the oracle label adds nothing".
Caveat: TREND and SWARM entries were already chosen by models of the same context; a second filter on the same features usually
adds little (history: stacking filters).

## Idea 2 — horizon curve (diagnostic, no gate)
A limited oracle that sees only the next h minutes: at each checkpoint it compares the actions by their value h minutes later
(realised if closed/stopped, else marked to market at c + h) and takes the first edit that beats KEEP by ≥ 0.05R; then holds to
the normal exit. h = 1, 5, 15, 30, 60, 240 min, and the full oracle. Reported: R per trade and % of the full-oracle gain kept,
per brain, 2025–26 (TREND also 2019–24).

## Idea 3 — where the oracle's gain comes from (diagnostic, no gate)
Share of the full oracle's gain by action, by checkpoint, by the trade's normal exit reason (SL / TP / forced), by NY hour band,
and by brain. Fast-fail rate and the KEEP R of fast-fail vs other trades.

Files: scripts/oracle_skip.py → reports/oracle_skip.md.
