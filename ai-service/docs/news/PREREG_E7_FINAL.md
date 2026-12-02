# E7 model on the 2026 cTrader final test (registration)

**Status: draft 2026-12-02, for Fadi's review. Nothing in this text has been computed. No 2026
price, outcome or feature value has been read; the power count in §6 uses calendar and bar
timestamps only.**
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

`docs/news/final_freeze.json`: code commit; calendar SHA-256; FRED files SHA-256 and download time;
D; the timestamp-only count of §6; for each model the L1 penalty, conformal shift, coefficient vector
hash; the SHA-256 of the timestamp export. Fadi reviews this file; the read starts only after his
reply.

## 6. Power (from timestamps only)

Counted on 2026-12-02 from the calendar and the `candles_1m` timestamps only (read-only query
`power_count_2026.sql`, approved by Yazan; no price column selected), 2026-01-12 to 2026-11-10:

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
pass would be informative. Proposed: **(a)**, because waiting does not rescue F1 and the project
needs the out-of-sample figure now; to be confirmed by Fadi.

## 7. Evaluation

- Statistic: mean pinball loss on y_60 over the three quantiles, per cluster; difference
  (candidate − comparison); one-sided 4-week block bootstrap (`decide.block_ids`, origin 2018-01-01),
  10,000 resamples, seed 20261203.
- **F1 passes** if the E7 model's mean loss is below B2's and p < 0.05. **F2** with the same rule,
  reported with Holm over F1 and F2.
- Reported: coverage of each QL model (registered band 55-65%), loss per month and per lead event,
  E1's QL − B2, G3 exclusions, the bid-bar check, the spread rule if used.
- A non-pass with MDE above 0.0018 is reported as inconclusive, not as evidence against E7.

## 8. Data use

- The `candles_1m` export is read once, by one run of the committed code, after the freeze record is
  committed and Fadi has replied. A rerun only after a dated addendum (bug fix), logged as a new look.
- The power count reads timestamps only; no price column is selected by that query.

## 9. Reported with it

Per-lead losses, monthly losses, coverage per month, the timestamp count, the source change.

## 10. Serving

Nothing is served from F1 or F2 without a separate decision from Fadi.

## Fadi's conditions (2026-12-02) and where they are met

1. Power first: §6 (count from timestamps only; MDE; timing choice before the read).
2. Primary against B2, stage A secondary: §1, §7.
3. Everything frozen before the read: §3, §4, §5.
4. One read, E1's QL, the E7 model and B2 together, G3 and the bid-bar check defined first: §2, §4, §8.
5. Nothing served without his decision: §10.

## Approval

Approved by: — · Date: — · Commit: —
