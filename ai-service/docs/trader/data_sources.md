# Trader analysis: data sources

The private data never enters git (it lives in the folder that `TRADER_ANALYSIS_PRIVATE_DIR`
names). This file records only hashes, dates and counts, never price rows.

## FxPro GOLD M1 exports (step E2b, 22 December 2026)

Both are MT5 "Export bars" files: tab-separated, FxPro server time (Europe/Athens daylight
saving), header `<DATE> <TIME> <OPEN> <HIGH> <LOW> <CLOSE> <TICKVOL> <VOL> <SPREAD>`.

| | Old export | New export |
|---|---|---|
| File | `GOLD_M1_FxPro_201601190100_202612172359.csv` | `GOLD_M1_201601190100_202612220102.csv` |
| SHA-256 | `f70c63b5cbb39072b8031f5d0fb094687d1dc6806dc11e4b9c831474e1863567` | `b5243fc81a5c6c30b91fcced4484d489ae2f2914eba7d3f063ed25b19028ae9c` |
| First bar (server time) | 2016-01-19 01:00 | 2016-01-19 01:00 |
| Last bar (server time) | 2026-12-18 12:48 | 2026-12-22 01:02 |
| Bars (rows after the header) | 3,867,189 | 3,869,243 |
| Read by | `trader-analysis/` (the archive) and round 1, through the glob `GOLD_M1_FxPro_*.csv` | the engine in `ai-service/app/trader/`, by name and hash (`config/price_export.toml`) |

The new file's name does not start with `GOLD_M1_FxPro_`, so the archive's glob still finds only
the old export (checked by `tests/trader/test_private_candles.py`). Neither file was renamed,
moved or changed.

### Bar-by-bar comparison (server time, every column: OHLC, tick volume, real volume, spread)

| Year | Identical | Differing | Only in old | Only in new |
|---|---|---|---|---|
| 2016 | 339,013 | 0 | 0 | 0 |
| 2017 | 352,574 | 0 | 0 | 0 |
| 2018 | 353,875 | 0 | 0 | 0 |
| 2019 | 353,580 | 0 | 0 | 0 |
| 2020 | 355,238 | 0 | 0 | 0 |
| 2021 | 354,282 | 0 | 0 | 0 |
| 2022 | 354,560 | 0 | 0 | 0 |
| 2023 | 352,744 | 0 | 0 | 0 |
| 2024 | 355,026 | 0 | 0 | 0 |
| 2025 | 353,516 | 0 | 0 | 0 |
| 2026 | 342,780 | 1 | 0 | 2,054 |
| **Total** | **3,867,188** | **1** | **0** | **2,054** |

The one differing bar is the old export's final bar (2026-12-18 12:48): its high, low, close and
volumes differ, so it was still forming when that file was exported. No historical bar differs.
The 2,054 new bars are the minutes after it, up to the new export's end.

### How the engine reads the new export

- **Pinned:** the file name and SHA-256 are in `app/trader/config/price_export.toml`, and
  `FxProCsvSource.pinned()` checks the hash every time the file is loaded. A mismatch raises
  `PriceExportError`; a missing file means no candles. The old "newest file matching a glob" lookup
  (`FxProCsvSource.find`) stays in the code but the engine no longer calls it.
- **Final bar dropped** (`drop_last_bar = true`): it was probably still forming at export time,
  as the old export's final bar was.
- **Summary bars removed** (the existing rule): 1,235 bars, the same in both files (2017: 54,
  2018: 247, 2019: 254, 2020: 239, 2021: 243, 2022: 198). None in the new weeks.
- **Clock check:** the server clock is measured from the daily gold reopen over the whole file.
  There are 23 periods, the same as the old export; the last starts 2026-10-26 (winter time, UTC+2)
  and covers the new weeks. No unexplained clock change.
- **Bars the engine holds:** 3,868,007 = 3,869,243 − 1,235 summary bars − the final bar, from
  2016-01-18 23:00 to 2026-12-21 23:01 UTC.

### Effect on the golden snapshots

Some demo trades ran past the old export's end, so the eight snapshots for the demo histories that
traded on 18-21 December changed.

