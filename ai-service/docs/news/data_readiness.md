# Economic release impact research · local intake, 2026-11-26

The November 18 registration is a draft. The two downloaded PREREG_NEWS copies have the same SHA-256, `e1eb7a1ea105bd68ea07b5b1d71ef592909967b525e4dd10abec24202bcb3858`. Its approval block is blank. The target in scope is the size of the XAUUSD intraday range around scheduled high-importance USD releases over 15 and 60 minutes.

| Input | Evidence available here | Needed for development |
|---|---|---|
| MT5 calendar | [Prior calendar import report](../discovery/calendar_check.md) records 154,224 entries, including 50,821 USD entries. The repository CSV examples use the ForexFactory-style Date/Time schema. | Fadi's MT5 export or equivalent research parquet with UTC release time, event/value IDs, currency, importance, actual, forecast, previous and revised values. |
| XAUUSD M1 | [Prior FxPro audit](../data_quality/XAUUSD.md) identifies the input by filename and hash. The local sentiment data includes daily bars. | FxPro minute bid OHLC, spread in points and volumes, or its processed XAUUSD research store, covering development from 2012 through 2017. |
| Clock and bar provenance | The research config specifies Europe/Athens. Existing code handles broker clock corrections. | Matching import.json clock segments and confirmation of the summary-bar convention. |

The original MT5 calendar, its processed parquet, the minute-bar export/store and its import metadata were not identified in the inspected local project and handoff locations. The prior clock statistics document a different check; they do not establish release-minute alignment on the development population.

From ai-service, the local smoke check was:

```text
python -m pytest -q tests/test_discovery_calendar.py tests/test_clock.py tests/test_raw.py
```

18 tests passed on fixtures, with 16 pandas deprecation warnings. This checks calendar parsing, UTC conversion, clock corrections and the raw reader's cutoff behavior. Empirical data gates and model estimation remain pending.

For the next handoff, request a development-only extract or the location of the existing exports, the import metadata, Fadi's review of Appendix A and simultaneous-release priority, and a dated approval or amendments. On receipt, inspect UTC coverage and duplicates, check NFP/CPI release-minute alignment and quantify gaps, summary bars and forecast availability on development only. ForexFactory comparison coverage/licensing and any eventual live MT5 publisher are separate from this local intake.

## Release-minute bar proposal for Fadi · pending review

The draft G3 retains an in-period 120-minute window with at most one missing minute. We propose additionally requiring the exact release-minute bar, so every retained cluster has an observed bar at its scheduled time. Please confirm whether to adopt this condition before evaluating real development data.

A stricter sensitivity check also requires every minute from t0 − 10 to t0 + 10, inclusive. This ensures the entire G1 peak-search window can be inspected; peak alignment itself is scored separately. Across the same five synthetic NFP scenarios the draft retained four, the release-bar proposal retained three, and the complete-central-window alternative retained two. Requiring the release bar excluded the gap at t0; requiring all 21 bars also excluded the gap at t0 + 1. These counts illustrate rule behavior only. Both alternatives remain pending a protocol decision. [Executed comparison](../../notebooks/news/01_development_data_checks.ipynb)

## Fadi's handoff and development data audit

The November 27 INZO handoff supersedes the available-input inventory above. The two parquets and import metadata match their handoff SHA-256 values. The price file covers 2012–2017 only. Calendar queries select that same interval at read time. Fadi selected the complete 21-minute window for G3 and the release-bar rule for sensitivity. The [revised protocol](PREREG_NEWS_REVISED.md) awaits signature.

| Check | Development result |
|---|---|
| G2 | 13 sparse UTC days excluded in March 2012. The provisional hourly signature flagged 267 bars. The daily filter removed 277 bars. |
| G3 | Of 2,016 distinct high-importance USD release minutes, the original rule excluded 52. The release-bar rule and the complete-central-window rule each excluded 57. |
| G1 | 90/144 exact matches (62.50%), 103/144 at release or +1 minute (71.53%). Eleven windows were incomplete. The revised 95% criterion is unmet. NFP contributed 53/72 and CPI 50/72 to the relaxed match count. |
| G4 intake | Numeric forecasts available for 0/2,609 high-importance USD rows through April 2017 and 271/353 (76.77%) from May to December 2017. |

G1 is below the proposed threshold under both definitions. Off-minute peaks occur on both sides of release, so the audit does not isolate a uniform offset. Confirm timestamp alignment on development releases before fitting any impact model. [Executed development audit](../../notebooks/news/01_development_data_checks.ipynb)
