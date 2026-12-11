-- Stage C shadow (STAGE_C_SHADOW_PLAN.md): weekly read-only export of the cTrader 1-minute bars.
-- Bars from 2026-01-11 to now, with spread and received_at (the live test). This selects prices:
-- the CSV stays on the run machine and is never committed. Run on the server, then scp it:
--   psql ... -v ON_ERROR_STOP=1 -f shadow_export.sql
BEGIN TRANSACTION READ ONLY;
\copy (SELECT c.ts, c.open, c.high, c.low, c.close, c.spread, c.source, c.received_at FROM candles_1m c JOIN instruments i ON i.id = c.instrument_id WHERE i.symbol = 'XAU/USD' AND c.source = 'fxpro_ctrader' AND c.ts >= '2026-01-11 00:00+00' ORDER BY c.ts) TO 'ctrader_xauusd_shadow.csv' WITH CSV HEADER
ROLLBACK;