- **Trades:** in each such history, 7-10 trades go from `partial_candles` or `no_candles` to `ok`.
  For the 2-3 trades that had no candles at all, the entry context, the after-the-trade path and
  the price badge are now filled in.
- **Time-offset evidence:** "unknown" minutes become "known".
- **Derived values:** the unstructured-trading metric and the insufficient-evidence list follow
  from the newly covered trades.

No value that the old export could already compute changed. The snapshots were regenerated with
`python -m tools.trader_synth.snapshots`. The two `scenario_fxpro_demo` snapshots are unchanged.

## FxPro GOLD M1 export re-pinned (step E8a, 24 December 2026, before the freeze)

| | Pinned until E8a | Pinned from E8a |
|---|---|---|
| File | `GOLD_M1_201601190100_202612220102.csv` | `GOLD_M1_201601190100_202612241233.csv` |
| SHA-256 | `b5243fc81a5c6c30b91fcced4484d489ae2f2914eba7d3f063ed25b19028ae9c` | `65645162a960076fe0360cc849d4b4b2eae681c9b661730235bbcbdb2219167c` |
| First bar (server time) | 2016-01-19 01:00 | 2016-01-19 01:00 |
| Last bar (server time) | 2026-12-22 01:02 | 2026-12-24 12:33 |
| Bars (rows after the header) | 3,869,243 | 3,872,694 |

The comparison used `python -m tools.trader_synth.price_compare <old> <new>`, which prints counts
only. It compares every column (OHLC, tick volume, real volume, spread) on server time:

| Year | Identical | Differing | Only in old | Only in new |
|---|---|---|---|---|
| 2016 | 339,013 | 0 | 0 | 0 |
| 2017 | 352,574 | 0 | 0 | 0 |
| 2018 | 353,875 | 0 | 0 | 0 |
| 2019 | 353,580 | 0 | 0 | 0 |
| 2020 | 355,238 | 0 | 0 | 0 |
| 2021 | 354,282 | 0 | 0 | 0 |
| 2022 | 354,560 | 0 | 0 | 0 |
| 2023 | 352,744 | 0 | 0 | 0 |
| 2024 | 355,026 | 0 | 0 | 0 |
| 2025 | 353,516 | 0 | 0 | 0 |
| 2026 | 344,834 | 1 | 0 | 3,451 |
| **Total** | **3,869,242** | **1** | **0** | **3,451** |

- **The one differing bar** is the previously pinned file's own final bar (2026-12-22 01:02): it was
  still forming when that file was exported. No other bar differs.
- **Final bar dropped:** the new file's final bar (12:33) is dropped, as before.
- **Summary bars:** the same 1,235, none in the new weeks.
- **Clock check:** 23 periods; the last starts 2026-10-26 (UTC+2) and covers the new weeks; no
  unexplained change.
- **Bars the engine holds:** 3,871,458 = 3,872,694 − 1,235 − 1, from 2016-01-18 23:00 to
  2026-12-24 10:32 UTC.
- **Pin:** `app/trader/config/price_export.toml` (name and SHA-256 checked at load).
- **Earlier exports:** neither was renamed, moved or deleted. `trader-analysis/` still finds only
  the oldest (`GOLD_M1_FxPro_*.csv`), as tested.
- **Reference spread:** unchanged. It comes from 2016-2022 bars, which are identical; the test
  recomputes it on the pinned file.
- **Golden snapshots:** unchanged.

## FxPro MT5 GOLD symbol specification (step E3a2, part A; read 22 December 2026)

Read from the symbol specification in the FxPro MT5 terminal. It is used by synthetic generator
v1.2 (`tools/trader_synth/config/generator_v1_2.toml`, `[costs]`); the engine reads each trade's own
commission and swap from the report and has no cost constant of its own.

| Item | Value |
|---|---|
| Contract size | 100 oz per lot |
| Volume | minimum 0.01, step 0.01, maximum 500 lots |
| Commission | $3.50 per lot per deal, charged on the entry deal and on the exit deal; each deal's commission rounded to the cent, half up |
| Swap | long -$69.25, short +$17.15 per lot per night, charged at the server-time day change (00:00) for every position open across it; triple on Wednesday |
| Trading sessions | 01:00-24:00 server time, Monday to Friday |

