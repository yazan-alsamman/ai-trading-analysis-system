# CV-5 pre-registration: reading levels from the chart's pixels, on a fresh T1

**Status: APPROVED by Fadi at commit ab19872, 2026-12-10 14:04 UTC** (email reply to r2). One note
from the approval, binding: G5-02 and G5-05 end 8 hours apart and G5-06 a week earlier, so G5 is
about 4 distinct windows; the report says so. Nothing else changed since ab19872. r1 (ef1f478) was
reviewed by Fadi on 2026-12-10; r2 applies his five fixes and adds the gold shots (section 10).
Nothing in sections 5-6 has run and no T5 screenshot has been taken. Code: `chart-vision/` (branch `claude/project-thread-8qdmlf`, PR 121).

## 1. What it is for

Same place as CV1: when the chart engine cannot use our own candles (another instrument, a
misaligned or unreadable screenshot), the levels shown are the vision LLM's guess. CV1 found the v4
detector's levels closer to the truth than the LLM's but not good enough (median 0.63 ATR against a
0.5 gate), and Fadi accepted that verdict on 2026-12-10.

CV-5 tests a different reader that does not ask any model where the levels are. It reads the price
axis by OCR and every candle's high, low and close by colour, then runs the same `compute_levels`
that defines the truth. The detector is used only to find the candle pane. The question: **are
these levels closer to the true levels than the LLM's, and is their typical error credibly within
0.5 ATR?**

