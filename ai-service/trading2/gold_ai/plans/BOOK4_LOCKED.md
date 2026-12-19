# The locked portfolio: BOOK4 v1 (the owner's decision, 2026-12-12)

**What's locked:** four engines on gold, with monthly equal-risk weights.
- Nothing here changes. **Any change = a new version with a new name**, and its old result isn't carried over to it.
- **The code and data files the portfolio depends on are fingerprinted** in `BOOK4_LOCK.json`. The runner `book4_forward.py` refuses to run if any of them changes.

## The four engines (as they were measured in `BOOK4_PLAN_v2.md` and `BOOK4_RISK_PLAN.md`)
1. **The no-target model (MODEL):**
   - the v1 candidates (POOL16 + DIP8 + X6 + r50_retouch + composite_macd, without COMPRESS), from `mp_data.raw_candidates`;
   - stop `atr125` inside the band, **no target**, closing at the end of the day;
   - label = R clipped to [−1.5, 3];
   - the v1 features (31) with `fam_recent20` / `pool_recent50` from the no-target outcomes;
   - **training every month:** LightGBM `mp_train.PARAMS` on the 12 months before the month (trades that closed before it starts), 3 seeds (1, 2, 3) averaged;
   - **selection:** prediction ≥ the 80th percentile of the training window's predictions, first come, at most 5 open.
2. **$50 (R50):**
   - all signals of `r50_retouch_S2T2` that pass `entries_ok`;
   - stop `atr125` in the band;
   - exit = half at the dynamic target + the rest trailing (partial);
   - a signal the model already took isn't counted twice.
3. **The zones (ZONES):** the locked zones v2 engine as it is (`ZONES_V2_LOCKED.md`, `zones_forward.py`).
4. **LEVELS:**
   - the P1 book from the research engine `research/engine` (trial 12);
   - **used through 2026-11 with the owner's permission (2026-12-12).**

## The weights (equal risk)
- **At the start of every month:**
  - each engine's weight = 1 / the standard deviation of its daily R over the 12 months before the month (days without trades = zero);
  - then the four weights are scaled so they sum to 4.
- **If an engine has fewer than 120 days of history** → all the weights are 1.
- The day = the trading day (`tday`).

## The reference result (reproduced by the runner before any use)
- **2024-07 → 2026-11:** daily Sharpe 1.71, total +299.2R (weighted), best 10 days 52%, max drawdown −72.3R.

## The health flags (set now, before any forward data)
- **For each engine:**
  - **WARN** if its last 6 months together lose (R/trade < 0);
  - **REVIEW** if its drawdown from its best point since 2024 is deeper than 1.5 × the worst it reached in 2024-01 → 2026-11.
- **For the portfolio:** **REVIEW** if its weighted drawdown is deeper than 1.5 × 72.3R = 108R.
- **WARN** = watch only. **REVIEW** = stop and discuss with the owner before the next month.

## The forward run (after the owner's go-ahead to use data after 2026-11-05)
- Every engine is regenerated on the new data with **the same code**.
- The only change allowed then is passing the data's date limit and its key (data access, not logic). It gets recorded as lock v1.1 with the reason.
- **What's ready now:** checking the lock, reproducing the reference result, and computing the weights and health flags.
- **Not built yet:** regenerating the four engines' trades on new data in a single command. This is done when the forward data opens.
