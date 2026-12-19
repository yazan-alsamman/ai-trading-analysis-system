"""Project-wide constants. Changing LOCKBOX_START after development starts invalidates the lockbox."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# TSR_DATA points at a data folder kept elsewhere (e.g. the old D:\trading_senior\data); default <triad>/data
DATA = Path(os.environ.get("TSR_DATA", ROOT / "data"))
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
LOCKBOX_DIR = DATA / "lockbox"
REPORTS = ROOT / "reports"

# FxPro MT5 server clock: Europe/Athens (EET/EEST). Verified in Phase 0: the gold
# daily break sits at 00:00-01:00 server time all year, and moves to 23:00 only in the
# weeks where US and EU DST switch on different dates.
SERVER_TZ = "Europe/Athens"

# Everything at or after this UTC instant is the final one-shot test set.
# Never load it during research, feature design, model fitting or threshold tuning.
LOCKBOX_START = "2026-01-10 00:00:00+00:00"

SYMBOLS = {
    # point = price value of 1 MT5 "point" (the unit of the <SPREAD> column)
    "XAUUSD": {"point": 0.01, "m1_start": "2016-01-01", "drop_ny_17": True},
    # FxPro "SILVER": 5000 oz per lot, point 0.001. Built from the MT5 API pull (data/*/drivers/SILVER_M1).
    "XAGUSD": {"point": 0.001, "m1_start": "2016-01-01", "drop_ny_17": True},
    # FX majors from the MT5 API pull. FX trades through the 17:00 NY hour, so nothing is dropped there.
    "EURUSD": {"point": 0.00001, "m1_start": "2016-01-01", "drop_ny_17": False},
    "GBPUSD": {"point": 0.00001, "m1_start": "2016-01-01", "drop_ny_17": False},
    "USDJPY": {"point": 0.001, "m1_start": "2016-01-01", "drop_ny_17": False},
    "USDCAD": {"point": 0.00001, "m1_start": "2016-01-01", "drop_ny_17": False},
    "USDCHF": {"point": 0.00001, "m1_start": "2016-01-01", "drop_ny_17": False},
    # FxPro "#USNDAQ100" spot index CFD (1 contract per lot), ~23h/day with the 17:00 NY break.
    "NAS100": {"point": 0.01, "m1_start": "2016-03-01", "drop_ny_17": True},
    # FxPro "BITCOIN" CFD, 1 BTC per lot, trades 7 days a week.
    # Spreads are 0 (unrecorded) before 2022; 2022–2025 medians were 0.10–0.21% of price, so 0.15% is used there.
    "BTCUSD": {"point": 0.01, "m1_start": "2017-01-01", "drop_ny_17": False, "zero_spread_pct": 0.0015},
}
