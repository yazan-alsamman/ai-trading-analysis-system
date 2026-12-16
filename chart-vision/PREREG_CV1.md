# CV1 pre-registration: the in-house chart detector on real screenshots

**Status: APPROVED by Fadi at commit 13be875, 2026-12-09 17:37 UTC** (email reply to r2). Two
notes from the approval, binding: (1) T1b's 30 images are hashed and committed with their capture
log before either arm runs, and the hand checks of section 4 apply to T1b too; (2) H-CV1 is also
reported split by the model that answered (hosted vs the Gemini fallback). Nothing else changed
since 13be875.

r1 (commit 00d8a81) was reviewed by Fadi on
2026-12-09 ("approve with fixes, do not sign 00d8a81"); r2 applies his fixes 1-7 and additions
(section 10). Nothing in sections 5-6 has run. Code: `chart-vision/` (branch
`claude/project-thread-8qdmlf`, PR 121).

## 1. What it is for, and what it is not

The chart analysis (`backend/app/vision/engine.py`) takes its levels from our own candles when the
screenshot matches an instrument we store and the last candle aligns. When it does not (another
instrument, a misaligned or unreadable screenshot), the levels shown are the vision LLM's own guess
(`levels_source = "model"`), which is known to be poor at exact prices.

CV1 asks one question: **in that case, are levels read by the detector closer to the true levels
than the LLM's?** The detector finds support and resistance bands, swings, the last candle and the
candle pane in pixels; the price axis ticks the LLM reads in the same call (`price_axis`) turn
pixels into prices.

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
  app-window rendering. **They are never used in CV1, in any test set or for training.**
- No candle after 2023-12-31 has been downloaded or rendered for training; the synthetic test split
  (`--test`, 2024-01-01 to the lockbox) has never been built.
- The LLM's levels have not been scored against any truth.
- The 60 T1 screenshots of section 4 were taken before approval (section 4, "Timeline").

## 3. Frozen model and code

**Model: v4**, YOLO11s, 960 px (Drive `MyDrive/trading-chart-vision/runs/v4/weights/`).

| File | Drive id | Size (bytes) | Drive modified (UTC) | sha256 |
| --- | --- | --- | --- | --- |
| best.onnx | 1vGVldIXYSrnDo5obYHcAnMlKKrFkRZSD | 38,146,079 | 2026-12-07 19:20:22 | `102e1b643f7a53442e17588a287a71346be09874ae7b7afadf37fe72af2e1782` |
| best.pt | 1y96BGBPvUt6Vnz7yuhyHCS-CNbKiiX07 | 19,191,130 | 2026-12-07 19:19:32 | `7728cf128543f7d731c20132620f4fe528cb509a61e7b2d3a230c3108da5c73b` |

Hashes computed by Yazan on Colab, 2026-12-09 17:33 UTC (sizes and times match Drive). Only `best.onnx` is scored; `best.pt` is recorded so the ONNX can be traced to it. Inference fixed
now (`cv1/arms.py`): ultralytics 8.3.240 (pinned in `requirements.txt`), ONNX on CPU, 960 px
letterbox, confidence 0.25, NMS IoU 0.7.

**Code: commit `0927824`** (092782401aebc363a729ec3b781c717542cbd172), with these files frozen (`cv1/FROZEN_SHA256SUMS`):

- `cv1/extract.py`: boxes and LLM answers to level prices (section 5).
- `cv1/score.py`: truth, error and statistics (section 5).
- `cv1/arms.py`: the two runners (section 5).
- `chartvision/levels.py`: the engine's `compute_levels` (tested equal to the backend's own source).

No retraining, threshold, extraction or scoring change after approval; any such change is a new
trial (section 7) and needs a new test set.

## 4. Test sets (each built once)

**T1, primary: real screenshots, N = 90, Binance only.**

- T1a, 60: BINANCE:PAXGUSDT (gold-backed), BTCUSDT, ETHUSDT; 4h and D1; 10 per symbol and
  timeframe. Seed 20261207, `cv1/t1_list.csv` (sha256
  ca2510a1021cd549b82cd591bf2bec3a7e67be85ee3177e350b691f118697d59).
- T1b, 30 (added at Fadi's request): SOLUSDT, XRPUSDT, ADAUSDT; 4h and D1; 5 per symbol and
  timeframe. Seed 20261212, `cv1/t1b_list.csv` (sha256
  470450a05a5eaa6e074238c15091deb2517d8f2f150b5f9863b04b9f4c079770), committed with r2 before any
  of them is taken. Taken only after approval.

Both lists come from `cv1/make_list.py`. Each row is a symbol, a timeframe and the open time (UTC)
of the last bar the screenshot shows, drawn uniformly from the timeframe's start (D1 2024-01-01, 4h
2024-10-15) to 2025-12-31 and rounded down to the timeframe. Every bar shown is before the lockbox.
D1 windows can start in late 2023 (synthetic val period, never train).

