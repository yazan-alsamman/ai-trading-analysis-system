# CV1 pre-registration: the in-house chart detector on real screenshots

**Status: DRAFT 2026-12-07, not approved.** Written for Yazan first, then Fadi. Nothing in sections
3-6 has run. Code: `chart-vision/` (branch `claude/project-thread-8qdmlf`, PR 121).

## 1. What it is for, and what it is not

The chart analysis (`backend/app/vision/engine.py`) takes its levels from our own candles when the
screenshot matches an instrument we store and the last candle aligns. When it does not (another
instrument, a misaligned or unreadable screenshot), the levels shown are the vision LLM's own guess
(`levels_source = "model"`), which is known to be poor at exact prices.

CV1 asks one question: **in that case, are levels read by the detector closer to the true levels
than the LLM's?** The detector finds swing highs and lows, support and resistance bands, the last
candle and the candle pane in pixels; the price axis ticks the LLM already reads (`price_axis`, label
and height) turn pixels into prices.

Not a goal, and not tested: direction, entries, exits or any trading outcome. The detector outputs
geometry only and never a buy or sell (Fadi's rule: no direction model). Its output only replaces
the LLM's levels in the case above; the engine path is unchanged.

## 2. Disclosure: what has been seen before this registration

- Five detector versions were trained on synthetic charts (candles from the Binance public archive,
  2018-2023; labels from a copy of the engine's `compute_levels`). Each was chosen and compared on
  the same 400 synthetic val images (`ds_ref`, end dates 2022-2023): v0 0.584, v1 0.702, v2 0.787,
  v3 0.858, v4 0.854 mAP50. That val set has been read five times and is **not** held out.
- v4 was also scored once on 300 app-style val images (0.871) and chosen over v3 on them.
- Four real TradingView screenshots (OANDA XAUUSD 1h, 4h, D1; EURUSD 15m; last bars on
  2026-12-07, after the lockbox start) were looked at with v3 and v4 by eye. They led to v4's
  app-window rendering. They are not part of any test below and are never used for training.
- No candle after 2023-12-31 has been downloaded or rendered; the synthetic test split
  (`--test`, 2024-01-01 to the lockbox) has never been built.
- The LLM's levels have not been scored against any truth.

## 3. Frozen model

**v4** (`MyDrive/trading-chart-vision/runs/v4/weights/best.pt` and `best.onnx`, YOLO11s, 960 px).
Its sha256 and the code commit are recorded here at freeze, before any test image is made. Inference
settings fixed now: ONNX on CPU, 960 px letterbox, confidence 0.25, NMS IoU 0.7. No retraining,
threshold change or post-processing change after freeze; any such change is a new trial (section 7)
and needs a new test set.

## 4. Test sets (each built once)

**T1, primary: real screenshots.** 60 TradingView screenshots of BINANCE:PAXGUSDT (gold-backed),
BTCUSDT and ETHUSDT, 20 each, timeframes 4h and D1 (10 each per symbol). Each shows 150 bars whose
last bar is a time drawn at random (seed 20261207): D1 from 2024-01-01, 4h from 2024-10-15, both to
2025-12-31, so every bar shown is before the lockbox (D1 windows can start in late 2023, which is the
synthetic val period, never train). The list of (symbol, timeframe, last-bar time) is
`cv1/t1_list.csv`, made by `cv1/make_list.py` and committed 2026-12-09 (sha256
ca2510a1021cd549b82cd591bf2bec3a7e67be85ee3177e350b691f118697d59) before any screenshot of it.

Why only 4h and D1 (Yazan, 2026-12-09): the account is on the TradingView Basic plan, which loads
at most 5,000 bars back from today and charges for intraday Replay. On 15m that is about 50 days, so
15m and 1h cannot reach 2024-2025. An earlier 4-timeframe list (sha256 3bc58530...) was dropped for
this reason before any screenshot of it was kept. Intraday is covered only by T2.

How each is taken: TradingView web, Yazan's own browser and default layout and theme, no
indicators. Chart timezone UTC. "Go to" -> "Custom range" from (last bar - 149 bars) to the last
bar, so the last bar sits at the right edge and no later bar is visible. The mouse rests on the last
bar, so the legend shows that bar's OHLC and the time axis shows its time; that label is checked
against the list and logged (`capture_log.csv`). Viewport 1408 x 638 CSS px, saved as JPEG. Known
artefacts, the same for detector and LLM: the SELL/BUY buttons and, when it falls inside the price
range, the live-price label and its dotted line show the price on the capture day (2026), not the
chart's; the crosshair lines are visible.

**Taken before approval (disclosure).** Yazan chose on 2026-12-09 that the screenshots are taken
now, before Fadi approves this plan. Claude took them in Yazan's browser in list order. Neither the
detector nor any LLM has been run on them, and none will be until approval; no screenshot is
replaced except when TradingView fails to load it (logged).
All 60 were taken on 2026-12-09 between 16:11 and 16:31 UTC; every logged last-bar time matches
the list. The images are not in this public repo (Drive `trading-chart-vision/cv1-t1.zip`); their
hashes are frozen in `cv1/t1_SHA256SUMS` and the log in `cv1/t1_capture_log.csv`.

Truth: the engine's `compute_levels` on the `LOOKBACK` bars ending at the screenshot's last bar,
from the Binance public archive (the same exchange as the chart, so the same candles). This is the
same computation the product uses when it aligns, so "true levels" means "what the engine would
show".

**T2, secondary: synthetic test split.** `chartvision.dataset --test` on Binance 2024-01-01 to
2025-12-31: 1,000 plain images (seed 20261209) and 1,000 app-style images (`--app 1.0`, seed
20261210). Labels by construction, as for training.

## 5. Primary hypothesis and test (T1)

For each screenshot and each method (detector, LLM), take its support and resistance prices. For
each true level, the error is the distance to the nearest predicted level of the same side, in ATR
(the engine's ATR 14 at the last bar); a true level with no prediction on its side counts 2 ATR.
The screenshot's error is the mean over its true levels.

- **H-CV1**: the detector's median screenshot error is below the LLM's.
- **Test**: paired difference (LLM error - detector error) per screenshot, one-sided Wilcoxon
  signed-rank, alpha 0.05, plus a bootstrap 95% interval of the median difference (10,000
  resamples, seed 20261211). Supported only if p < 0.05 **and** the detector's median error is at
  most 0.5 ATR.
- The LLM is the production pipeline as deployed on the day of the run (model and prompt recorded),
  one call per screenshot, its first answer kept. Screenshots where the LLM reads no price axis
  count for both methods with the 2 ATR rule (the detector needs those ticks too).
- Reported beside it, not gating: per symbol and timeframe; the share of screenshots where
  the axis could not be read; false levels (predicted levels more than 1 ATR from every true
  level), per method.

## 6. Secondary readings (not gating H-CV1)

- **Detector parts on T1**: last candle found (its box covers the true last bar's x and the bar's
  high and low within 1% of the pane height); candle pane IoU >= 0.9 against the pane drawn by hand
  once per screenshot before any detector run; swing tips in price (each true pivot of the last 120
  bars matched within 0.25 ATR and 1 bar). Reported as rates with Wilson 95% intervals.
- **T2**: mAP50 and mAP50-95 per class, plain and app-style. Expected near val; a drop of more than
  0.05 mAP50 from val (0.854 plain, 0.871 app) is reported as a generalisation warning.
- **Serving**: p50 and p95 latency of the ONNX model on the production server, one thread, inside a
  container capped at 512 MB. Requirement for any serving: p95 <= 1.0 s and peak memory <= 400 MB.

## 7. Trials

| # | Configuration |
| --- | --- |
| CV-0 to CV-3 | v0-v3, synthetic val only (section 2), not tested |
| CV-4 | v4 as frozen in section 3, tested on T1 and T2 once |

N = 5. Any later model, threshold or level-extraction change is CV-5 onwards and needs a fresh T1
(new seed, new dates) because T1 is read once.

## 8. Decision rule and preconditions for serving

The detector may replace the LLM's levels (only when the engine path is skipped) if H-CV1 is
supported and the serving requirement of section 6 holds. Otherwise nothing changes in production.

Before any serving, independent of the result: a licence decision on Ultralytics (AGPL-3.0; the
repository is public, so the obligation to publish source is already met, but it must be agreed) or
a move to an Apache-licensed detector, which would be a new trial.

## 9. Open points for Fadi

1. T1 uses Binance pairs so truth comes from the same candles. OANDA XAUUSD would be closer to what
   users upload, but needs a matching gold feed for 2024-2025 (Dukascopy has been unreliable). Keep
   Binance only, or add OANDA XAUUSD as a named secondary if a feed is available?
2. N = 60 screenshots: enough for a paired Wilcoxon to detect a median difference of about 0.3 ATR
   if the per-screenshot spread is about 0.8 ATR (rough estimate, no pilot data). Raise to 90?
3. ~~Who takes the screenshots~~ Decided by Yazan 2026-12-09: Claude takes them in Yazan's browser,
   before approval (see section 4), in the order of `cv1/t1_list.csv`.
