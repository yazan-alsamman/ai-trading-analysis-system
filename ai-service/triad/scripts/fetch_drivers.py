"""Fetch driver M1 history from the local FxPro MT5 terminal (read-only) and build a synthetic DXY.

Usage: python scripts/fetch_drivers.py [start=2016-01-01]
"""
import json
import sys

import pandas as pd

from tsr import mt5feed

start = sys.argv[1] if len(sys.argv) > 1 else "2016-01-01"
end = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
mt5 = mt5feed.connect()
closes, report = {}, []
try:
    for sym in mt5feed.DRIVERS:
        df = mt5feed.fetch_m1(mt5, sym, start, end)
        if df.empty:
            report.append({"name": sym, "rows": 0})
            continue
        report.append(mt5feed.save_split(sym, df))
        closes[sym] = df["close"]
        print(report[-1], flush=True)
finally:
    mt5.shutdown()

if all(s in closes for s in mt5feed.DXY_WEIGHTS):
    dxy = mt5feed.synthetic_dxy({s: closes[s] for s in mt5feed.DXY_WEIGHTS}).to_frame("close")
    report.append(mt5feed.save_split("DXY", dxy))
    print(report[-1])
print(json.dumps(report, indent=1))
