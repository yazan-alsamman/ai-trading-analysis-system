# Data source correction: the research store is INZO, not FxPro (2026-11-22)

The research store (`data/processed/<SYMBOL>/`, built by `python -m app import`) and the primary
lockbox were described as **FxPro** MT5 exports (`CLAUDE.md`, `docs/lockbox/MANIFEST-2026-10-21.json`,
the data-quality reports). They come from Fadi's **INZO** MT5 terminal (server `Inzo-Live`).
Fadi confirmed the correction on 2026-11-22.

## Evidence

| Check | Finding |
| --- | --- |
| Terminals on Fadi's machine | Two MT5 terminals. INZO (`Inzo-Live`) holds history for exactly XAUUSD, EURUSD, GBPUSD, AUDUSD, USDCAD and USDJPY, the store's six instruments. FxPro (`FxPro-MT5`) holds GOLD, EURUSD, GBPUSD, USDJPY, USDCHF, indices, WTI and others; it has no XAUUSD, AUDUSD or USDCAD. |
| Lockbox XAUUSD file | `XAUUSD_M1_202601120101_202610202356.csv` is byte-identical (SHA-256 `d95fca94…99b9`, as in the manifest) to the file Fadi supplied as INZO data. |
| Session hours | INZO's XAUUSD specification ("Trade like a legend") trades 01:01-23:57 server time, which matches the file's first and last bars. |
| Prices against FxPro GOLD | 2026-01-05 to 01-09, 6,840 matched minutes: closes equal in 6.9% of minutes, tick volume in 0.3%. These are two feeds. |

The FX attribution is inferred from the terminals and from the six files being exported together
(2026-10-21, 09:24-09:25). Only XAUUSD was checked against prices.

## Which results use which feed

- **INZO:** everything built on `XAUUSD` and the five FX majors: phases 2-6, the lockbox exam,
  the gold strategies' "XAUUSD" runs (2012 to 2026-01-09) and the lab's 2012-2025 gold periods.
- **FxPro:** every `GOLD_M1_*` run (FxPro GOLD, 2016 on), the demo, the index CFD exports
  (`#US30`, `#USSPX500`, `#USNDAQ100`, `#Germany40`, `#UK100`, `#Japan225`) and the cTrader feed.
- **Dukascopy:** `data/dukascopy/`, as documented in `dukascopy.md`.

## Cost model

`gold_lab.COMMISSION = 0.07` is FxPro Raw's commission ($3.5 a lot a side). The INZO-based runs
pay INZO's recorded spread plus this commission. **INZO charges no commission** (Fadi,
2026-11-22), so the INZO runs over-state cost by $0.07 a trade. They are left as they are: the
error is on the cautious side.

Median spread in New York 02:00-17:00 on weekdays, $ (INZO `XAUUSD` against FxPro `GOLD`, matched
minutes, FxPro summary bars removed):

| Year | INZO | FxPro |
| --- | --- | --- |
| 2016 | 0.32 | 0.29 |
| 2017 | 0.26 | 0.33 |
| 2018 | 0.20 | 0.24 |
| 2019 | 0.23 | 0.25 |
| 2020 | 0.16 | 0.26 |
| 2021 | 0.05 | 0.24 |
| 2022 | 0.05 | 0.25 |
| 2023 | 0.08 | 0.25 |
| 2024 | 0.14 | 0.10 |
| 2025 | 0.15 | 0.10 |
| 2026 (to 01-09) | 0.04 | 0.12 |

On spread alone, neither broker is cheaper in every year. All in (FxPro spread + $0.07, INZO
spread only), INZO is cheaper every year: 2016-2023 by $0.04-0.27 a trade, 2024-2025 by about
$0.02, and in January 2026 by $0.15. MT5 M1 spread is one value per minute and does not show news
spikes or stop-fill slippage. Execution on INZO (stop fills, slippage) has not been measured.

## Not changed

The lockbox manifest is left as sealed. Its `note` says FxPro, and this file corrects it.
