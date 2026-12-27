# INTRA-F TP-HEADS — a per-trade target chosen by a model (registered 2026-11-29, before any result; user request)
**Question:** can a model give each INTRA-F trade its own take-profit, so that only trades with no fat tail get a target?
Prior: Phase C (4 heads, best predicted exit) lost total R (780 vs 890); targets cut the right tail (Phase A, C, M8, INTRA-5 mgmt).

**Picks are unchanged:** the arm F book (INTRA-F-6 FIX + 8 consensus features, TOP-7, $15 stop) chooses WHICH trades; this test
decides only each picked trade's EXIT.
**Heads:** NONE (no target, = the book) and TP 1 / 1.5 / 2 / 3 / 5 R ($15 stop; 16:55 NY / news exit). Labels simulated on the
same rows (FxPro Raw). Per family × head: C+D regression (3 seeds, net R clipped −1.2…4, previous 12 months, rows exited before
the month), on the arm F features.
**Rule per picked trade:** take the head with the highest predicted R, but a target is used ONLY if its prediction beats NONE's
by ≥ +0.05R; otherwise no target.
**Design 2025-04 → 12** (scored 2025-01 → 12): PASS if the portfolio (book × 0.25 + INTRA-5 × 0.5 + v1.2) has a higher Sharpe AND
ret/DD than the arm F book (NONE for all). Reported: share of trades given each target, R by head, by H1-ATR band.
**Only if PASS:** ONE 2026 run (scored 2025-01 → 2026-11, traded 2026-01 → 11-05), same rule. No change after a result.
Files: scripts/intraf_tpheads.py → reports/intraf_tpheads_<window>.md.

### Design result (2026-11-29) — reports/intraf_tpheads_design.md → PASSES by a hair → the one 2026 run follows
Portfolio Sharpe 3.531 → 3.545, ret/DD 9.550 → 9.559 (+1.7R on 2,756 trades). Targets on 15% of trades (TP5 7.7%, TP3 5.7%,
TP2 1.4%). Cosmetic bug fixed before the 2026 run: the ATR-band table used `B.head` (a pandas method) → share printed as 1.

### 2026 result (one run) — reports/intraf_tpheads_test.md → **FAILS**, no target stays
R 0.297 → 0.282, portfolio Sharpe 3.179 → 3.135, ret/DD 6.85 → 6.71. Targets on 31% of trades (TP5 17%, TP3 13.5%); TP3 trades
would have made +0.427 without a target and made +0.286 with it. The 2025 pass (+0.014 Sharpe) was noise.
