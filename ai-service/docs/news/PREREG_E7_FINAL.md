# E7 model on the 2026 cTrader final test (registration)

**Status: written 2026-12-02; Part 2 and Fadi's review changes 2026-12-04; for Fadi's signature. Nothing in this text has been computed. No 2026
price, outcome or feature value has been read; the power count in §6 uses calendar and bar
timestamps only.** Part 2 (F3, F4: the five-minute model) added 2026-12-04, before Fadi's
review and before any read; nothing in it has been computed either.
Author: Yazan (with Claude). Reviewer: Fadi. Follows `PREREG_NEWS_REVISED.md` (approved at
`a9df605`), its Addendum 1 (E7), and the registered run of 2026-12-02 (`docs/news/result.md`,
original `run_result.json` SHA-256 `951661c1…2735f23`). Fadi agreed in principle on 2026-12-02
under five conditions; each is answered below (§1 to §8 and the checklist at the end).

## 1. Question

**F1 (primary).** The E7 model (QL on stage A + the four E7 features) forecasts the 60-minute
reaction size (y_60) of gold to scheduled US news better than B2, the best baseline of the
registered run, on the 2026 cTrader data, which nobody has read.

**F2 (secondary).** The E7 model is better than E1's stage A QL on the same clusters.

Reported beside them (§9 of the main registration): E1's QL against B2, coverage, per-lead losses.
Direction is not forecast; no trade is simulated. Nothing is served from this result without a
separate decision by Fadi (§10).

Context, stated before the read: on 2024-01-01 to 2026-01-09 the E7 model (0.13528) did not beat B2
(0.13490); E7's gain was against stage A (−0.0018). F1 therefore asks for more than E7 showed.

## 2. Data

- **Test bars:** backend `candles_1m`, symbol XAUUSD, source cTrader (FxPro), bars with
  ts from 2026-01-12 00:00 UTC to the **end date D** (§6), exported once by a read-only query.
  Fadi's 2026 lockbox files and the INZO MT5 lockbox are not used.
- **Bid-bar check (defined now, run on the export before any feature):** all rows must carry the
  same `source`; the export must state the price side the feed records; if the feed records bid,
  pass. If it records mid or ask, the test still runs (y and every feature are scale-free log
  ratios) and the side is reported. Bars with `spread` missing on more than 10% of rows: `spread_p`
  is set to the training median for every test cluster (both QL models), and this is reported.
- **Calendar:** the same MT5 calendar file as the registered run (SHA-256 `b5b8e04f…f65e8`), rows
  from 2026-01-10 up to D. Clusters as §4 of the main registration (USD importance 3, same lead
  priority, same overlap rule). Events after the calendar's last USD actual (2026-11-10 in the current
  file) have no z; D is set no later than that date unless a newer calendar file is frozen first.
- **FRED:** GVZCLS and DGS2 downloaded once after D, before the read; their SHA-256 and download time
  are written in the freeze record (§5).
- **G3 on cTrader bars:** the registered rule unchanged: at most one missing minute in
  [t0 − 60m, t0 + 60m) and all 21 bars in [t0 − 10m, t0 + 10m]. Sparse days (median within-day gap
  ≥ 30 minutes) are dropped first. Exclusions counted per month.

## 3. Features (frozen)

Exactly the registered stage A features (§5.2) and the four E7 features with their flags (Addendum
1, `news_e7.py`: `gvz_log`, `gvz_chg5`, `gvz_missing`, `ust2y_vol20`, `ust2y_missing`,
`lead_absz_3` with `lead_absz_missing`, using the G4-applied z). For the test clusters:

- price-based stage A features (hour RV, previous New York day RV, ATR(14, 15m), spread) come from
  the cTrader bars;
- the lead's past median y_60 uses all training outcomes to 2026-01-09 (INZO) plus cTrader outcomes
  whose 60-minute window closed before t0;
- M3 uses the coefficients fitted on days before 2026-01-10; its daily inputs for 2026 days come from
  15-minute bars built from the cTrader 1-minute bars (known at 02:00 New York, else missing, as
  registered).

The source change (INZO MT5 for training, FxPro cTrader for the test) affects every model alike and
is reported; no feature is rescaled for it.

## 4. Models (frozen before the read)

