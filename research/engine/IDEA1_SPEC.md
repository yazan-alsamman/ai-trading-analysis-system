# Idea 1: no P2 trade against an open P1 trade (written 2026-12-08 BEFORE the run)

- **Agreed with the user** as the only change considered before trial 12.
- **Code:** `research/engine/idea1.py`.
- **Output:** `out/idea1_result.txt`.
- **Base:** the final engine from stages 2–4 (plan v1.2):
  - P1 = trial-11 Y_C book;
  - P2 = best family per minute, session thresholds, S0+A0, per-session caps, live kill, E1 exit.

## Rule tested
- A P2 pick is dropped if, at its entry time, a P1 trade on the opposite side is open (P1 entry ≤ P2 entry < P1 exit).
- The pick is dropped **before** the P2 caps and kill. Freed slots can then be taken by later picks.

## Reported
1. **In the base engine's live P2 book:** the trades that were opposite an open P1 trade — count, mean R and win rate, for OLD 2019–23 and RECENT 2024–26.
2. **The same for P2 trades on the same side as an open P1 trade, and for P2 trades with no P1 open** (info).
3. **The full engine with the rule:** the stage-2 metric table, OLD and RECENT.

## Adopt the rule only if both hold
- **(a)** The base engine's opposite-to-P1 P2 trades have mean net R < 0 in OLD **and** in RECENT.
- **(b)** With the rule, the full-engine RECENT Sharpe is ≥ the base's − 0.05.

Otherwise the base engine stays unchanged.