Why only 4h and D1 (Yazan, 2026-12-09): the account is on the TradingView Basic plan, which loads at
most 5,000 bars back from today and charges for intraday Replay. On 15m that is about 50 days, so
15m and 1h cannot reach 2024-2025. An earlier 4-timeframe list (sha256 3bc58530...) was dropped for
this reason before any screenshot of it was kept. Intraday is covered only by T2.

**How each is taken.** TradingView web, Yazan's own browser and default layout and theme, no
indicators, chart timezone UTC. "Go to" -> "Custom range" from (last bar - 149 bars) to the last
bar, so the last bar sits at the right edge and no later bar is visible. The mouse rests on the last
bar, so the legend shows that bar's OHLC and the time axis shows its time; that label is checked
against the list and logged (`cv1/t1_capture_log.csv`). Viewport 1408 x 638 CSS px, saved as JPEG.
Known artefacts, the same for detector and LLM: the SELL/BUY buttons; the crosshair lines; and,
when it falls inside the price range, the live-price label and dotted line at the capture day's
(2026) price, not the chart's. No screenshot is replaced except when TradingView fails to load it
(logged).

**Timeline of T1a (corrected in r2).** Yazan chose on 2026-12-09 that the screenshots are taken
before Fadi approves. Claude took them in Yazan's browser, in list order:

- 15:53 UTC, commit 208901e: the 4-timeframe list (later dropped, see above).
- 16:11-16:17 UTC: T1-01 to T1-18 taken from the 4h/D1 list **before** that list was committed.
- 16:17 UTC, commit e5a1b3a: the 4h/D1 list committed. `make_list.py` regenerates it byte for byte
  from seed 20261207 (sha256 above), so the 18 earlier shots follow the same list.
- 16:17-16:31 UTC: T1-19 to T1-60 taken. 16:31 UTC, commit 00d8a81: image hashes frozen
  (`cv1/t1_SHA256SUMS`) with the capture log. Every logged last-bar time matches the list.

The images are not in this public repo. The zip is on Drive (`trading-chart-vision/cv1-t1.zip`,
id 1Jm5_qPH2T8NBSl8tjHcHOWfzyvZ7vVAF, set read-only 2026-12-09), its sha256 in `cv1/t1_zip.sha256`.
Neither the detector nor any LLM has been run on them, and the images are not opened again until
approval.

**Checks before any run (fix 7), by hand, once, all in one sitting, before either arm runs:**

1. Legend close vs archive: the close in each screenshot's legend is compared with the last bar's
   close in the Binance public archive. Tolerance one tick (the symbol's price step). A mismatch
   excludes the screenshot from every analysis and is logged with both values
   (`cv1/t1_checks.csv`).
2. Pane box: the candle pane is drawn by hand as a box (for section 6).
3. Live-price label: whether the live-price label lies inside the visible price range (yes/no).

**Truth (fix 1).** Primary: `compute_levels` on the **150 bars the screenshot shows**, from the
Binance public archive (same exchange as the chart, so the same candles), with ATR 14 (Wilder) on
the same 150 bars. Secondary: the engine's own reading, `compute_levels` on its `LOOKBACK` = 300
bars ending at the same bar, with its ATR. Truth keeps at most 3 levels per side (the engine's
`MAX_LEVELS`).

**T2, secondary: synthetic test split.** `chartvision.dataset --test` on Binance 2024-01-01 to
2025-12-31: 1,000 plain images (seed 20261209) and 1,000 app-style images (`--app 1.0`, seed
20261210). Labels by construction, as for training.

## 5. Primary hypothesis and test (T1)

**The two arms (fix 5).**

- LLM arm: the production prompt called directly (`app.vision.gemini.analyse`: the hosted model
  first, then Gemini, as deployed on the run day), language "en", no symbol or timeframe hints, the
  answer passed through `finalize`; the engine path is bypassed. One call per screenshot, the first
  answer kept; an error counts as an empty answer. Recorded per screenshot: the model id that
  answered, `PROMPT_VERSION` and the prompt's sha256, the temperatures (hosted 0.0, Gemini 0.2),
  the UTC time.
- Detector arm: v4 ONNX as frozen in section 3. Its prices use the `price_axis` of **the same LLM
  call** that is scored as the LLM arm.

**Level extraction (`cv1/extract.py`, fix 3).**

1. Axis: the production rule (`schemas._axis`: at least two ticks, distinct prices, a higher price
   higher in the image, spread >= 10% of the image height). Of the kept ticks, the two farthest
   apart in y define a linear price scale. No usable axis: the detector arm has no levels.
2. Band to price: classes `support` and `resistance`, confidence >= 0.25; the box centre
   ((y1 + y2) / 2) mapped through the scale. The class name is not used for the side.
3. Side, for both arms: below or above the last bar's archive close (equal to the legend close
   after check 1). A price equal to it is dropped. The LLM's support and resistance lists are
   pooled and re-split the same way.
4. At most 3 per side, nearest to that close first.

