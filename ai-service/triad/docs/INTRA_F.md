# INTRA-F — pre-registrations (plan: docs/INTRA_F_PLAN.md)

## Phase A — feasibility map (registered 2026-11-28, before any result)
Question: under which conditions known at entry does a FIXED-DOLLAR stop of $10 / $15 / $20 survive (not stopped out by noise
before the move pays)?

**Rows:** INTRA-5 candidates (data/processed/intra5_rows.parquet: PULLBACK + v1.2 LEVEL breaks), both sides as rows.

**Design window only:** entries 2025-07-01 → 2025-12-31. 2026 is not looked at in Phase A.

**Labels** (`tsr.backtest.simulate`, GOLD_FXPRO_RAW, market at the next M1 open, R = net ÷ the $ stop), 3 stops × 4 exits:
- stop $10 / $15 / $20;
- exit NONE (16:55 NY, or 5 min before a USD high-impact release);
- exit TP2;
- exit TP3;
- exit TIME120 (120-min time exit + the same hard exits).

Gross R = net R + the trade's cost ÷ stop.

**Conditions** (known at the signal close; bucket edges fixed now):
1. `stop_atr` = $stop ÷ H1 ATR: < 0.7 / 0.7–1 / 1–1.5 / ≥ 1.5.
2. `noise` = M5 ATR(14) of the last completed M5 bar ÷ $stop: < 0.15 / 0.15–0.3 / ≥ 0.3.
3. `inv` = invalidation distance: side-signed distance from the close to the last-15-min opposite extreme (the low for a
   buy, the high for a sell) ÷ $stop: ≤ 0.5 / 0.5–1 / > 1. ≤ 1 means the stop sits beyond a real recent extreme.
4. `session`: ASIA (18:00–02:00 NY) / LDN (02:00–08:00) / NY (08:00–16:50).
5. `vol_q`: the day's 01:59 range-forecast quintile (data/processed/quiet_fade_forecast.parquet, trailing quintile).
   Defined for rows at 02:00 NY or later; "n/a" before that.
6. `trig`: with / against the trigger side.
7. `ctype`: PULLBACK / LEVEL.

**Cells:** every single condition and every pair of conditions, for each of the 12 (stop, exit) labels.

**Measured:**
- n;
- rows per trading day;
- gross R and net R;
- t of net R;
- P(stopped before +1R).

