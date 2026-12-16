# CV-5 checks before any run (PREREG_CV5 section 4)

Done once, 2026-12-10 ~14:45-14:55 UTC, on all 102 shots (T5 96 + G5 6), after Fadi's approval at
ab19872 and after the hashes were frozen (fa078d3). No arm has run. Per shot: `t1_checks.csv`
(T5) and `gold_checks.csv` (G5).

1. **Legend close vs archive: 102 of 102 within one tick; nothing excluded.** Legend closes were
   OCR'd from the legend line and every one read by eye on enlarged crops. Archive closes are the
   close of the row whose open time equals the list's last bar, in the Binance public archive
   monthly spot kline zips (data.binance.vision, 4h / 1d), fetched in Yazan's Chrome because the
   cloud proxy blocks that host. 101 match exactly; T5-82 (TRXUSDT D1 2024-06-13) shows 0.1170
   against an archive close of 0.11696, which is within the 0.0001 tick TradingView displays for
   TRX there (the archive carries 5 decimals in that window).
2. **Live-price label inside the visible price range: 27 of 96 T5 yes, 0 of 6 G5.** Found as the
   filled coloured label (price plus countdown) on the price axis, by colour detection on the axis
   column and then by eye on crops of every shot. T5-07's label sits under the crosshair label but
   its countdown edge is visible, so it counts as yes. Yes: T5-07, 08, 09, 11, 12, 28, 31, 32, 34,
   35, 49, 55, 56, 58, 74, 75, 76, 77, 78, 79, 80, 81, 83, 92, 93, 94, 95.