**Commission correction.**
- **Replaced value:** "$8 per lot per round trip", which E3a inferred from one 0.01-lot trade on
  21 December 2026.
- **The specification explains that trade exactly:** $3.50 x 0.01 = $0.035, which rounds to $0.04
  per deal, $0.08 for the round trip.
- **Where the $8 was used:**
  - `generator_v1.toml` and `generator_v1_1.toml`: kept as hashed records of E3a;
  - `tools/trader_synth/generator.py`: now reads the per-deal value when the configuration has it;
  - `docs/trader/generator.md`, "Costs": corrected, with the history;
  - `tests/trader/test_generator.py`: still checks the v1.1 record;
  - the engine (`app/trader/`): never used it.

**Swap limitation.** The swap is applied as a constant to every year. Historical swaps followed
interest rates and were much smaller in 2016-2021 (near-zero US rates). The E3a2 report therefore
also gives P(good) with the swap set to 0; the label keeps the swap.

**Sessions against the engine's schedule (A4).** The engine's market schedule is New York based: a
break from 17:00 to 18:00 New York, plus the weekend.
- **Most of the time:** the specification's 01:00-24:00 server time, Monday to Friday, is the same
  schedule, because server time (Europe/Athens) is New York + 7 hours.
- **Where they differ:** checked minute by minute over the three splits (2016-01-19 to 2025-06-30).
  They differ only on 198 days, in the weeks when US and European daylight-saving time disagree
  (March, and late October to early November). There, New York 17:00 is 23:00 on the server
  clock, so the engine is closed 23:00-24:00 and open 00:00-01:00 server time.
- **What the export shows on those days:** 9,736 bars at server 00:00-01:00 and none at
  23:00-24:00. The price feed follows the engine's schedule, not the literal 01:00-24:00, so the
  engine's schedule is kept and nothing was changed.

## Per-bar spread by year and month (step E2c, A1)

Aggregates of the pinned export's per-bar spread, after the summary bars and the final bar are
removed. Dollars per ounce (1 point = $0.01), by UTC date. No bar or price is shown. Code:
`app/trader/market/spread_stats.py`. Figure: `figures/E2c/spread_by_month.png`, with its CSV.

**Where the break is: October 2023.**

- **The break:** the least-squares change point on the monthly medians.
- **Before (2018 to September 2023):** the median is $0.20-0.30 in nearly every month, mostly
  $0.25. The exception is the March-June 2020 spike, with a median of up to $0.53 and a 90th
  percentile of $2.28 in March 2020.
- **From October 2023:** the median is $0.10-0.15 and the 90th percentile $0.18-0.23.
- **2022 has no break.** Its months match 2021 and early 2023.
- **The 90th percentile alone** has its change point in February 2021. Its fall from 2016-2017
  ($0.35-0.44) to $0.27-0.33 is gradual, not one step.

**Reference spread (A2): $0.26.** This is the median of the 2,461,827 bars dated 2016-01-19 to
2022-12-31 (UTC), the training price period of decision 74, rounded to $0.01. It is written to
`score_v2.toml` with its period. The whole period lies before the break.

| Year | Bars | Median | 90th percentile |
|---|---|---|---|
| 2016 | 339,013 | 0.31 | 0.38 |
| 2017 | 352,520 | 0.34 | 0.40 |
| 2018 | 353,628 | 0.26 | 0.35 |
| 2019 | 353,326 | 0.25 | 0.30 |
| 2020 | 354,999 | 0.28 | 0.53 |
| 2021 | 354,039 | 0.25 | 0.30 |
| 2022 | 354,362 | 0.25 | 0.31 |
| 2023 | 352,744 | 0.25 | 0.33 |
| 2024 | 355,026 | 0.10 | 0.21 |
| 2025 | 353,516 | 0.12 | 0.21 |
| 2026 | 344,834 | 0.15 | 0.23 |

Note: 2016 starts on 2016-01-18 23:00 UTC; 2026 ends on 2026-12-21 23:01 UTC.

Median / 90th percentile by month:

