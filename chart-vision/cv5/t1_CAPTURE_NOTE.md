# CV-5 capture note (T5 + G5)

- 102 shots (T5-01..96, G5-01..06) taken 2026-12-10 ~14:08-14:43Z, after Fadi's approval at ab19872,
  in Yazan's Chrome, TradingView web, method as CV1 (Go to -> Custom range, hover last bar).
- Every hover label matched the list (`t1_capture_log.csv`, column `last_bar_seen`); 0 mismatches.
- Capture order differs from list order inside some symbols (D1 before 4h for LTC, DOT, BCH);
  the log holds the actual capture times. No shot was retaken after viewing its content.
- Deviation (cosmetic): saved images are 1408 x 636, not 1408 x 638 as written in the PREREG
  (CV1 images were 638). Same window and layout; 2 px less height in the browser viewport.
  The reader and LLM arms take any image size; nothing in the frozen code depends on it.
- `t1_SHA256SUMS` = bytes as saved; `t1_RGB_SHA256SUMS` = sha256 of decoded RGB pixels
  (a later byte change with identical pixels is not a deviation).
- No arm has been run on these images at the time of this commit.