**Error of one screenshot (`cv1/score.py`, fix 2), in ATR of the truth.** Per side, with true
levels T and predicted P: cost(x, S) = min(distance from x to the nearest level of S / ATR, 2), and
2 when S is empty. The side's error is the mean of (mean cost of T against P) and (mean cost of P
against T); a direction whose source set is empty is left out, a side with both empty is left out.
The screenshot's error is the mean over its sides. So a missed level and a false level both cost,
each at most 2 ATR.

**H-CV1 (fix 6).** The paired differences d = (LLM error - detector error) per screenshot are
shifted above 0.

- Test: one-sided Wilcoxon signed-rank on all screenshots of T1 that pass check 1, alpha 0.05,
  **Pratt's** handling of zero differences (zeros ranked, then their ranks dropped), normal
  approximation with tie correction, no continuity correction.
- Effect: Hodges-Lehmann estimate of the shift (median of the Walsh averages) with a percentile
  bootstrap 95% interval over screenshots (10,000 resamples, seed 20261211).
- Supported only if p < 0.05 **and** the detector's median error is at most 0.5 ATR.
- Reported beside it, not gating: a block bootstrap 95% interval resampling whole symbol x
  timeframe cells (12 cells, 10,000 resamples, seed 20261213); the sign of the HL estimate in each
  cell; T1a (60) and T1b (30) separately; the subgroup with the live-price label inside the range
  (check 3); the share without a usable axis; false levels (predicted more than 1 ATR from every
  true level) per method; the same test against the secondary (300-bar) truth.

## 6. Secondary readings (not gating H-CV1)

- **Detector parts on T1**: last candle found (its box covers the true last bar's x and the bar's
  high and low within 1% of the pane height); candle pane IoU >= 0.9 against the hand-drawn box
  (check 2); swing tips in price (each true pivot of the 150 bars matched within 0.25 ATR and 1
  bar). Rates with Wilson 95% intervals.
- **T2**: mAP50 and mAP50-95 per class, plain and app-style. A drop of more than 0.05 mAP50 from
  val (0.854 plain, 0.871 app) is reported as a generalisation warning.
- **Serving**: p50 and p95 latency of the ONNX model on the production server, one thread, inside a
  container capped at 512 MB. Requirement for any serving: p95 <= 1.0 s and peak memory <= 400 MB.

## 7. Trials

| # | Configuration |
| --- | --- |
| CV-0 to CV-3 | v0-v3, synthetic val only (section 2), not tested |
| CV-4 | v4 and the code as frozen in section 3, tested on T1 and T2 once |

N = 5. Any later model, threshold, extraction or scoring change is CV-5 onwards and needs a fresh T1
(new seed, new dates), because T1 is read once. An Apache-licensed detector (section 8) would be
one of these.

## 8. Decision rule, licence, preconditions for serving

The detector may replace the LLM's levels (only when the engine path is skipped) if H-CV1 is
supported and the serving requirement of section 6 holds. Otherwise nothing changes in production.

Licence (Fadi, r1 review): the repository has **no LICENSE file**, so it is not AGPL today, and
Ultralytics is AGPL-3.0. Before any serving, Yazan and Fadi choose one of: (a) put the service
under AGPL-3.0; (b) buy an Ultralytics Enterprise licence; (c) move to an Apache-licensed detector,
which is a new trial (CV-5+). This does not block running CV1.

## 9. Limits

- The LLM may have seen 2024-2025 prices of these coins in training, which could help it name
  levels from memory rather than from the image. This favours the LLM, not the detector.
- The detector depends on the LLM's axis reading; an axis error hurts both arms.
- Binance spot only (Fadi, r1): no OANDA or broker gold, so no claim about XAUUSD screenshots.

## 10. Fadi's r1 review and how r2 answers it

| Fadi's point | r2 |
| --- | --- |
| 1. Truth on the 150 visible bars | Section 4 Truth; 300-bar engine truth secondary |
| 2. Error: max 3 per side, symmetric, capped 2 ATR | Section 5 Error; `cv1/score.py` |
| 3. Freeze ONNX sha, commit, Drive time; extraction as code with hash | Section 3; `cv1/extract.py` |
| 4. Timeline wording | Section 4 Timeline |
| 5. LLM arm defined, same call's axis | Section 5 arms; `cv1/arms.py` |
| 6. Shift > 0, HL + bootstrap CI, zero handling | Section 5 (Pratt) |
| 7. Legend close vs archive, pane boxes, before any run | Section 4 checks |
| Block bootstrap, cell signs, live-label subgroup | Section 5, reported beside |
| LLM may know 2024-2025 | Section 9 |
| Zip hash in repo, Drive read-only | Section 4 (`cv1/t1_zip.sha256`) |
| OANDA screenshots never used | Section 2 |
| README "YOLO nano" | Fixed (v4 is YOLO11s) |
| Binance only; N = 90 (+30 SOL/XRP/ADA, new seed) | Section 4 T1b |
| Do not open the pre-approval images | Section 4 |
| AGPL | Section 8 |
