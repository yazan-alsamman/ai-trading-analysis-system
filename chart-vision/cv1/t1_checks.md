# CV1 checks before any run (PREREG section 4, fix 7)

Done once, 2026-12-09 18:00-18:30 UTC, on all 90 screenshots (T1a 60 + T1b 30), after Fadi's
approval at 13be875 and after the T1b hashes were frozen (15b67e9). Neither arm has run.
Results per screenshot: `t1_checks.csv`.

1. **Legend close vs archive: 90 of 90 match exactly** (tolerance was one tick). Legend closes were
   read by eye from enlarged crops of each legend. Archive closes come from the Binance public
   archive monthly kline zips (data.binance.vision, spot, 4h / 1d), the row whose open time equals
   the list's last bar. Nothing is excluded.
2. **Pane box** (x0, y0, x1, y1 in screenshot pixels): left 56, top 42 and bottom 570 are fixed by
   the TradingView window (left toolbar, top toolbar, time axis). The right edge is the price axis's
   left edge, which moves with the width of the price labels: taken as the left of the price label
   text minus 9 px (measured on T1-01), then every box was checked by eye against the axis labels on
   all 90. The pane includes the volume bars TradingView draws over it, as in training (`plot_area`).
3. **Live-price label inside the visible range: 19 of 90 yes** (all D1: T1-11, 15, 17, 18, 31, 33,
   35, 36, 39, 40, 53, 54, 55, 56, 57, 59, 60, 76, 80). Found as the filled coloured label (price plus
   countdown) on the price axis, confirmed by eye on the edge crops.
