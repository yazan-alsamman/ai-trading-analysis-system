# Stage C shadow run: plan

2026-12-11. Reviewed by Fadi (2026-12-11 01:42Z): accepted with the two pass rules of §4 changed
as below and E1_QL logged as a descriptive column; build it with `NEWS_STAGE_C_SHADOW` on and
`NEWS_STAGE_C_ENABLED` off. Follows Fadi's decision of 2026-12-11
(`final_result.md`, "Serving decisions"): stage C is approved in principle (F3 and F4 passed,
P2.6), but users see nothing until a shadow run of at least 4 weeks on live-built bars has been
signed off.

## 1. What runs

- **Model:** the frozen `C_QL` of the single read (fit 2012-01-01 to 2026-01-09, fingerprint and
  conformal shift in `final_freeze.json` at `6576e22`). Its coefficients, lead list, penalty and
  conformal shift are exported once by a new `final c-params` command that refits from the same
  inputs and refuses unless the fingerprint equals the freeze, as `b2-params` does for B2. Output:
  `app/config/news_stage_c_v1.json`. **BC** is exported the same way and runs beside it on the same
  rows, so the shadow repeats F4's comparison.
- **E1_QL** (Fadi, 2026-12-11): its pre-release quantiles for y_60 are logged in the same row as a
  descriptive column, with no gate, exported the same way (fingerprint checked against the freeze).
  It is in from the first day so it does not restart the run. These logs can later be the evidence
  for a separate E1_QL serving addendum, after the submission.
- **When:** for every USD high-impact cluster on the live calendar, at t0 + 5 min + 30 s, then
  again at t0 + 61 min for the outcome.
- **Inputs, as registered (§5.4 and P2.2):** the stage A features from the bars before t0, the z
  features from the live calendar (actual, forecast and the event's past surprises), and the five
  bars opening t0 to t0 + 4m. The live calendar is ForexFactory; leads are mapped with `FF_TO_MT5`
  as in the B2 code, and an unmapped lead is skipped.
- **Same exclusions as the read:** 60-minute overlap, G3 (every bar in [t0 − 10m, t0 + 10m]
  present), a valid z (at least 8 earlier surprises, actual published by t0 + 5m), all five input
  bars. A skipped cluster is logged with its reason, not dropped silently.
- **Only live-built bars count.** A bar counts if it was received within 2 minutes of its close.
  A cluster whose window contains a backfilled bar is logged as `skipped: backfill`.

## 2. Flags

- `NEWS_STAGE_C_SHADOW` (ai-service and backend, default off): computes and logs. No API returns
  stage C output to any user while only this flag is on.
- `NEWS_STAGE_C_ENABLED` (default off): user-facing display. Stays off until Fadi signs off on the
  shadow results. Not part of this plan.
- `NEWS_B2_ENABLED` and `AI_NEWS_PRE_RELEASE_ENABLED` stay off (B2 is held).

## 3. What is logged

One row per cluster in a new table `news_stage_c_shadow`, written at t0 + 5m and completed at
t0 + 61m:

- cluster: t0, lead, all events in the minute, `FF_TO_MT5` mapping used, calendar row ids and the
  `fetched_at` of the actual used for z;
- inputs: the full feature vector with its missing flags, P (close at t0 − 1m), bar count and
  received-lag of each of the bars used;
- forecasts: C_QL and BC quantiles 0.2 / 0.5 / 0.8 in log units and in dollars, model file hash;
  E1_QL's y_60 quantiles from the bars before t0 (descriptive);
- outcome: `y_e4` (log range over [t0 + 5m, t0 + 60m) / P), `y_60` (over [t0, t0 + 60m)), and
  whether all those bars were live-built;
- status: `scored`, or `skipped` with the reason.

Rows are never edited. Model, code and mapping are frozen for the whole run; any change restarts
the 4 weeks.

## 4. The check at the end

Run once, after at least 4 weeks **and** at least 30 scored clusters (about 11 a month in the 2026
read, so 4 weeks may give fewer; the run continues until both hold):

1. **Coverage:** share of scored clusters with `y_e4` inside C_QL's 20-80 band. Pass: the 95%
   Clopper-Pearson interval overlaps 55-65% (at n = 30, roughly 12 to 24 of 30). The point
   estimate is reported beside it. (A rule on the point estimate alone, 17-19 of 30, would fail a
   perfectly calibrated model about 58% of the time.)
2. **Loss not clearly worse than the test:** mean pinball loss of C_QL on the shadow rows, with a
   bootstrap 95% interval. Fail only if the interval's lower end is above the test's 0.1132
   (one-sided: a shadow loss clearly better than the test passes).
3. **Still beats the simple baseline:** C_QL − BC on the same rows, reported with its interval
   (descriptive; the shadow has no power to repeat F4).
4. **Reported, not gated:** loss and coverage per lead and per month, skip reasons and counts, the
   dollar width of the band for NFP, CPI and FOMC, and E1_QL's y_60 loss and coverage.

Both rules are weak at n = 30: they catch a model that is clearly broken on live bars, not a small
drift.

The result goes to Fadi as `docs/news/stage_c_shadow_result.md`. Only his sign-off turns on
`NEWS_STAGE_C_ENABLED`, and then the display is a size range with no direction, with its coverage
stated (P2.6).

## 5. Timing

At about 11 scored clusters a month, 30 clusters take close to three months, so the check cannot
finish before the final submission (2027-01-07). The report can describe the plan and the first
weeks of logs, not a signed-off result.

## 6. Decisions taken while building (Fadi delegated these, 2026-12-11)

Fadi asked to be consulted only on a change to a registered model, feature or pass rule, a
user-facing flag, or the frozen record or a result. Everything below is outside that, and is
logged here for his later review.

1. **Start.** Clusters from 2026-11-11 02:00 UTC (`SHADOW_FROM`): the first minute after the
   read's export, so no shadow bar was loaded by the read, and all are live-capture months.
2. **Live window.** A cluster is scored only if every bar in [t0 - 60m, t0 + 60m) carries a spread
   (the live builder writes one; history bars have none) and arrived within 120 s of its close.
   Otherwise it is logged as skipped with the reason.
3. **Same rules as the read.** Clusters, G3, targets, stage C bars and features come from the
   read's own `test_frame`, with its spread rule. M3 days come from the same bars
   (`m3_days_with_bars`).
4. **Fingerprints.** Each run refits C_QL, BC and E1_QL on the registered training rows and
   refuses unless all three match `final_freeze.json`.
5. **Append-only.** Rows are added only for clusters after the last logged one; a row is never
   rewritten. `runs.csv` keeps one line per run: commit, research code tree, bars sha256, last bar,
   calendar hash and fingerprints.
6. **Restart rule enforced.** A run refuses if `app/research` differs (git tree id) from the first
   run's. A change there starts a new shadow directory.
7. **No prices in the repo.** Rows hold log-unit quantiles and outcomes, pinball, coverage and
   dollar widths only. The bars CSV stays on the run machine.
8. **Bootstrap.** The loss rule uses an iid bootstrap over clusters (10,000 draws, seed
   20261211). At about 30 clusters, week blocks would leave only 4 to 13 blocks.
9. **Caveat (Fadi's note).** Forecasts are computed after the fact, in a weekly batch, not before
   each release. The MT5 calendar's actual value has no publication time we can check, so the
   shadow cannot prove the inputs were known at t0 + 5m; it checks the model and the live bars,
   not the serving path.
10. **Runbook.** `docs/news/SHADOW_RUNBOOK.md`.