**BRANCH RULE:**
- A cell is VIABLE if: gross R ≥ +0.05, net R > 0, net t ≥ 2.0, and ≥ 10 rows per trading day.
- If no cell is viable → STOP (a $10–20 stop does not fit gold's current noise; small accounts run v1.2 only).
- If viable cells exist → the best 2–3 DISTINCT branches (ranked by net R × √(rows/day)) go to Phase B. That is at most one per
  condition family, recorded here before Phase B is designed.
- The number of cells looked at is reported (multiple-looks caveat).

Files: scripts/intra_f_a_map.py → reports/intra_f_a_map.md.

### Phase A result (2026-11-28) — formal GO, concentration warning
- Branch rule met: 89 viable cells. Branches chosen by the rule (one per family, by net R × √rows/day), all with exit NONE:
  B1 stop_atr < 0.7 @ $15 (+0.348R, 10.8 rows/day); B2 noise ≥ 0.3 @ $15 (+0.170R, 28.8/day); B3 inv 0.5–1 @ $10 (+0.149R, 17.2/day).
- Exits: only NONE (hold to 16:55) is positive (all rows @ $15: +0.045, t 3.6); TP2 / TP3 / TIME120 ≈ 0 or negative → the
  same fat-tail lesson as INTRA-5.
- Descriptive check after the run (design window only): B1 is 1,306 of 1,710 rows in OCTOBER 2025 (+0.50; Nov −0.02, Dec −0.19),
  and its gain is almost all shorts (+0.73 vs longs −0.03) = one event (the late-Oct 2025 drop). B2 is carried by Oct (+0.26)
  and Dec (+0.20), with Jul–Sep negative or flat. With-trigger = against-trigger in B2 (+0.170 both) → the edge is the
  convexity of a tight stop with no target in a trending/high-volatility month, not direction picking.
- Flaw in the Phase A rule: no month-concentration test. Proposed for Phase B (to be agreed before it runs): a branch counts
  only if no single month gives > 50% of its net R, and P-SIDE (random side) must be beaten.

## Phase A2 — candidate-source tournament (registered 2026-11-28, before any result)
Question (user): are INTRA-5's two sources (PULLBACK, LEVEL) the right places to look, or do other moments give the model
better picks? INTRA-5 picks AGAINST its trigger 47% of the time and those trades still earn (+0.15R), so the trigger may be only a
timing point.

**Same machine for every family:**
- rows = both sides of each candidate;
- C+D: 3 LightGBM regressions (PARAMS, seeds 0/1/2) on net R clipped to [−1.2, 4];
- monthly training on the previous 12 months, using only rows that exited before the test month; skip a month with < 2,000 rows;
- threshold = 5 picks per trading day from the previous 3 months' out-of-sample scores;
- one side per minute.

**Template (INTRA-F):**
- stop $15 fixed, no target;
- exit at 16:55 NY, or 5 min before a USD high-impact release;
- market at the next M1 open; FxPro Raw. R = net ÷ $15.

**Data:**
- candidates built for 2024-01 → 2025-12 only;
- scored months 2025-04 → 2025-12; the first three only feed the threshold;
- **TEST = 2025-07 → 2025-12** (the Phase A design window). 2026 is not looked at.

**Features (all families):**
- `tsr.intra5.CTX`, `side`, `with_trigger`;
- stop_atr = 15 ÷ H1 ATR;
- M5 ATR ÷ 15;
- invalidation distance (to the 15-min opposite extreme) ÷ 15;
- minutes since the 18:00 open;
- POOLED only: the family flags.

**Families** (M1 closes, 30 min after 18:00 NY → 16:50 NY):

| family | moment | trigger side |
|---|---|---|
| PULLBACK | INTRA-5 pullback (60-min move ≥ 0.3 ATR, 15-min same way, 5-min against; 15-min cool-down) | with the 60-min move |
| LEVEL | first close-through of PD/PW/ASIA/H4/ROUND (v1.2 breaks) | break direction |
| TIMEGRID | every bar closing on the quarter hour, no condition | sign of the last 15 min |
| DAYEXT | close above the trading day's previous high (below its low); 15-min cool-down per side | break direction |
| SESSION | closes at 03:15, 08:45, 09:45 NY (15 min after London open, US data, NY cash open) | sign of the last 15 min |
| COMPRESS | a close outside the high/low of the previous 60 min when that 60-min range ≤ 0.6 × H1 ATR; 60-min cool-down | break direction |
| IMPULSE | a completed M5 bar with range ≥ 1.5 × M5 ATR(14) and body ≥ 60% of its range | candle direction |
| NEAR-INV | LEVEL breaks with the close ≤ $10 from the level, plus PULLBACKs whose 5-min pullback extreme is ≤ $12 from the close | as the parent |
| POOLED | the union of all of the above (one row per minute & side) | — |

**Measured on TEST:**
- per family: picks/day, R, t;
- P-SIDE and P-PICK (20 seeds, q95);
- R by month and the largest month's share of the total R;
- daily corr with INTRA-5 `intra5_cd_tp2_R`.

**Rules:**
- A family is USEFUL if: R > both placebos' q95, t ≥ 2, and no single month > 50% of its total net R.
- "MOMENTS DON'T MATTER" if TIMEGRID's R ≥ (the best of PULLBACK / LEVEL) − 0.02.
- Phase B is built on the USEFUL families (or on POOLED if it beats every single family).
- If none is USEFUL → STOP INTRA-F.

Files: scripts/intra_f_a2_build.py, scripts/intra_f_a2_model.py → reports/intra_f_a2.md.

### Phase A2 result (2026-11-28) — reports/intra_f_a2.md
- USEFUL (beat both placebos, t ≥ 2, no month > 50%): PULLBACK +0.185 (7.5/day), LEVEL +0.226 (5.7/day), DAYEXT +0.234
  (5.0/day, no losing month), COMPRESS +0.148 (4.2/day), IMPULSE +0.256 (6.2/day). Not useful: TIMEGRID +0.301 (Dec carries
  68%), NEAR-INV +0.235 (Dec 51%), POOLED +0.219 (85% one month, Nov −0.44), SESSION (too few rows to train).
- Rule result: "moments don't matter" (TIMEGRID ≥ best trigger − 0.02). But the random-side placebo median is high in this
  window (TIMEGRID +0.22, PULLBACK +0.10) → most of the gain is WHEN to be in the market with a $15 stop and no target
  (H2-2025 trend regime), not which side. Direction skill (R − P-SIDE median): DAYEXT +0.21, LEVEL +0.19, NEAR-INV +0.14,
  IMPULSE +0.13, COMPRESS +0.11, PULLBACK +0.09, TIMEGRID +0.08 → breakout-type moments carry the real side information.
- Daily corr with INTRA-5 0.16–0.35. One 6-month window, one regime; 2026 untouched.

## Phase B — combining the five useful sources (registered 2026-11-28, before any result)
Families (rows from Phase A2, unchanged): DAYEXT, LEVEL, IMPULSE, COMPRESS, PULLBACK. Same C+D machine, same $15 / no-target template.

**Methods:**
- **SEPARATE:** one C+D model per family, each with its own 5-per-day threshold; book = the union of the five selections, one
  side per minute (the higher score wins a conflict).
- **JOINT-10 / JOINT-25:** one C+D model on the union of the five families' minutes (family flags as features), with a threshold
  of 10 / 25 picks per day.

**Windows:**
- **MAIN** = 2025-07 → 2025-12 (the Phase A2 window, so there is a selection-bias caveat);
- **ROBUST** = 2025-04 → 2025-06 (a different volatility regime: $15 ≈ 1.1–2.6 H1 ATR). Scoring starts 2025-01; months
  without 3 earlier scored months are not traded.
- 2026 is still untouched.

**Measured:**
- picks/day, R, t;
- P-SIDE / P-PICK (20 seeds) q95 and medians;
- direction skill = R − P-SIDE median;
- R by month and the largest month's share;
- daily corr with INTRA-5;
- descriptive only (not gated): max concurrent positions, worst day R, max DD R.

**PASS (per method):**
- MAIN: R > both placebo q95, t ≥ 2, max month share ≤ 0.5, direction skill ≥ +0.05;
- ROBUST: R > 0.

If several methods pass → the one with the highest MAIN total R goes to Phase C (exit heads). If none passes → Phase C uses
DAYEXT and LEVEL as separate books (the two with the most direction skill in A2).

Files: scripts/intra_f_b.py → reports/intra_f_b.md.

### Phase B result (2026-11-28) — reports/intra_f_b.md
- **SEPARATE PASSES** (one C+D model per family, 5 picks/day each, union, one side per minute): MAIN 2025-07→12 26.5 picks/day,
  +0.213R (t 9.1), placebo q95 +0.10 / +0.08, direction skill +0.133, largest month 30%, worst month +0.013 (no losing month);
  ROBUST 2025-04→06 +0.202R (t 6.2). Mix: PULLBACK 28%, IMPULSE 23%, LEVEL 19%, DAYEXT 16%, COMPRESS 14%. Corr INTRA-5 0.33.
- JOINT-10 / JOINT-25 fail (month concentration, ROBUST weak: +0.03 / +0.07, June −0.31) → one shared model is worse than
  per-source models, same as POOLED in A2.
- Descriptive risk (no gate, user decision): stacking is extreme — up to 75 positions open at once, worst day −59R, max DD −156R
  in 6 months (at $15 per R on 0.01 lot: −$885 day, −$2,340 DD). Position caps will change WHICH trades are taken, so they
  must be tested as part of the system before any small-account use.

## Phase B2 — open-position caps on the SEPARATE book (registered 2026-11-28, before any result)
The same SEPARATE picks (Phase B), the same windows: MAIN 2025-07 → 12 and ROBUST 2025-04 → 06.

**Cap rule:** walk the picks in entry order (ties: higher score first). A pick is taken only if fewer than CAP positions are
still open at its entry (a position counts as open until its exit bar). Picks that are skipped are not re-tried.

**CAP:** none / 20 / 10 / 5 / 3.

**Reported per cap and window:**
- trades/day, R, t, total R;
- worst day R and max DD R;
- return ÷ DD;
- dollars at 0.01 lot ($15 per R);
- worst day and max DD as % of $3,000 and $4,000 accounts.

**Rule:** a cap is VIABLE for a small account if R ≥ +0.10 with t ≥ 2 in BOTH windows. Descriptive otherwise; the bot inputs are
chosen later by the user.

Files: scripts/intra_f_caps.py → reports/intra_f_caps.md (also saves data/processed/intra_f_sep_book.parquet).

### Phase B2 result (2026-11-28) — reports/intra_f_caps.md
- R per trade MAIN / ROBUST: none +0.21 / +0.20; cap 20 +0.16 / +0.21; cap 10 +0.10 / +0.21 (VIABLE, barely); cap 5 +0.03 / +0.18;
  cap 3 −0.01 / +0.20 → caps 5 and 3 NOT viable. In the trend window (MAIN) the late stacked trades carry the edge — the same
  lesson as INTRA-5 and v1.2.
- Account view at 0.01 lot ($15/R), MAIN 6 months: none +$13.3k, max DD −$2,343; cap 20 +$8.1k / −$1,931; cap 10 +$3.7k / −$1,114
  (37% of $3k, 28% of $4k, ~11% of $10k); worst day cap 10 −$367 (12% of $3k).
- Reading: a $3–4k account cannot carry this book at a comfortable DD; cap 10 on ~$8–10k, or no cap on ~$15k+, keeps the DD
  near 11–16% of equity. 2026 still untouched.

## Phase C — exit heads, no cap (registered 2026-11-28, before any result; user: no position cap)
**Base:** the SEPARATE book (5 families, a C+D model per family, 5 picks/day each, union, one side per minute).

**Exits** (labels on the Phase A2 rows; $15 stop; 16:55 NY / news hard exit):
- NONE;
- TP2 (target $30);
- TP3 (target $45);
- TIME120 (exit after 120 min).

**C-MULTI:**
- per family, one C+D model (3 seeds, same training rules) PER exit = 4 heads;
- each row's score = the highest of its 4 predicted R, and it trades with that exit;
- the same 5/day threshold on that score, union, one side per minute.

**Baseline:** SEPARATE with exit NONE (Phase B, reproduced in the same run).

**Windows:** MAIN 2025-07 → 12 and ROBUST 2025-04 → 06. 2026 is untouched.

**Measured:**
- picks/day, R, t, total R;
- P-SIDE (same minute and exit, other side) and P-PICK q95;
- skill;
- month share;
- worst day and max DD (descriptive);
- the share of each exit chosen.

**C-MULTI REPLACES NONE only if all of these hold:**
- MAIN total R ≥ the baseline's and MAIN R ≥ the baseline's;
- skill ≥ +0.05;
- max month share ≤ 0.5;
- ROBUST R > 0;
- MAIN max DD not worse than the baseline's by more than 10%.

Otherwise exit NONE stays.

Files: scripts/intra_f_c.py → reports/intra_f_c.md.

### Phase C result (2026-11-28) — reports/intra_f_c.md → exit NONE STAYS
- C-MULTI (4 exit heads, best predicted exit): MAIN +0.180R (t 8.2), total 780R vs baseline NONE +0.213R, 890R → fails the
  "total R ≥ baseline" rule. It is slightly smoother (skill +0.152 vs +0.133, max DD −135R vs −156R, ROBUST +0.21 vs +0.20) but
  earns less. Exits chosen: NONE 55% (+0.28), TP3 29% (+0.06), TP2 14% (+0.07), TIME120 3% (+0.05) → targets again cut the fat
  right tail (INTRA-5 / v1.2 lesson).

## Phase D — stress tests on 2025 before the 2026 test (registered 2026-11-28, before any result)
The frozen spec: SEPARATE, 5 families, $15 stop, no target, no cap. The picks come from data/processed/intra_f_sep_book.parquet.
Windows: MAIN 2025-07 → 12 and ROBUST 2025-04 → 06. 2026 is untouched.

1. **COST:** the same picks re-simulated with STANDARD costs (no commission, spread + $0.22, as `factory_common.STD`) and with
   Raw costs at 2× spread. PASS = STANDARD: MAIN R ≥ +0.10 AND ROBUST R > 0.
2. **DELAY:** entry 1 and 2 M1 bars later than the research entry (same $15 stop from the new entry, same forced exit).
   PASS = +1 bar: MAIN R ≥ +0.10 AND ROBUST R > 0.
3. **SEEDS:** the whole SEPARATE selection re-run with LightGBM seeds 3/4/5 instead of 0/1/2. PASS = MAIN R ≥ +0.15 AND
   ROBUST R > 0. The share of picks shared with the 0/1/2 book is reported.

**All three must PASS before the 2026 test.**

**Volatility rule for the 2026 test (decided now, before 2026):** the PRIMARY spec has no stop_atr rule (it never triggered
in 2025, so it is untested); the "stop_atr < 0.5 → no entry" variant is reported as secondary information only.

Files: scripts/intra_f_d.py → reports/intra_f_d.md.

### Phase D result (2026-11-28) — reports/intra_f_d.md → ALL PASS
MAIN / ROBUST R: research +0.213 / +0.202; STANDARD costs +0.204 / +0.195; Raw spread ×2 +0.200 / +0.190; entry +1 bar
+0.207 / +0.203; +2 bars +0.200 / +0.207; seeds 3/4/5 +0.209 / +0.200 (93% of picks shared). The result is not a cost,
timing or seed artifact. 2026 test allowed (primary spec without the stop_atr rule).

## Phase D2 — a final selection layer for small accounts (registered 2026-11-28, before any result)
Base: the per-family C+D scores of the SEPARATE spec (seeds 0/1/2; the same models). Template: $15 stop, no target.

**Variants:**
- **TOP-7:** every candidate row of the five families carries its family model's score; when a minute is in several families,
  its highest score is used. Each month, the threshold is the score quantile giving 7 picks per trading day over the previous
  3 months' out-of-sample scores. One side per minute. No new model.
- **CONSENSUS:** keep a SEPARATE pick only if another SEPARATE pick from a DIFFERENT family, on the SAME side, was made at the
  same minute or in the 30 minutes before it (causal). No new model.

**Windows:** MAIN 2025-07 → 12 and ROBUST 2025-04 → 06. 2026 is untouched.

**Measured (also for SEPARATE as the reference):**
- picks/day, R, t, total R;
- P-SIDE q95 and skill;
- largest month share;
- max positions open;
- worst day and max DD in R, in $ at 0.01 lot ($15/R), and as % of $3,000 / $4,000.

**A variant becomes a 2026 candidate (for small accounts) if:**
- MAIN R ≥ SEPARATE's MAIN R, with t ≥ 2;
- skill ≥ +0.05;
- largest month share ≤ 0.5;
- ROBUST R > 0.

Drawdown is reported, not gated (user decision). If both qualify, both go to 2026 as pre-registered candidates next to
SEPARATE (the primary).

Files: scripts/intra_f_d2.py → reports/intra_f_d2.md (+ data/processed/intra_f_sep_scores.parquet).

### Phase D2 result (2026-11-28) — reports/intra_f_d2.md → BOTH are 2026 candidates
| book (MAIN 2025-07→12) | picks/day | R | t | total R | skill | max open | worst day | max DD | ret/DD |
|---|---|---|---|---|---|---|---|---|---|
| SEPARATE | 26.5 | +0.213 | 9.1 | 890 | +0.13 | 75 | −59R | −156R | 5.7 |
| TOP-7 | 10.9 | +0.374 | 9.3 | 647 | +0.27 | 63 | −47R | −95R | 6.8 |
| CONSENSUS | 13.7 | +0.336 | 9.8 | 728 | +0.27 | 55 | −49R | −83R | 8.8 |
ROBUST (2025-04→06): SEPARATE +0.202, TOP-7 +0.302, CONSENSUS +0.203 (April = 75% of its total).
- The final layer doubles the direction skill and cuts the DD by 40–47% for 18–27% less total R. TOP-7 gives ≈ 11/day, not 7:
  the threshold comes from the previous months and the trend months score high (stacking remains: up to 63 open).
- Small-account view (0.01 lot, MAIN): DD −$1,240 to −$1,427 = 31–36% of $4k; worst day −$700 to −$730 = 23–24% of $3k.

## Phase E — the one-shot 2026 test (registered 2026-11-28, before any 2026 result)
**Candidates** (frozen specs, $15 stop, no target, no cap, 16:55 NY / news exit, FxPro Raw):
- **SEPARATE** (primary): 5 per-family C+D models, 5 picks/day each, union, one side per minute.
- **TOP-7:** the best family score per (minute, side), 7 picks/day threshold.
- **CONSENSUS:** SEPARATE picks confirmed by another family on the same side within the previous 30 minutes.

**Data:**
- the Phase A2 build re-run for 2024-01 → 2026-11-27 (identical code, so the 2024–25 rows are unchanged);
- scoring 2025-10 → 2026-11 (monthly, previous 12 months, training rows exited before the test month, seeds 0/1/2);
- TEST = 2026-01 → 2026-11, run once.

**PASS (per candidate):**
1. R > 0 with t ≥ 2;
2. R > both the P-SIDE and P-PICK q95 (20 seeds);
3. no single month > 50% of the total R.

**Reported:**
- R by month (and the number of positive months);
- daily corr with INTRA-5 (to 11-26) and v1.2 (to 11-05);
- max open, worst day and max DD in R and in $ at 0.01 lot.

**Secondary (not gated):** SEPARATE with the "stop_atr < 0.5 → no entry" rule.

No change after the result. Files: scripts/intra_f_e.py → reports/intra_f_e.md.

### Phase E result — 2026-01 → 2026-11, one run (reports/intra_f_e.md)
| book | picks/day | R | t | total R | skill | +months | corr INTRA-5 | max DD | ret/DD | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| SEPARATE | 22.4 | +0.089 | 4.1 | 562 | +0.07 | 6/11 | 0.57 | −298R | 1.9 | PASS |
| **TOP-7** | 7.4 | **+0.189** | 4.9 | 393 | **+0.19** | 7/11 | 0.61 | −129R | **3.0** | **PASS** |
| CONSENSUS | 11.1 | +0.094 | 3.0 | 295 | +0.10 | 7/11 | 0.55 | −196R | 1.5 | FAIL (Aug = 62%) |
| SEPARATE + stop_atr rule (secondary) | 21.1 | +0.111 | 5.0 | 661 | +0.09 | 7/11 | 0.56 | −251R | 2.6 | — |
- About half of the 2025 edge (SEPARATE +0.21 → +0.09; TOP-7 +0.37 → +0.19). March 2026 (ATR $33) is the worst month for every book.
  Jan–Jun is flat or negative and Aug–Sep carry the year, the same shape as INTRA-5 in 2026.
- **Correlation with INTRA-5 0.55–0.61** → in 2026 INTRA-F is a small-stop cousin of INTRA-5, NOT a diversifier (corr v1.2 ≈ 0).
- At 0.01 lot ($15/R): TOP-7 +$5,890 / max DD −$1,938 (≈ 48% of $4k); SEPARATE +$8,434 / −$4,475.
- MT5: mql5_intraf/INTRAF_Bridge.mq5 (a separate copy of INTRA5_Bridge, fixed-lot input, magic 550020, IF_/IFX_ names),
  compiled 0 errors / 0 warnings in both terminals. Tester files: Common\Files\intraf_signals_hist_{separate,top7,consensus}.csv.
  No live signal service yet (only needed if the user adopts INTRA-F).

## Phase H — INTRA-F on the older years (registered 2026-11-28, descriptive, no gate; user question)
**Rows:** the frozen spec on all years. The A2/E build is extended to 2016-01 → 2026-11-27 (same code).

**Two stop variants**, each with its own labels and models:
- **H-$15:** the literal $15 stop. In 2017–23 that is 3–7 H1 ATR, which makes it a different trade.
- **H-ATR:** stop = 0.9 × H1 ATR, about what $15 has been since 2025-11. This keeps the logic's stop size steady over the years.

**Machine:** SEPARATE and TOP-7, scored monthly 2017-01 → 2026-11 (previous 12 months, training rows exited before the test
month, seeds 0/1/2, 5 picks/day per family / 7/day).

**Reported by year:**
- picks/day, R, t, total R;
- max DD (R);
- daily corr with INTRA-5.

2025–26 repeats the earlier phases (a consistency check: the numbers should be close to Phases B and E, not identical,
because the training windows now start earlier).

Files: scripts/intra_f_h_build.py, scripts/intra_f_h.py → reports/intra_f_h.md.

### Phase H result (2026-11-28) — reports/intra_f_h.md (descriptive)
| R per trade | 2017-23 | 2024 | 2025 | 2026 | all 2017-26 |
|---|---|---|---|---|---|
| SEPARATE $15 | −0.026 (6 of 7 years < 0) | +0.020 | +0.182 | +0.092 | +0.013 |
| TOP-7 $15 | −0.016 (2020–21 > 0) | +0.020 | +0.299 | +0.188 | +0.047 |
| SEPARATE 0.9 ATR | −0.104 (only 2020 > 0) | +0.039 | +0.205 | +0.074 | −0.038 |
| TOP-7 0.9 ATR | −0.093 | +0.021 | +0.330 | +0.116 | −0.012 |
- INTRA-F is a REGIME strategy: it earns in 2025–26 (high gold volatility and trend) and loses in 2017–23 under both stop
  definitions. Same profile as INTRA-5 (C+D 2017-23 −0.012) and SWING-D. With the literal $15 stop the old-year losses are small
  only because $15 was 3–7 ATR then (trades barely move in R); with the same relative stop (0.9 ATR) 2017-23 loses −0.10R/trade.
- Consistency check: 2025–26 matches Phases B/E (SEPARATE 2025 +0.18, 2026 +0.09; TOP-7 2026 +0.19).
- Corr with INTRA-5 0.35–0.80 across years.

## Phase A3 — candidate-source tournament, round 2 (registered 2026-11-28, before any result)
**Same machine and template as A2:**
- a C+D model per family (3 seeds, previous 12 months, training rows exited before the test month, 5 picks/day);
- $15 stop, no target, 16:55 / news exit.

**Rows:** built 2024-01 → 2025-12 only. MAIN = 2025-07 → 12, ROBUST = 2025-04 → 06. 2026 is NOT used. It was already seen in
Phase E, so the only clean test left is a forward demo.

**New families** (M1 closes, 30 min after 18:00 NY → 16:50 NY):

| family | moment | trigger side |
|---|---|---|
| PREVBAR | first close beyond the previous completed H1 candle's high/low within the current hour (per side) | break direction |
| HTFEXT | close beyond the running high/low of the trading WEEK or of the calendar MONTH (previous bars); 60-min cool-down per side | break direction |
| SESSBRK | first close beyond the London range (02:00–08:00 NY) after 08:00, and beyond the first NY hour (09:30–10:30) after 10:30; per side and day | break direction |
| REFPX | close crossing today's 18:00 open, the 08:00 NY price, the week's open, or yesterday's 16:54 close; 30-min cool-down per reference and side | cross direction |
| SECOND-PUSH | close beyond the day's running high (low) when the day pulled back ≥ 0.5 H1 ATR from that high (low) since it was set; 15-min cool-down | break direction |
| POSTNEWS | bars closing 5 and 15 min after a USD high-impact release | sign of the move since the release |
| MA-TURN | at a completed M15 bar: the slope sign of the M15 EMA20 flips, or EMA20 crosses EMA50 | new slope / cross direction |

**Rules:**
- A family is USEFUL if: R > both placebos' q95 (P-SIDE, P-PICK), t ≥ 2, no month > 50% of its total R, skill
  (R − P-SIDE median) ≥ +0.05, and ROBUST R > 0. Families with fewer than 2,000 training rows are not trained.
- **EXTENSION (only if ≥ 1 new family is USEFUL):** SEPARATE-5 vs SEPARATE-5 + the useful new families, and TOP-7 vs TOP-7-EXT
  (the same 7/day). An extension is ADOPTED if, on MAIN: total R ≥ base, R ≥ base − 0.01, skill ≥ +0.05, month share ≤ 0.5;
  and ROBUST R ≥ base ROBUST R − 0.02.

Files: scripts/intra_f_a3_build.py, scripts/intra_f_a3.py → reports/intra_f_a3.md.

### Phase A3 result (2026-11-28) — reports/intra_f_a3.md
- **PREVBAR USEFUL** (break of the previous H1 candle): 6.4 picks/day, +0.249R (t 5.1), skill +0.16, worst month +0.04,
  ROBUST +0.156, corr INTRA-5 0.26. Not useful: REFPX +0.045 (one month > 100%, skill −0.02), SECOND-PUSH −0.030, MA-TURN
  +0.126 (skill +0.03, one month 78%). HTFEXT, SESSBRK, POSTNEWS: too few rows to train a monthly model (≈ 3/day).
- Breakout moments carry the direction information once more; reference-price crosses, MA turns and post-news moments do not.
- **Extension ADOPTED for both books** (5 families + PREVBAR = 6):
  SEPARATE MAIN +0.217R, 1,051R (base +0.213, 890R), ROBUST +0.201 (base +0.202);
  TOP-7 MAIN +0.397R, 714R (base +0.374, 647R), skill +0.29, ROBUST +0.286 (base +0.302, within the −0.02 tolerance).
- New spec: INTRA-F-6 (DAYEXT, LEVEL, IMPULSE, COMPRESS, PULLBACK, PREVBAR). No clean holdout is left (2026 was seen in
  Phase E) → only a forward demo can validate the change.

## Phase E2 — INTRA-F-6 on 2026, INFORMATION ONLY (user request, 2026-11-28)
2026 was already seen in Phase E, so this run is NOT a test and no decision rests on it. Same code as Phase E, with the six
families (+ PREVBAR; its rows come from the A3 build extended to 2026-11-27). SEPARATE-6 and TOP-7-6 are compared with the Phase E
five-family numbers. Files: scripts/intra_f_a3e_build.py, scripts/intra_f_e2.py → reports/intra_f_e2.md.

### Phase E2 result (information only; 2026 already seen) — reports/intra_f_e2.md
| 2026 | 5 families (Phase E) | 6 families (+ PREVBAR) |
|---|---|---|
| SEPARATE R / total / DD / ret/DD | +0.089 / 562R / −298R / 1.9 | +0.104 / 751R / −332R / 2.3 |
| TOP-7 R / total / DD / ret/DD | +0.189 / 393R / −129R / 3.0 | +0.213 / 434R / −113R / 3.8 |
| CONSENSUS R / total | +0.094 / 295R (fail) | +0.132 / 552R (passes its rule) |
PREVBAR helps in 2026 too, in the same direction as in 2025. Corr with INTRA-5 is unchanged (≈ 0.57–0.59); March 2026 is still
the worst month. TOP-7-6 at 0.01 lot: ≈ +$6,500, max DD ≈ −$1,700.

## Phase G — daily / weekly loss stops on TOP-7-6 (registered 2026-11-28, before any result; user question)
**Book:** TOP-7 with six families ($15, no target, no cap).
- 2025-04 → 12: rebuilt with the A3-merged rows, the same code as Phase A3 EXT;
- 2026: the Phase E2 book (information only).

**Rule simulated** (as the EA would apply it, using closed trades): a pick is SKIPPED if, at its entry time, the closed-trade
P&L of the current trading day (week) is ≤ −X R. Open positions are not closed.
- **DAILY:** X = 3, 5, 8 R.
- **WEEKLY:** X = 8, 12, 20 R.
- Trading day = 18:00 NY roll; week = Monday–Friday of trading days.

**ACCEPTABLE (user's rule):** total R ≥ 90% of the no-stop book AND max DD (R) smaller than the no-stop book, in BOTH 2025 and
2026.

**Also reported:**
- trades skipped;
- the longest losing streak;
- the worst week;
- max DD in $ at 0.01 lot.

Files: scripts/intra_f_g.py → reports/intra_f_g.md.

### Phase G result (2026-11-28) — reports/intra_f_g.md → NO stop is acceptable
- DAILY −3/−5/−8R: 2025 keeps only 56–67% of the profit AND the max DD gets 12–20% LARGER (losing streaks grow to 92–94 trades);
  in 2026 they keep 76–86% of the profit, with a DD from −26% to +22%.
- WEEKLY −8/−12/−20R: 2025 keeps 102–105% of the profit, DD −4% to +8%; 2026 keeps only 54–69%, DD −27% to +10%.
- No rule meets "≥ 90% of profit AND a smaller DD" in both years. The longest losing streak barely moves (55–94 trades), because
  the drawdowns are spread over weeks (Jan–Mar 2026), not concentrated in single days. The same lesson as v1.2's day-loss guards
  and INTRA-5's 3-month switch: stopping after losses cuts the trend days that follow.

## Phase S — each of the six sources alone (registered 2026-11-28, descriptive, no gate; user question)
Rows: the E2-merged rows (2024-01 → 2026-11). $15 stop, no target, 16:55 / news exit.

Three levels per source:
1. **RAW:** every candidate on its trigger side (one per minute), with no filter.
2. **SIMPLE:** RAW, keeping only candidates whose trigger side agrees with the H4 EMA20 slope (`slope_h4` > 0 on the trigger row).
3. **MODEL:** the family's own C+D model (3 seeds, previous 12 months, training rows exited before the test month) with 5 picks/day.
   Scored 2025-01 → 2026-11, traded 2025-04 → 2026-11.

**Windows:** 2024 (RAW / SIMPLE only), 2025-04 → 12, 2026 (information only: 2026 was already seen).

**Reported:** trades/day, R, t, total R, max DD (daily, R), return ÷ DD, and $ at 0.01 lot.

Files: scripts/intra_f_s.py → reports/intra_f_s.md.

### Phase S result (2026-11-28) — reports/intra_f_s.md (descriptive)
R per trade, RAW / SIMPLE (H4 trend) / MODEL (AI 5/day):
| source | 2024 RAW / SIMPLE | 2025-04→12 RAW / SIMPLE / MODEL | 2026 RAW / SIMPLE / MODEL (info) |
|---|---|---|---|
| DAYEXT | +0.040 / +0.069 | +0.060 / +0.123 / +0.184 | +0.091 / +0.074 / +0.078 |
| LEVEL | −0.009 / +0.023 | +0.029 / +0.053 / +0.225 | −0.002 / +0.018 / +0.038 |
| IMPULSE | +0.010 / +0.030 | +0.073 / +0.141 / +0.214 | +0.008 / −0.005 / +0.014 |
| COMPRESS | +0.010 / +0.019 | +0.063 / +0.090 / +0.125 | +0.037 / +0.032 / +0.010 |
| PULLBACK | −0.001 / +0.019 | +0.094 / +0.120 / +0.233 | +0.038 / +0.060 / +0.285 |
| PREVBAR | −0.001 / +0.016 | +0.065 / +0.097 / +0.217 | +0.029 / +0.037 / +0.196 |
- RAW (no filter) is ≈ 0 in 2024 and 2026 for every source except DAYEXT, the only one positive RAW in all three windows
  (2024 t 2.8, ≈ 9 trades/day). 2025 lifts every RAW source (the regime).
- The simple H4-trend filter roughly doubles R in 2024–25 but not in 2026.
- The model adds the most in 2025 (+0.13 to +0.20 over RAW). In 2026 only PULLBACK (+0.285) and PREVBAR (+0.196) models
  stay strong; the DAYEXT / LEVEL / IMPULSE / COMPRESS models fall to ≈ 0–0.08. The best source changes from year to year,
  which is why combining six sources (TOP-7) is steadier than any single one.

### Correlations between the six sources (2026-11-28) — reports/intra_f_corr.md (descriptive)
- Daily-R correlation, MODEL books: average 0.53 in 2025-04→12 (0.30–0.74) and 0.48 in 2026 (0.19–0.67). RAW: 0.64–0.66
  (up to 0.90 for PULLBACK–PREVBAR).
- The picks hardly overlap (0–20% of the same minute & side), yet the days move together: every source rides the same
  intraday trend. Six sources at ρ ≈ 0.5 ≈ 1.7 independent books (n / (1 + (n − 1)ρ)).
- COMPRESS is the least tied (0.19–0.48); IMPULSE–PREVBAR and PULLBACK–PREVBAR are the most (0.62–0.74).
- Corr with INTRA-5: MODEL 0.17–0.30 (2025), 0.27–0.55 (2026); RAW only 0.05–0.19 → the models pull every source toward
  INTRA-5's trend context.

## Phase L — other "lenses" on the same six sources (registered 2026-11-28, before any result; user idea)
**Goal:** books chosen from the SAME candidates by models that cannot simply learn trend context, so their days are less tied to
the trend books, for a more diversified portfolio.

**Rows:** E2-merged (six families, 2024-01 → 2026-11).
**Machine:** a C+D model per family (3 seeds, previous 12 months, training rows exited before the test month) → TOP-7 selection
(the best family score per minute and side, 7/day threshold from the previous 3 months). Scored 2025-01 → 2026-11, traded
2025-04 → 2026-11.

**Base:** TOP-7-6 with all features and exit NONE, rebuilt in the same run.

**Lenses:**
- **L1 NO-TREND** (exit NONE). Features limited to: hour, mins, vol_regime, m1_vs_h1_atr, h1_vs_d1_atr, day_range_rel,
  tickvol_rel, spread_rel, ahead_1, behind_1, ahead_2, behind_2, rng_15, rng_60, stop_atr, noise, inv, mins_open.
  Dropped: side, with_trigger, day_move, prev_day_ret, trend_h1, trend_h4, slope_h4, mom_15/60/240, pos_in_prev_day,
  candle_body.
- **L2 SHORT** (all features). Label = the 120-minute time-exit R ($15 stop, the same 16:55 / news hard exit).
- **L1+L2:** the L1 features with the L2 label.

**Design window:** 2025-04 → 12. 2026 is information only.

**A lens PASSES (design window) if all of these hold:**
1. R > 0 with t ≥ 2, R > both placebo q95 (P-SIDE = the other side at the same minute with the same exit; P-PICK = random
   rows from the same month), and no month > 50% of its total R;
2. daily corr with the base TOP-7 ≤ 0.30;
3. base + lens (1:1 in R) has a higher return ÷ max DD than the base alone.

Files: scripts/intra_f_l.py → reports/intra_f_l.md.

### Phase L result (2026-11-28) — reports/intra_f_l.md → NO lens passes
| design 2025-04→12 | R | t | corr with BASE | ret/DD BASE + lens (BASE 9.43) |
|---|---|---|---|---|
| BASE TOP-7-6 | +0.358 | 11.1 | 1 | — |
| L1 NO-TREND | +0.149 | 4.5 | 0.63 ✗ | 9.90 |
| L2 SHORT 120 min | +0.053 | 3.2 | 0.54 ✗ | 10.24 |
| L1+L2 | −0.016 | −1.0 ✗ | 0.18 | 8.64 |
2026 (info): L1 +0.03, L2 0.00, L1+L2 +0.025 (BASE +0.213).
- The pattern is exactly the trade-off we feared. Whatever stays profitable stays correlated with the trend book (0.54–0.63:
  the candidates themselves are breakout moments, and level-distance features still carry trend). The one lens that becomes
  uncorrelated (L1+L2, 0.18) has no edge. On these candidates the profit IS the intraday trend; diversification must come from
  different candidates or markets, not from different models on the same candidates.

## Phase N — neutral moments + fixed symmetric targets (registered 2026-11-28, before any result; user hypothesis)
**Hypothesis (user):** the open target and the breakout-only candidates are what pushed every model to trend; with neutral
moments and limited targets a NON-trend edge might appear.

**Candidates:** TIMEGRID: every M1 bar closing on the quarter hour, 30 min after 18:00 → 16:50 NY, both sides
(E2-merged rows, 2024-01 → 2026-11).

**Labels** ($15 stop, market at the next open, 120-min time cap, 16:55 NY / news hard exit, FxPro Raw):
- **N1:** TP 1R ($15).
- **N1.5:** TP 1.5R ($22.50).

**Model:** C+D (3 seeds, all features, previous 12 months, training rows exited before the test month). Selection: 7
picks/day threshold from the previous 3 months, one side per minute. Scored 2025-01 → 2026-11, traded 2025-04 → 2026-11.

**Base for correlation:** TOP-7-6 (rebuilt with the Phase L code, exit NONE).

**PASS (design window 2025-04 → 12), all of these:**
1. R > 0 with t ≥ 2;
2. R > both placebo q95 (P-SIDE with the same label, P-PICK);
3. no month > 50% of its total R;
4. daily corr with the base ≤ 0.30;
5. base + N (1:1 in R) has a higher return ÷ max DD than the base.

2026 is information only. If neither N1 nor N1.5 passes → conclusion: no intraday gold edge outside the trend with this
machinery.

Files: scripts/intra_f_n.py → reports/intra_f_n.md.

### Phase N result (2026-11-28) — reports/intra_f_n.md → FAIL (the user's hypothesis is tested; no non-trend edge)
- Design 2025-04→12: N1 (TP 1R) −0.005R (t −0.3, win 48.7% vs break-even ≈ 50% + costs), corr with base 0.42;
  N1.5 (TP 1.5R) −0.019R (t −1.3, win 46.2% vs ≈ 40%), corr 0.35. Both are below or at the placebos, and both lower the base's
  ret/DD (9.43 → 8.78 / 8.10).
- 2026 (info): N1 +0.038R (t 2.3, corr 0.29), N1.5 +0.029R → small and only in the year already seen; not a basis for anything.
- Conclusion: with neutral moments and limited symmetric targets the model finds no edge, and what little it picks still leans on
  the trend (corr 0.35–0.42). It is not the open target that "forces" trend: on gold intraday there is no other edge for this
  machinery to find. Same as FLOW-T, the burst scalps and the fixed-target reversion tests.

## Phase M — INTRA-F-6 on the other markets (registered 2026-11-28, before any result; user request)
**Markets** (`tsr.costs.INSTRUMENTS` costs and round levels):
- EURUSD, GBPUSD, USDJPY, USDCAD, USDCHF, XAGUSD, NAS100;
- BTC left out (the user dropped bitcoin earlier).

**Data:** dev files only (to 2026-01-09). The lockboxes are NOT touched. FX 2026 is still clean; silver / NAS100 2026 were used
before.

**Adaptation (identical logic, market units):**
- stop = 0.9 × the median H1 ATR of the previous 250 trading days, recomputed at each month start and fixed within the month.
  This is gold's $15 ≈ 0.9 ATR, expressed in each market's units, and it stays a "fixed stop" within the month;
- no target; 16:55 NY / USD-news hard exit; the market's own round levels;
- six families (PULLBACK, LEVEL, IMPULSE, COMPRESS, DAYEXT, PREVBAR) with the same definitions in ATR units.

**Machine:** a C+D model per family (3 seeds, previous 12 months, training rows exited before the test month).
- **SEPARATE:** 5/day per family.
- **TOP-7.**
- Rows 2024-01 → 2025-12; scored 2025-01 → 12; **TEST = 2025-04 → 12.**

**A market PASSES (TOP-7 or SEPARATE)** if: R > 0 with t ≥ 2, R > both placebo q95 (P-SIDE, P-PICK), no month > 50%, and
skill ≥ +0.05.

**Reported:**
- daily corr with gold's SEPARATE-6 (data/processed/intra_f_family_books.parquet) and with INTRA-5;
- trades/day, max DD.

**Next step:** PASSING FX markets → a one-shot 2026 lockbox test, ONLY with the user's approval.

Files: scripts/intra_f_mm.py (per market) → reports/intra_f_mm.md.

### Phase M result (2026-11-28) — reports/intra_f_mm.md → NO market passes; lockboxes untouched
TOP-7 / SEPARATE R per trade, TEST 2025-04 → 12 (gold: +0.358 / ≈ +0.21):
EURUSD −0.096 / −0.120 · GBPUSD −0.138 / −0.113 · USDJPY **+0.139 (t 3.6, skill +0.085, but one month = 58%)** / +0.026 ·
USDCAD −0.052 / −0.119 · USDCHF −0.380 / −0.296 · XAGUSD −0.412 / −0.368 · NAS100 −0.136 / −0.099.
- RAW trigger side: FX −0.18 to −0.23R, silver −0.32R, NAS100 −0.07R. A stop of 0.9 H1 ATR is ≈ 10 FX pips, so the spread and
  commission alone cost ≈ 0.1–0.2R. Silver's spread is worse still. There is no gross trend edge large enough to pay for that.
- Only USDJPY TOP-7 is positive (corr with gold ≈ −0.07, so it would be independent), but it fails the month-concentration
  rule (58%) and its SEPARATE book is ≈ 0 → not a candidate. It is noted as a watch-only near-miss, NOT a lockbox candidate.
- INTRA-F's edge is gold-specific (gold's 2024–26 trend regime with a low cost ÷ ATR). It matches the earlier findings: FX
  breakouts have no edge, and NAS100 needs its own model / template. The FX 2026 lockboxes remain CLEAN.

## Phase F — INTRA-F-6 FIX spec for the forward test (registered 2026-11-28; user decision; basis: reports/intra_f6_dd.md, post-hoc)
The fixes come from a post-hoc study of data already seen (2025-04 → 2026-11). They are NOT validated; only a forward demo can
validate them. Frozen spec for the forward test (the stop rule may be replaced ONLY by the Phase STOP winner below):
1. **Book:** TOP-7-6 (six families, a C+D model per family, best family score per minute & side, 7/day threshold from the previous
   3 months, one side per minute), no target, 16:55 NY / news hard exit.
2. **Volatility skip:** no entry when stop ÷ H1 ATR < 0.6 (with $15: H1 ATR > $25).
3. **News fix:** no entry when the next USD high-impact release is ≤ 5 min after the signal bar's close (today these rows are
   "exited" before entry).