| Year | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2016 | 0.31 / 0.36 | 0.33 / 0.41 | 0.31 / 0.36 | 0.30 / 0.39 | 0.30 / 0.35 | 0.32 / 0.43 | 0.33 / 0.44 | 0.33 / 0.39 | 0.31 / 0.37 | 0.30 / 0.36 | 0.28 / 0.35 | 0.29 / 0.35 |
| 2017 | 0.29 / 0.34 | 0.27 / 0.32 | 0.33 / 0.38 | 0.37 / 0.42 | 0.36 / 0.41 | 0.35 / 0.39 | 0.35 / 0.39 | 0.35 / 0.39 | 0.35 / 0.39 | 0.37 / 0.41 | 0.36 / 0.40 | 0.30 / 0.37 |
| 2018 | 0.31 / 0.37 | 0.28 / 0.35 | 0.27 / 0.35 | 0.29 / 0.35 | 0.25 / 0.35 | 0.25 / 0.35 | 0.26 / 0.35 | 0.24 / 0.35 | 0.23 / 0.35 | 0.25 / 0.31 | 0.21 / 0.30 | 0.21 / 0.30 |
| 2019 | 0.22 / 0.30 | 0.24 / 0.30 | 0.21 / 0.30 | 0.21 / 0.30 | 0.21 / 0.30 | 0.20 / 0.30 | 0.26 / 0.33 | 0.30 / 0.35 | 0.25 / 0.30 | 0.25 / 0.25 | 0.25 / 0.25 | 0.25 / 0.25 |
| 2020 | 0.28 / 0.32 | 0.23 / 0.25 | 0.25 / 2.28 | 0.53 / 0.84 | 0.53 / 0.63 | 0.46 / 0.50 | 0.29 / 0.44 | 0.25 / 0.39 | 0.23 / 0.32 | 0.24 / 0.32 | 0.28 / 0.37 | 0.27 / 0.35 |
| 2021 | 0.26 / 0.33 | 0.25 / 0.31 | 0.23 / 0.29 | 0.23 / 0.26 | 0.25 / 0.29 | 0.25 / 0.29 | 0.25 / 0.29 | 0.25 / 0.29 | 0.20 / 0.27 | 0.23 / 0.29 | 0.24 / 0.27 | 0.27 / 0.32 |
| 2022 | 0.25 / 0.30 | 0.22 / 0.27 | 0.24 / 0.38 | 0.27 / 0.39 | 0.21 / 0.32 | 0.28 / 0.37 | 0.25 / 0.28 | 0.25 / 0.28 | 0.25 / 0.28 | 0.25 / 0.28 | 0.25 / 0.28 | 0.25 / 0.29 |
| 2023 | 0.25 / 0.28 | 0.25 / 0.28 | 0.25 / 0.28 | 0.25 / 0.30 | 0.25 / 0.28 | 0.25 / 0.33 | 0.27 / 0.37 | 0.27 / 0.33 | 0.26 / 0.35 | 0.14 / 0.26 | 0.15 / 0.18 | 0.10 / 0.18 |
| 2024 | 0.10 / 0.18 | 0.10 / 0.18 | 0.14 / 0.18 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 |
| 2025 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.10 / 0.21 | 0.12 / 0.21 | 0.12 / 0.21 | 0.12 / 0.21 | 0.12 / 0.23 |
| 2026 | 0.12 / 0.23 | 0.12 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 | 0.15 / 0.23 |

## Economic calendar v2026.12.22-1 (step E2b)

`app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.csv` and its manifest.
The engine (news features) and the milestone-1 rules (M08) read the newest version, so both now
use it. Versions 2026.12.18-1 and 2026.12.18-2 stay in the folder, byte-identical.

- **Coverage:** 2016-01-19 to 2026-12-31. The six High events (NFP, CPI, FOMC statement, FOMC
  press conference, GDP advance, PCE) cover all of it. Medium events still start 2021-06-01
  (`importance_coverage` in the manifest).
- **Rows:** 289 new rows (E2001-E2289) for 2016-01-19 to 2021-05-31, in front of the 888 rows of
  2026.12.18-2, which follow byte for byte. Total 1,177 rows (1,170 events, 7 cancelled).
- **Sources:** BLS archived releases (embargo line), each FOMC statement ("For release at") and
  the Fed's yearly meeting pages, BEA archived release pages (embargo line), BEA's yearly schedules
  for 2019-2021, and BEA's notices of the 2019 shutdown. The manifest lists the URLs for each series
  and year.