- **E7 model:** QL, stage A + E7, CQR to 60% nominal 20-80 coverage (§6 of the main registration).
- **E1's QL:** QL, stage A, same CQR.
- **B2:** OLS on B1's past median and the hour RV, residual quantiles (unchanged).
- All three are refitted once on every usable cluster from 2012-01-01 to 2026-01-09 (the build of the
  registered run). QL's L1 penalty is chosen by the registered inner CV on that refit; the chosen
  penalty, the conformal shift, the coefficients and a hash of each fitted model are written to the
  freeze record before the read.

## 5. Freeze record (written and committed before the read)

`docs/news/final_freeze.json`: code commit; calendar SHA-256; FRED files SHA-256 (their
`modified_utc` is the file time in the worktree at the freeze, i.e. the checkout time, not the
download time; the files were downloaded in a browser on 2026-12-04, about 13:35 UTC); D; the 2026
counts of §6 from the calendar only (no timestamp export was used at the freeze, so no export hash
is recorded); for each model the L1 penalty, conformal shift and a **fingerprint**: the SHA-256 of
its training predictions rounded to 1e-10, which changes whenever any coefficient changes (it
replaces the coefficient-vector hash first written here). The read refuses unless the code under
`ai-service/app/research` is identical to the freeze's code commit and the worktree is clean, and
unless the refitted models reproduce every fingerprint. Fadi reviews this file; the read starts
only after his reply.

## 6. Power (from timestamps only)

Counted on 2026-12-02 from the calendar and the `candles_1m` timestamps only (read-only query
[`power_count_2026.sql`](power_count_2026.sql), committed as run, approved by Yazan; no price column selected), 2026-01-12 to 2026-11-10:

| | Count |
| --- | --- |
| Bars (source `fxpro_ctrader`, symbol `XAU/USD`), 2026-01-11 23:00 to 2026-11-11 23:59 UTC | 298,279 |
| Sparse days (median gap ≥ 30 min) | 0 |
| Clusters (USD importance 3) | 259 |
| With a 60-minute overlap (no y_60) | 32 |
| G3 failures (no bars: 2026-03-21 Saturday; 2026-04-03 Good Friday ×3, one with overlap) | 4 |
| **Usable for y_60** | **224** |
| **Four-week blocks with a usable cluster** | **12** |

Usable clusters per month (Jan to Nov 10): 18, 23, 23, 23, 20, 21, 23, 20, 24, 21, 8.
`spread` is missing on 93.97% of the bars, so the spread rule of §2 applies; with every window
complete this suggests most bars were backfilled from cTrader history rather than captured live,
which the bid-bar check must settle (§2).