Not a goal, and not tested: direction, entries, exits or any trading outcome. The reader outputs
prices of levels only (Fadi's rule: no direction model).

## 2. Disclosure: what has been seen before this registration

- **The reader was built on CV1's 90 screenshots** after CV1's verdict, when Fadi made them
  exploration only (2026-12-10). Its rules (colour thresholds, legend mask, pane edge, axis fit)
  were tuned while looking at those images and their Binance bars. There, against the truth of
  section 4 (instrument precision), it scored a median error of 0.21 ATR (bootstrap 95% CI 0.17 to
  0.25), 76 of 90 at or under 0.5, OCR axis on 90/90. Against CV1's 2-decimal truth the same run
  gives 0.22 and 77 of 90 (`cv1/explore/results/pixels_summary.json`; `cv1/explore/`, commits
  d49a25c to d1d335e). That number is optimistic by construction; CV-5 is
  the test.
- CV1's images, its symbols (PAXG, BTC, ETH, SOL, XRP, ADA) and their dates are not reused: T5 uses
  eight other symbols (section 4).
- The v4 detector, its training and CV1 are as disclosed in `PREREG_CV1.md` section 2. The v4 file
  is unchanged (section 3).
- No T5 screenshot exists. No archive bar of any T5 window has been downloaded.

## 3. Frozen model and code

**Model: v4** ONNX, unchanged from CV1 (`best.onnx` sha256
`102e1b643f7a53442e17588a287a71346be09874ae7b7afadf37fe72af2e1782`), same inference settings
(`cv1/arms.py`: CPU, 960 px, confidence 0.25, NMS IoU 0.7). Only its `plot_area` box is used.

**Code: commit `5d3a99b`** (5d3a99b55d6937049bce43936f4953fb9fe67cef), files frozen in
`cv5/FROZEN_SHA256SUMS`:

- `chartvision/pixels.py`: OCR of the axis, robust axis fit, candles by colour.
- `cv5/read.py`: the reader (section 5).
- `cv5/score.py`: truth at the instrument's precision, the median interval, the gate.
- `cv5/arms.py`: the runners (CV1's detector and LLM runners pointed at the T5 files, plus the
  reader).
- Reused unchanged from CV1, same hashes: `cv1/extract.py` (side split, at most 3 per side),
  `cv1/score.py` (error and statistics), `cv1/arms.py`, `chartvision/levels.py`.

**OCR**: tesseract 5.3.4 (Ubuntu 24.04 package `tesseract-ocr` 5.3.4-1build5), `eng.traineddata`
sha256 `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`, page mode 6, digits
whitelist. Python 3.13, numpy 2.5.3, Pillow 13.0.0. The version is logged on every reader row; a
different tesseract build is a deviation to report.

No change to thresholds, masks, axis fit or scoring after approval; any change is CV-6 with a new
T1.

## 4. Test set (built once)

**T5: real screenshots, N = 96, Binance spot only.** BNBUSDT, DOGEUSDT, LINKUSDT, LTCUSDT,
AVAXUSDT, DOTUSDT, TRXUSDT, BCHUSDT (none in any CV1 screenshot; BNBUSDT's 2018-2023 candles were
among v4's synthetic training charts, which does not matter here since v4 only finds the pane); 4h and D1; 6 per symbol and
timeframe. Seed 20261214, `cv5/t1_list.csv` (sha256
c55aeb54b5e0993a09808f3fe4b9d096b08eb82d012c64b63a615162e2402554), written by `cv5/make_list.py`
and committed in e707fd9 before any screenshot is taken. Dates as in CV1: the last bar's open time
drawn uniformly from D1 2024-01-01 / 4h 2024-10-15 to 2025-12-31 (TradingView Basic reaches 5,000
bars back), rounded down to the timeframe; every bar shown is before the lockbox. Windows of the
same symbol and timeframe may overlap (as in CV1); the block bootstrap by cell covers that.

**How each is taken**: exactly as CV1 (`PREREG_CV1.md` section 4): TradingView web in Yazan's
browser, default layout and light theme, no indicators, UTC, "Go to" -> "Custom range" so the last
bar sits at the right edge, mouse on the last bar, viewport 1408 x 638, JPEG; the hover label is
checked against the list and logged (`cv5/t1_capture_log.csv`). Taken only after approval. Hashes
(`cv5/t1_SHA256SUMS`) and the log are committed before any arm runs; the zip goes to Drive,
read-only, its sha256 in the repo. Because the project folder re-encodes JPEGs after they are
written (`cv1/T1-60_NOTE.md`), each image is hashed as saved, and the decoded RGB sha256 is recorded
too; a byte change with identical pixels is not a deviation.

**Gold, secondary (Fadi, r1 review): G5, N = 6**, PAXGUSDT 4h, seed 20261216, `cv5/gold_list.csv`
(sha256 b6e7895d3659dbc323a9c0799a1881d3be3bd895edcc21436c203363cae31dfe), from
`make_list.py --gold`: last bars drawn as for T5, a draw rejected when its 150 visible bars overlap
any CV1 PAXGUSDT 4h window (D1 has no room). They may overlap each other (G5-02, G5-05 and G5-06
end within a week of each other). Taken, hashed and checked like T5, run with
`--pattern "G5-*.jpg"`, scored with `run_score.py --list cv5/gold_list.csv`, and reported on their
own as a sanity check, outside H-CV5.

**Checks before any run**, by hand, once, as in CV1: (1) legend close vs the archive's last close,
one tick, a mismatch excludes the shot (`cv5/t1_checks.csv`); (2) whether the live-price label lies
inside the price range.

**Truth.** `compute_levels` with ATR 14 on the 150 bars the screenshot shows, from the Binance
archive, **rounded to the instrument's own precision** (the most decimals among the window's
archive prices), at most 3 per side (Fadi, 2026-12-10). Secondary: the same on the 300 bars ending
at the same bar.

## 5. Primary hypothesis and test

**Arms.**

- LLM arm: identical to CV1's (`cv1/arms.py llm`, production prompt as deployed on the run day,
  first answer kept, an error counts as an empty answer), run in the production backend container.
- Reader arm (`cv5/read.py`), per screenshot:
  1. Plot area: v4's `plot_area` box with the highest confidence (none: no levels).
  2. Axis: OCR on the 85 px strip right of the box; the line through the most labels within
     2.5 px (grid labels are evenly spaced; misreads and off-grid labels fall out); fewer than 3
     agreeing labels: no levels.
  3. Right edge: the leftmost grid label minus 9 px, if right of the box.
  4. Candles: body and wick pixels by colour (TradingView default green and red), rows coloured
     across a quarter of the pane dropped (price lines), the top-left legend corner (560 x 105 px)
     masked, runs wider than one bar cut at the bar pitch.
  5. Levels: `compute_levels` (precision 8) on the read candles, support and resistance pooled.
- Both arms' prices are split around the archive close and cut to 3 per side by the frozen
  `cv1/extract.py` `sides`, as in CV1.

**Error**: CV1's `cv1/score.py` `error` unchanged (symmetric, nearest-level distance in ATR,
capped at 2, a missing side costs 2).

**H-CV5.** Supported only if both hold:

1. The paired differences d = LLM error - reader error are shifted above 0: one-sided Wilcoxon
   signed-rank, Pratt zeros, normal approximation with tie correction, alpha 0.05 (CV1's code).
2. The upper end of a percentile bootstrap 95% interval of the reader's median error is at most
   0.5 ATR (10,000 resamples over screenshots, seed 20261215). This is stricter than CV1's point
   median: the gate has to hold with its uncertainty.

Reported beside it, not gating: Hodges-Lehmann shift with bootstrap CI (seed 20261211) and the
block bootstrap over the 16 symbol x timeframe cells (seed 20261213); the HL sign and the reader's
median per cell; 4h and D1 separately; the live-label subgroup; split by the model that answered;
the 300-bar truth; shots without a usable axis per arm; false levels (more than 1 ATR from every
true level) per arm; the reader's last close against the archive close, in ATR; the reader's point
median error next to its interval; and the reader's levels split around **its own read last close**
instead of the archive close (`e_read_own`), since production has no archive close (Fadi, r1).

## 6. Secondary readings

- **Serving cost**: p50 and p95 time of the reader (detector + OCR + candles) per screenshot on
  the production server, one thread; requirement for serving p95 <= 1.5 s. Why 1.5 s and not CV1's
  1.0 s: CV1's budget covered the detector alone (v4 took 0.63 s per image on one Colab CPU
  thread); the reader adds OCR and the pixel pass (0.22 s p50, 0.29 s p95 in Claude's sandbox on
  the exploration shots), so the budget grows by about that much and keeps the same margin.
- **Theme**: the reader is built for TradingView's default light theme. A dark-theme screenshot is
  out of scope here; production must detect it and fall back (not tested in CV-5).

## 7. Trials

| # | Configuration |
| --- | --- |
| CV-0 to CV-4 | as in PREREG_CV1 (CV-4 = CV1, not supported) |
| CV-5 | the reader of section 5, frozen at 5d3a99b, tested on T5 (and G5) once |

N = 6. Any change after approval is CV-6 onwards with a fresh T1.

## 8. Decision rule, licence, preconditions for serving

If H-CV5 is supported and the serving requirement holds, the reader may replace the LLM's levels
only in the case of section 1 (engine path skipped); the LLM still reads symbol and timeframe.
Otherwise nothing changes in production.

Licence: the reader uses the Ultralytics v4 model only for the plot area, so serving it still
needs the AGPL choice of `PREREG_CV1.md` section 8 (AGPL, Enterprise licence, or an
Apache-licensed or rule-based pane finder, which would be a new trial). Tesseract is Apache-2.0.

Side note from Fadi's review, not CV-5: CV1's checks show the pane is fixed in this capture setup,
so a rule-based pane finder (a later CV-6) would drop Ultralytics and the AGPL question entirely.

## 9. Limits

- Built and tuned on one capture setup (Yazan's browser, layout, theme, viewport). Other layouts,
  zoom levels, themes or chart types (line, Heikin Ashi) are not covered. **The results will say
  that T5 tests this capture setup only** (Yazan's browser, layout, light theme), not TradingView
  screenshots in general.
- Candles under the masked legend corner are not read.
- Binance spot crypto only. No gold in T5 itself: PAXG was used in CV1 and its 2024-2025 dates are
  mostly covered by CV1's windows. Gold gets only the 6 G5 shots (section 4), a sanity check with
  no test.
- The LLM may know 2024-2025 prices (favours the LLM).

## 10. Fadi's r1 review and how r2 answers it

| Fadi's point | r2 |
| --- | --- |
| 1. Section 2 said 76 of 90, `pixels_summary.json` says 77 | Both stated: 76 with this truth, 77 with CV1's 2-decimal truth (section 2) |
| 2. BNBUSDT was in v4's synthetic training | Section 4, with why it does not matter |
| 3. Reader's levels split around its own read last close, beside | Section 5 (`e_read_own` in `cv5/run_score.py`) |
| 4. Why serving moves from 1.0 s to 1.5 s | Section 6 |
| 5. Results say T5 tests this capture setup only | Section 9 |
| Gate: keep the CI upper bound, report the point median beside | Section 5, unchanged gate |
| Gold: 6 PAXG 4h shots, no overlap with CV1, new seed, list before capture | Section 4 (G5) |
| Rule-based pane finder later | Section 8 note |
