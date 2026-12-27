# SLTP-TRAIL — learn the hindsight "oracle" stop edits from what is known DURING the trade (registered 2026-12-01, before results)

**User request:** (1) try SL 1.5 × H1 ATR / no TP on SWARM and LEVELS; (2) "use the oracle after the entry to edit the stops".

## Part 1 — A15/NONE on each brain
LEVELS v1.2 already IS A15/NONE (docs/SYSTEM_SPEC.md §3), so its book is the A15/NONE result; reported next to A10/NONE,
A10/R2 and $15/NONE on the same entries. SWARM: A15/NONE vs its own $15/NONE (and A10/R2) on the arm F picks 2025-04 → 2026-11.
Reported, not gated (one more fixed-exit comparison on seen data → at most a probation idea).

## Part 2 — ORACLE-TRAIL
The oracle (best edit in hindsight) cannot be used live because it needs the future. What CAN be done is to learn, from
the past, which edit the oracle would have made, using only information at the decision bar, then test that on unseen years.
- **Checkpoints:** every 30 min after entry, up to 4 h (8), only while the trade is still open. Decide at the bar close, act at
  the next bar's open. **One edit per trade** (the first checkpoint where the model asks for one), then hold to the normal exit.
- **Actions:** KEEP · BE (SL to the entry fill) · TRAIL-SW15 (SL just beyond the last confirmed M15 swing behind price, +0.1 ATR,
  only if tighter than the current SL) · TIGHT-0.5 (SL = close ∓ 0.5 × H1 ATR, only if tighter) · CLOSE (market exit now).
  TP unchanged. R always on the PLANNED risk fixed at entry (FxPro Raw costs).
- **Inputs at the checkpoint:** open R, MFE and MAE so far (R), minutes in trade, minutes to forced exit, current SL distance,
  distance to the M15 swing behind, the action's new SL distance (ATR), template (initial SL in ATR, has TP), the 24 INTRA-5
  context features recomputed at the checkpoint. No balance.
- **Model:** LightGBM regression of R(action) − R(KEEP), clipped ±3, 3 seeds, trained on TREND entries under two templates
  (A10/R2 and A15/NONE), walk-forward by year on the previous 36 months (trades exited before the year). Scored 2019 → 2026-11.
  Edit only if the best predicted gain ≥ +0.05R.
- **Applied to:** TREND (A10/R2), LEVELS (v1.2 book, A15/NONE, w = 1/2 kept), SWARM ($15/NONE, initial SL in ATR = 15 ÷ ATR).
- **Baselines/placebos:** KEEP (the brain as is) · RANDOM-EDIT (same trades edited, same checkpoint, random action; and a fully
  random checkpoint+action at the same edit rate; 200 draws → q95) · FLIP (TREND entries with the opposite side) ·
  ORACLE-TRAIL (hindsight best single edit, upper bound only).
- **Verdict per brain (test 2025-01 → 2026-11):** PASS = MODEL > KEEP, > RANDOM q95 (both), daily paired t ≥ 2, gain > 0 in 2025 AND
  2026, and (TREND/LEVELS) gain > 0 in design 2019–24. PROBATION = everything except t ≥ 2. Otherwise FAIL.
- History stated now: BE/trailing (Phase 3e), M8, LIVE-EXIT (FLIP/EXIT-MODEL/GIVEBACK), SLOW-RESCUE all failed. Expect FAIL;
  the new part is the oracle-labelled multi-action choice with structure trailing.

Files: scripts/sltp_trail.py → reports/sltp_trail.md.
