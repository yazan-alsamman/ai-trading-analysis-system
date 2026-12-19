# TREND (INTRA-5 C+D TP2): wider stop on the same candidates (registered 2026-12-01, before any run)

User choice 2026-12-01 ("فكرة 1: stop أكبر"). Research only, new files; the live stack is not touched.

Why: COST-GATE (2026-11-28) showed TREND 2017-23 is ≈ +0.08R gross but pays ≈ 0.135R cost per trade on a 1 × H1 ATR stop.
A wider stop makes the cost a smaller share of R and gives the trade more room. Same $ risk per trade (sizing by %), so R per
risk is comparable across stops.

## Fixed parts (same as live)
Rows / candidates / features (intra5.FEAT), market at the next M1 open, exit 16:55 NY or 5 min before USD high news, FxPro Raw
costs, LightGBM PARAMS, 3 seeds mean, 12-month monthly walk-forward (same as the stored C+D scores), training label = no-target
net R clipped −1.2…4 (in units of the new stop), 5/day threshold from the previous 3 months, one side per minute, no cap.
Book outcome = TP2 net R (target 2 × the new stop), exactly as the live EA (TargetR 2).

## Variants
- REF = stop 1.0 × H1 ATR (stored intra5_scores_regens.npy + intra5_dev_tp2_r.npy).
- S15 = stop 1.5 × H1 ATR, labels and model rebuilt.
- S20 = stop 2.0 × H1 ATR, labels and model rebuilt.

## Decision rule (fixed now)
A variant replaces REF only if it beats REF on ret/DD AND daily Sharpe in BOTH 2017-04→2023 and 2024→end (TP2 R).
Information only (not a gate): 2017-23 total R (target: closer to 0 than REF's −624R), cost per trade in R, same-side open
positions. Two variants → a pass must also be checked on SWARM's logic before any live change, and needs the user's yes.
Note for small accounts: a 2 × stop halves the lot at the same risk %, so min-lot (0.01) skips get worse.
