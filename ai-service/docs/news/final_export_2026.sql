-- The single read of the 2026 cTrader final test (PREREG_E7_FINAL.md §8). DO NOT RUN before
-- docs/news/final_freeze.json is committed and Fadi has replied to it. This query selects prices.
-- Read-only; writes one CSV on the client. Bars stop at D + 1 day + 2 h (D = 2026-11-10):
-- candles_1m after that stays unread for news research.
-- Run: psql ... -v ON_ERROR_STOP=1 -f final_export_2026.sql
BEGIN TRANSACTION READ ONLY;
\copy (SELECT c.ts, c.open, c.high, c.low, c.close, c.spread, c.source, c.received_at FROM candles_1m c JOIN instruments i ON i.id = c.instrument_id WHERE i.symbol = 'XAU/USD' AND c.source = 'fxpro_ctrader' AND c.ts >= '2026-01-11 00:00+00' AND c.ts < '2026-11-11 02:00+00' ORDER BY c.ts) TO 'ctrader_xauusd_2026.csv' WITH CSV HEADER
ROLLBACK;