4. **Portfolio:** run with v1.2 at equal volatility, 50/50: v1.2 risk per trade ≈ 4 × the INTRA-F risk per trade (post-hoc
   2025-04 → 2026-11: ret/DD 7.95 → 10.0, Sharpe 2.07 → 2.63).
**Forward review:** at 3 months or 300 INTRA-F trades. KEEP if INTRA-F R > 0 and the combined ret/DD ≥ INTRA-F alone. KILL INTRA-F at
a 25% equity DD of its own allocation.

## Phase STOP — an adaptive stop capped at $20 (registered 2026-11-28, before any result; user request)
**Question:** does a stop that follows volatility (not above $20) work better across ATR levels than a fixed $15?

**Rows:** E2-merged (six families, 2024-01 → 2026-11), both sides. The labels are re-simulated for each variant (market at the
next M1 open, no target, 16:55 / news exit, FxPro Raw). R = net ÷ that row's stop. The stop-based features (stop_atr, noise, inv)
are recomputed with each variant's stop.

**Variants** (A = H1 ATR at the signal):
- **F15:** $15 fixed (base);
- **F20:** $20 fixed;
- **A0.6 / A0.8 / A1.0:** stop = clip(k × A, $6, $20).

**Common to all variants:** the Phase F skip (stop ÷ A < 0.6) and the news fix.