- **Verification:** after the build, every dated row was checked again against its page. Press
  conference times are the standard 2:30 p.m. (marked ESTIMATED TIME), as in version 2.

Events by series and year (2021: up to 31 May):

| Series | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 |
|---|---|---|---|---|---|---|
| NFP | 11 | 12 | 12 | 12 | 12 | 5 |
| CPI | 12 | 12 | 12 | 12 | 12 | 5 |
| FOMC statement | 8 | 8 | 8 | 8 | 7 | 3 |
| FOMC press conference | 4 | 4 | 4 | 8 | 7 | 3 |
| GDP advance | 4 | 4 | 4 | 4 | 4 | 2 |
| PCE | 12 | 12 | 12 | 11 | 12 | 5 |

Notes on the table:

- **NFP 2016:** January 2016's NFP release came on 8 January, before the coverage starts.
- **FOMC 2016-2018:** press conferences were held only at the March, June, September and December
  meetings.
- **FOMC 2020:** the scheduled 17-18 March meeting was cancelled; it has two cancelled rows.
- **PCE 2019:** the February 2019 outlays release was not traced (a documented gap).

**Official reschedules** (the December 2018 - January 2019 shutdown):

- **GDP advance 2018-Q4:** moved from 30 January to 28 February 2019, as the "initial" estimate
  (notice of 6 February 2019).
- **PCE, December 2018:** moved from 31 January to 1 March 2019 (notice of 6 February 2019).
- **PCE, January 2019:** moved from 1 March to 29 March 2019 (notice of 28 February 2019).

**Excluded, not scheduled:** the unscheduled FOMC actions of 4 October 2019 and of 2-3 and
15 March 2020 (with their press conferences), and the 2020 notation votes. All are listed in the
manifest.

### Check against prices (never a source)

For each event, the ratio compares the M1 high-low range in the release minute with the median
range at the same New York minute over the previous 20 trading days (pinned FxPro export). The
table shows events with a ratio above 2, out of all events checked:

| Series | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | All |
|---|---|---|---|---|---|---|---|
| NFP | 10/10 | 12/12 | 12/12 | 12/12 | 11/12 | 4/4 | 61/62 (98%) |
| FOMC statement | 7/7 | 8/8 | 8/8 | 8/8 | 7/7 | 3/3 | 41/41 (100%) |
| GDP advance | 3/3 | 4/4 | 4/4 | 4/4 | 1/4 | 1/2 | 17/21 (81%) |
| CPI | 11/11 | 10/11 | 10/12 | 10/12 | 2/11 | 5/5 | 48/62 (77%) |
| FOMC press conference | 4/4 | 3/4 | 4/4 | 8/8 | 1/7 | 1/3 | 21/30 (70%) |
| PCE | 4/11 | 6/12 | 5/12 | 2/11 | 0/12 | 1/5 | 18/63 (29%) |

- **Not checked (8 events):** five in January and early February 2016 have fewer than 20 earlier
  days, because the export starts on 2016-01-19. Three were released on Good Friday, when gold
  did not trade: CPI 2017-04-14, CPI 2020-04-10 and NFP 2021-04-02.
- **Flagged for manual checking (ratio below 1.2): 33 events.**
  - 27 PCE releases: E2020, E2030, E2042, E2051, E2068, E2094, E2103, E2120, E2129, E2142, E2146,
    E2155, E2163, E2191, E2202, E2216, E2224, E2230, E2233, E2238, E2244, E2247, E2252, E2256,
    E2261, E2266, E2280.
  - CPI 2018-12-12 (E2152), 2020-03-11 (E2221) and 2020-05-12 (E2232).
  - GDP advance 2020-10-29 (E2255) and 2021-01-28 (E2271).
  - FOMC press conference 2021-01-27 (E2270).
- **Every flagged date and time is the one its official release page states,** checked twice. No
  correction was made: corrections may come only from an official source.
- **Low ratios** are concentrated where gold's reaction is known to be weak (PCE, which follows
  the CPI and the GDP release by weeks) and in 2020, when the 20-day baseline was itself very
  volatile.
