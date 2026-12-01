"""Read gold ticks that the MT5 terminal already holds (after a manual request in View → Symbols → Ticks)
and save them per day as parquet in data/ticks/GOLD/. Read-only: nothing is sent to the broker.

usage: python scripts/pull_ticks.py 2026-10-01 2026-11-01
Times: MT5 tick times are server wall-clock (Europe/Athens) as epoch → converted to UTC.
Columns: bid, ask, spread, flags (bid/ask change bits). Days that return nothing are listed at the end.
"""
import sys
from datetime import timedelta, timezone

import pandas as pd

from tsr import config
from tsr.mt5feed import connect

start, end = pd.Timestamp(sys.argv[1]), pd.Timestamp(sys.argv[2])
out = config.DATA / "ticks" / "GOLD"
out.mkdir(parents=True, exist_ok=True)
mt5 = connect()
mt5.symbol_select("GOLD", True)
missing = []
for d in pd.date_range(start, end - timedelta(days=1), freq="D"):
    # server day d 00:00 → d+1 00:00 (server time, passed as naive-UTC epoch like MT5 expects)
    a = d.to_pydatetime().replace(tzinfo=timezone.utc)
    b = a + timedelta(days=1)
    t = mt5.copy_ticks_range("GOLD", a, b, mt5.COPY_TICKS_ALL)
    if t is None or len(t) == 0:
        if d.day_of_week < 5:
            missing.append(str(d.date()))
        continue
    df = pd.DataFrame(t)
    ts = (pd.to_datetime(df.time_msc, unit="ms").dt.tz_localize(config.SERVER_TZ, ambiguous="NaT", nonexistent="NaT")
          .dt.tz_convert("UTC"))
    df = pd.DataFrame({"bid": df.bid.to_numpy(), "ask": df.ask.to_numpy(), "flags": df["flags"].to_numpy()},
                      index=pd.DatetimeIndex(ts, name="ts"))
    df = df[df.index.notna() & (df.bid > 0) & (df.ask > 0)]
    df["spread"] = df.ask - df.bid
    df.to_parquet(out / f"{d.date()}.parquet")
    print(f"{d.date()}: {len(df):,} ticks, median spread {df.spread.median():.2f}, "
          f"p99 {df.spread.quantile(.99):.2f}", flush=True)
mt5.shutdown()
print("weekdays with no ticks:", missing if missing else "none")