**Machine:** per variant, the same TOP-7-6 build (C+D per family, 3 seeds, previous 12 months, training rows exited before the
test month). Scored 2025-01 → 2026-11, traded 2025-04 → 2026-11.

**Measured (by 2025-04→12 and 2026, and by H1 ATR band < $10 / $10–15 / $15–20 / > $20):**
- trades/day, R, t, total R;
- skill (R − P-SIDE median, 20 seeds);
- max DD and ret/DD (daily, in R, i.e. equal $ risk per trade);
- $ at 0.01 lot (fixed lot: $ = R × stop), with max DD and worst day;
- ret/DD of the 50/50 equal-vol mix with v1.2.

**WINNER rule:**
- score = the lower of the 2025 and 2026 ret/DD (R units);
- a variant replaces F15 only if its score ≥ F15's score × 1.10, its R > 0 in BOTH windows, and its R in every ATR band with
  ≥ 300 trades is ≥ F15's R in that band − 0.05;
- otherwise F15 stays.

2026 was seen before, so this is a selection, not a clean test; the forward demo is the test.

Files: scripts/intra_f_stop.py → reports/intra_f_stop.md.

### Phase STOP result (2026-11-28) — reports/intra_f_stop.md → **F15 STAYS** (no adaptive stop wins)
| ret/DD (R) | 2025-04→12 | 2026 | score (min) |
|---|---|---|---|
| F15 (+ skip + news fix) | 9.45 | 5.09 | 5.09 |
| F20 | 8.54 | 2.03 | 2.03 |
| A0.6 clip($6–20) | 8.10 | 2.46 | 2.46 |
| A0.8 | 3.30 | 2.34 | 2.34 |
| A1.0 | 3.61 | 1.94 | 1.94 |
- No variant reaches F15 × 1.10. A0.6 has the best R in the < $10 and > $20 ATR bands and the best 2025 R (+0.50, avg stop $7.7,
  $ DD half of F15) but a much deeper 2026 DD (−157R vs −111R). F20 is worse everywhere. The wider/ATR stops lose the convexity.