MDE (one-sided 5%, 80% power, four-week blocks), from the spread of the block-mean loss differences
in the registered run (2024-01-01 to 2026-01-09, 27 blocks): F1 (E7 model − B2) per-block SD ≈ 0.0140
(taken from E1's QL − B2, the closest measured pair), F2 (E7 − stage A) ≈ 0.0037. With K blocks,
MDE = 2.49 × SD / √K. With K = 12: **F1 MDE 0.0101, F2 MDE 0.0026**, both above E7's 0.0018.
Blocks needed for an MDE of 0.0018: F1 about 376 (decades: F1 cannot be powered for an effect of
E7's size), F2 about 26 (late 2027 at the current rate).

Decision on timing (to be agreed with Fadi before the read): (a) read once at D = 2026-11-10 and
report any non-pass as **inconclusive** (the MDEs are well above the effect sizes seen), or (b) wait
for more live data until F2's MDE is at or below 0.0018 (about K = 26, late 2027), then read once.
F1 against B2 stays primary as Fadi asked, but on this power a non-pass of F1 says nothing; only a
pass would be informative. **Decided by Fadi on 2026-12-04: (a)**, read once now with D = 2026-11-10
(F1 cannot be powered at any horizon, F2 would need until late 2027, F3 is close to 80% power).

## 7. Evaluation

- Statistic: mean pinball loss on y_60 over the three quantiles, per cluster; difference
  (candidate − comparison); one-sided 4-week block bootstrap (`decide.block_ids`, origin 2018-01-01),
  10,000 resamples, seed 20261203.
- **F1 passes** if the E7 model's mean loss is below B2's and the Holm-adjusted p over F1 and F2
  is below 0.05. **F2** with the same rule. (Holm over both, as `news_final.read` does; Fadi's
  review of 2026-12-10.)
- Reported: coverage of each QL model (registered band 55-65%), loss per month and per lead event,
  E1's QL − B2, G3 exclusions, the spread rule if used. **B2's coverage**, overall and per lead
  event, beside the QL models' coverage.
- **The bid-bar check is reported explicitly**: the price side the feed records, and whether the
  2026 bars are backfilled cTrader history or live capture (spread is missing on 94% of them),
  with the evidence used to decide it.
- A non-pass with MDE above 0.0018 is reported as inconclusive, not as evidence against E7.

## 8. Data use

- The `candles_1m` export is read once, by one run of the committed code, after the freeze record is
  committed and Fadi has replied. A rerun only after a dated addendum (bug fix), logged as a new look.
- The power count reads timestamps only; no price column is selected by that query.
- **`candles_1m` after D (from 2026-11-11) stays unread for news research.** It is kept as a fresh
  test for a possible confirmatory F2 registration. No loss of any news model is computed on live
  data after D (the B2 display of P2.7 shows forecasts, not losses).

## 9. Reported with it

Per-lead losses, monthly losses, coverage per month, the timestamp count, the source change.

## 10. Serving

Nothing is served from F1 or F2 without a separate decision from Fadi.

## Part 2: the five-minute model (F3, F4), added 2026-12-04

Added by Yazan (with Claude) on 2026-12-04, before Fadi has reviewed or signed this text and before
any 2026 price has been read. Motivation, stated now: in the registered run the strongest result was
E4 (reported, decides nothing): stage C against stage B on the E4 target, −0.0085 (95% −0.0106 to
−0.0065), p 0.0001, 1,410 clusters (walk-forward 2018-01 to 2024-06). Part 1 asks about the forecast
before the release, where B2 is hard to beat. Part 2 asks whether the forecast made **5 minutes
after the release** holds up on unseen data, because that is the forecast a user would see on the
platform after NFP or CPI. Sizes only; no direction is forecast.

### P2.1 Questions

- **F3 (primary of Part 2).** The registered stage C model (QL, §5.4 of the main registration:
  stage B features plus log range and log absolute move of the first five minutes) forecasts the E4
  target (log range over [t0 + 5m, t0 + 60m) / P) better than stage B of the same family. This is
  E4 repeated, unchanged, on the 2026 cTrader data.
- **F4 (secondary).** Stage C beats **BC**, a simple baseline defined now: OLS of the E4 target on
  the first-five-minute log range and B1's value (the lead's past median y_60), with the residual
  quantiles 0.2 / 0.5 / 0.8 of the training fit added to the prediction (as B2). BC exists so that
  stage C is also measured against something a reviewer could compute by hand.

Holm over F3 and F4 (a separate family from F1 and F2).

### P2.2 Data and clusters

The same export, calendar, G3 rule and bid-bar check as Part 1 (§2). Clusters: the Part 1 usable
set (no 60-minute overlap, G3 pass) restricted, as in E4, to clusters with a valid z for the lead
(G4 applied, at least 8 earlier surprises) and all five stage C input bars present. Because the
G3 rule already requires every bar in [t0 − 10m, t0 + 10m], the five input bars are present for
every G3 pass. The z-valid count is taken from the calendar file only (actual and forecast columns,
no price) and written into the freeze record before the read. Estimate, stated now: E4 used 1,410
of the walk-forward clusters, about 60% of them, which gives roughly 130 to 140 of the 224 usable
2026 clusters.

### P2.3 Models (frozen before the read)

- **Stage B QL** and **stage C QL**: the E2 family (QL), features of §5.3 and §5.4 of the main
  registration, unchanged, target `y_e4`, CQR to 60% nominal coverage, L1 penalty by the registered
  inner CV.
- **BC**: as defined in F4, fitted by OLS, no penalty.
- All three refitted once on every cluster from 2012-01-01 to 2026-01-09 with a valid `y_e4`
  (as E4's training rows); penalties, conformal shifts and coefficient hashes go into
  `final_freeze.json` (§5) with Part 1's models.

### P2.4 Power (estimated now; recomputed from the calendar count before the read)

The registered run does not store E4's per-block differences, so the block SD is estimated from its
confidence interval: half-width 0.0020 over about 84 four-week blocks gives a block-mean SD of about
0.0096 at about 17 clusters per block. With about 11 clusters per block in 2026 the SD scales to about
0.012. With K = 12 blocks: **F3 MDE ≈ 2.49 × 0.012 / √12 ≈ 0.0086**, close to E4's measured gain of
0.0085. If the 2026 effect equals E4's, power for F3 is therefore close to 80% (somewhat less after
Holm over two tests and with fewer z-valid clusters than estimated): a pass is informative, a
non-pass is reported as inconclusive. F4's MDE cannot be estimated (BC was not run before); it is
reported with its interval. The freeze record replaces these estimates with the count from the
calendar.

### P2.5 Evaluation

As §7: mean pinball loss over the three quantiles, per cluster, on `y_e4`; difference (stage C −
comparison); one-sided four-week block bootstrap, 10,000 resamples, seed 20261204. **F3 passes** if
stage C's mean loss is below stage B's with Holm-adjusted p < 0.05; **F4** with the same rule against
BC. Reported: coverage of stage C (registered band 55-65%), loss per month and per lead, the dollar
width of the 20-80 band for NFP, CPI and FOMC clusters (for display only). As in §7, **a non-pass of
F3 or F4 is reported as inconclusive**, not as evidence against stage C.

### P2.6 Data use and serving

The same single read as Part 1 (§8): Parts 1 and 2 are scored by one run of the committed code. Nothing
is served from F3 or F4 without a separate decision from Fadi. **Serving stage C needs both F3 and F4
to pass** (Fadi, 2026-12-04: F4 against BC is the question that matters for serving, since stage B
adds nothing over stage A per E2). If both pass and Fadi approves, the served forecast would be stage
C at t0 + 5 minutes, shown as a range for the rest of the hour, with its coverage stated.

### P2.7 B2 as a displayed pre-release estimate (product decision, agreed in principle 2026-12-04)

Fadi agreed in principle to show B2 before each USD importance-3 release, as a product decision
outside §11 of the main registration (which serves only passing stages). Conditions, all before it is
shown: (1) a dated addendum to §11 of `PREREG_NEWS_REVISED.md` serving B2 as a **descriptive
baseline**, not as a model that passed (Addendum 2 there); (2) it starts only **after the single
read**, showing B2's coverage measured on cTrader 2026, not on INZO; (3) any lead event whose 2026
coverage is outside 45-65% is hidden or flagged; (4) a frozen B2 version with a hash in
`final_freeze.json`, labelled as a size estimate with no direction.

## Fadi's conditions (2026-12-02) and where they are met

1. Power first: §6 (count from timestamps only; MDE; timing choice before the read).
2. Primary against B2, stage A secondary: §1, §7.
3. Everything frozen before the read: §3, §4, §5.
4. One read, E1's QL, the E7 model and B2 together, G3 and the bid-bar check defined first: §2, §4, §8.
5. Nothing served without his decision: §10.

The same five conditions apply to Part 2: power before the read (P2.4), a simple baseline (F4,
BC), everything frozen in the same record (P2.3), the same single read (P2.6), no serving without
his decision (P2.6).

## Fadi's review of 2026-12-04 and where it is met

1. "Draft" removed from the status line.
2. `power_count_2026.sql` committed as run (§6).
3. `candles_1m` after D stays unread for news research (§8).
4. B2's coverage reported overall and per lead event (§7).
5. A non-pass of F3 or F4 reported as inconclusive (P2.5).
Also recorded: timing (a) (§6), serving stage C needs F3 and F4 (P2.6), the bid-bar result reported
explicitly (§7), B2 display conditions (P2.7).

## Fadi's review of 2026-12-10 and where it is met

1. Holm over F1 and F2 in the text, as in the code (§7).
2. Code identity: `news_final.preflight` refuses when anything under `ai-service/app/research`
   differs from the freeze's `code_commit` or the worktree is not clean. The freeze was rewritten
   at the final commit (the first record, 9fb3ebb at code 7776c20, is kept in git history; no 2026
   price had been read; the fingerprints must match it).
3. §5 now describes the record as written (prediction fingerprints, no timestamp export hash).
4. FRED `modified_utc` is the checkout time (§5).
5. The bid-bar report says the price side is taken from the backend code (the cTrader feed writes
   bid bars), not measured from the export.
The B2 pre-release endpoints stay off until after the read and the Addendum 2 conditions.

## Approval

Approved by: Fadi Elias · Date: 2026-12-10 · Commit: 6a04122 (PREREG_E7_FINAL.md Parts 1 and 2, and
Addendum 2 to PREREG_NEWS_REVISED §11, as written there; email "Re: E7 final PREREG: freeze record",
19:25 UTC). Conditions for the read: run from a clean checkout and record its HEAD in the result;
no change under ai-service/app that the read imports until the result is committed; the B2
endpoints stay off until after the read and the Addendum 2 conditions.
