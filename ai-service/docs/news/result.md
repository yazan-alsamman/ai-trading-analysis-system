# News impact: the registered run (E1, E2, E7)

**Run once on 2026-12-02** (13:16 to 14:04 UTC) at commit `997772a`, under
`PREREG_NEWS_REVISED.md` approved by Fadi at `a9df605` and Addendum 1 (E7, approved 2026-12-02).
Numbers: [`run_result.json`](run_result.json) (the original file, SHA-256 `951661c1…2735f23`),
[`run_permutations.json`](run_permutations.json) and [`event_study.txt`](event_study.txt), committed byte-for-byte in `4f77006`.
The lockbox (from 2026-01-10) was not read; the build stopped at 2026-01-09.

## Summary

| Question | Verdict | Key number |
| --- | --- | --- |
| **E1** stage A model beats the baselines on y_60 (primary) | **Does not pass** | QL 0.1371 vs B2 0.1349 (+0.0022, Holm p 0.79) |
| **E2** surprise z adds to stage A (primary) | **Does not pass** | B − A +0.0004 (p 0.91); permutations 77.2% (needs 95%); lower in 1 of 6 years |
| **E7** market uncertainty adds to stage A (secondary, Addendum 1) | **Supported** | −0.0018 (95% −0.0033 to −0.0005), p 0.003, lower in both periods |
| E4 first five minutes add to stage B (reported) | Strong | C − B −0.0085, p 0.0001 |

Nothing is served from E1 or E2 (§11). E7 decides nothing served; under Addendum 1 it motivates
a new registration scored once on the 2026 cTrader final test.

## Data

4,719 USD importance-3 clusters 2012-01-01 to 2026-01-09 (INZO MT5 calendar and XAUUSD M1);
3,939 usable for y_60 (G3 pass, target, no 60-minute overlap), 4,627 for y_15; 32 sparse days
dropped. Clusters with a valid z: 1,410 in E2's windows (the calendar has no forecasts before late
2017). M3 joined, refitted per fold. Family choice: QL for both E1 (2015-2023 windows: QL 0.1388,
QG 0.1443) and E2 (2015-2017: QL 0.1378, QG 0.1473).

## E1 (Option 1: 2024-01-01 to 2026-01-09, 551 clusters)

| Model | Mean pinball (y_60) | QL minus model | One-sided p | Holm p |
| --- | --- | --- | --- | --- |
| B1 lead's past quantiles | 0.1434 | −0.0063 (−0.0151 to +0.0024) | 0.080 | 0.160 |
| **B2** OLS past median + hour RV | **0.1349** | +0.0022 (−0.0029 to +0.0077) | 0.785 | 0.785 |
| B3 OLS volatility terms | 0.1577 | −0.0206 (−0.0288 to −0.0121) | 0.0001 | 0.0003 |
| **QL** (candidate) | 0.1371 | | | |

Rules: 1 (below each baseline after Holm) **fails** (B1 and B2); 2 (below the best baseline B2 in
2024 and in 2025-01-01 to 2026-01-09) **fails** (2024 0.1425 vs 0.1390; 2025+ 0.1316 vs 0.1307);
3 coverage 0.624 **passes**; 4 placebo (490 rows, QL − B3 p 0.93) **passes**.
Per the power statement (MDE 0.0052) a non-pass is **inconclusive**, not evidence that no model
can beat B2. Reported: y_15 loss QL 0.1469 vs B1 0.1524 / B2 0.2135 / B3 0.1769; weak coverage
for Core CPI (0.32, n 22) and the Fed decision (0.44, n 16).

## E2 (walk-forward 2018-01 to 2024-06, clusters with a valid z)

Stage A 0.13494, stage B 0.13534: difference +0.00040 (95% −0.00016 to +0.00103), one-sided p
0.912, Holm with E1 1.0. 1,000 permutations of z within lead event (stage B refitted): the real gain
beats 77.2% of them. Stage B is lower only in 2022. All three rules fail.

**Why stage B equals stage A exactly in 2018 and 2019** (asked by Fadi, 2026-12-02). CQR fits each
model on the first 75% of the training rows by time and calibrates on the last 25% (§6). The
calendar has forecasts only from late 2017, and a z needs 8 earlier surprises, so the first valid z
values fall in late 2017. For the four windows with test starts 2018-01 to 2019-07 the training set
ends at most at 2019-06-30, and its first 75% (about 1,570 of 2,090 clusters) ends around 2017-08:
the fitting rows hold no valid z. Every z column is then constant (z filled with 0, `z_missing` all
1), scales to zero, and gets a zero coefficient, so the inner CV picks the same L1 penalty and the
quantiles, the conformal shift and the losses are identical to stage A. From the 2020-01 window on,
the fitting rows include late-2017 z values and the two stages differ. Consequence, disclosed and
not changing the verdict: E2 was in effect tested on 2020 to 2024-06, and its rule 3 ("lower in at
least 5 of 2019-2024") had only five years in which stage B could differ.

## E7 (Addendum 1; E1's folds and family)

Stage A + E7 0.13528 vs stage A 0.13712: −0.00184 (95% −0.00329 to −0.00053), one-sided p 0.0033
(seed 20261202); 2024 −0.00252, 2025-01-01 to 2026-01-09 −0.00113; coverage 0.623. GVZ and 2-year
features never missing; `lead_absz_3` missing for 57% of rows (leads without forecasts: auctions,
speeches, EIA) and carried by its flag. y_15 and SHAP for E7 not computed (Addendum 1).
FRED files: GVZCLS `dba75e14…52d0`, DGS2 `028a088b…6588`, downloaded 2026-12-02 13:14:57 UTC.

## Reported, decides nothing

- E4: stage C (first five minutes) against stage B on the 5-60 minute range: −0.0085
  (−0.0106 to −0.0065), p 0.0001, 1,410 clusters.
- E3: slope of the signed 1-minute return on net USD z is negative (−8.1e-6, 95% −1.4e-4 to
  −1.3e-6; sign agreement 61%, n 972); 15-minute slope not different from zero.
- Event study per lead event and year: [`event_study.txt`](event_study.txt).
- Not run: E5 (FOMC-RoBERTa not pinned), QN, SHAP, §8.5 robustness reruns.

## Reproduction

`news-impact build --start 2012-01-01 --end 2026-01-10`, then `news-impact run --gvz --dgs2`
at `997772a`, Python 3.13.16 (numpy 2.5.4, pandas 3.1.0, lightgbm 4.7.0, scikit-learn 1.9.1,
scipy 1.18.1), `--jobs 15`. The run is read once: `run_result.json` blocks a second run.