- The Phase F skip + news fix applied BEFORE training (F15 here) beats the old book: 2026 ret/DD 3.50 → 4.75, Sharpe 1.80 → 2.31
  (2025 unchanged); with v1.2 50/50 equal-vol: max DD −111R → −77R, Sharpe 2.64 → 3.01 (2025-04 → 2026-11-05).
- CORRECTION to reports/intra_f6_dd.md daily figures: its dd2–dd6 day index dropped Sunday-evening entries (427 trades, +612R).
  Trade-level findings stand; corrected daily numbers are above. NOTE: Sunday-evening (18:00 NY open) picks = 416 trades,
  +1.47R/trade (2025 +2.02, 2026 +0.54) ≈ 43% of the book's R → a concentration to watch in the forward test.

### Sunday-evening check (2026-11-28, descriptive, F15 book from Phase STOP)
- 424 picks on 56 Sundays (19:00–24:00 NY), +1.46R/trade, but only 46% of Sundays are positive and the top 5 Sundays = 77% of
  the Sunday R (2025-12-21 alone: 36 longs, +164R, median hold 20 h). Without those 5 days: +0.47R.
- NOT a cost/fill artifact: median spread $0.17–0.19 ≈ 0.01R.
- It is mostly long hold-time convexity in a bull year: random-side median +0.47 (q95 +0.60), always-long +1.20; the model is
  above both (+1.46), so some skill is there too. 2025 Sunday picks 73% long, 2026 56%.
- Book without Sunday evening: 2025 998R → 462R (+0.19R/trade); 2026 563R → 480R (+0.27R/trade). 2026 does not depend on it.
- Mon–Thu evening picks are unstable (2025 −0.07, 2026 +0.61; without their top-5 days −0.08).
- Forward-test consequence: judge INTRA-F on an expectation of ≈ +0.2R/trade (not +0.37), and report Sunday-evening picks as a
  separate line. No rule change (post-hoc); a per-evening pick cap is a candidate for a future pre-registered test.

### Phase F live build (2026-11-28) — docs/INTRAF_LIVE.md
src/tsr/intraf.py + scripts/intraf_train_live.py + scripts/run_intraf.py (EA: mql5_intraf/INTRAF_Bridge.mq5). Parity
(scripts/intraf_parity.py, research data, 2026-11): candidates 9,672 = 9,672 (all six families identical); daily-ATR features
differ slightly (120-day live window warm-up, same as INTRA-5); picks 114 live vs 111 research, 108 common (Jaccard 0.92);
bar-by-bar = batch on 2026-11-18 (50 = 50) → no look-ahead. Not started yet: the user runs it on a demo account.
