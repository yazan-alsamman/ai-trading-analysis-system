"""Bar feeds for the live service. Both return CLOSED M1 bars only, UTC-indexed, cleaned like the research data.

MT5Feed     read-only connection to the local FxPro MT5 terminal (symbol GOLD). Nothing here sends orders.
ReplayFeed  historical bars served in chunks, for testing the service end to end.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

from .. import config
from ..data import clean, load_bars, server_to_utc


def _rates_to_df(rates, point: float) -> pd.DataFrame:
    df = pd.DataFrame(rates)
    if df.empty:
        return df
    ts = server_to_utc(pd.Series(pd.to_datetime(df["time"], unit="s")))
    out = pd.DataFrame({"open": df["open"].to_numpy(), "high": df["high"].to_numpy(), "low": df["low"].to_numpy(),
                        "close": df["close"].to_numpy(), "tick_volume": df["tick_volume"].to_numpy(),
                        "spread": df["spread"].to_numpy() * point}, index=pd.DatetimeIndex(ts, name="ts"))
    return out.sort_index()


class MT5Feed:
    def __init__(self, symbol: str = "GOLD", days: int = 120):
        from ..mt5feed import connect
        self.mt5 = connect()
        self.symbol = symbol
        self.days = days
        self.mt5.symbol_select(symbol, True)
        self.point = self.mt5.symbol_info(symbol).point
        end = datetime.now(timezone.utc) + timedelta(days=1)
        start = end - timedelta(days=days + 1)
        parts, a = [], start
        while a < end:                                   # 10-day chunks: large ranges can time out
            b = min(a + timedelta(days=10), end)
            r = self.mt5.copy_rates_range(symbol, self.mt5.TIMEFRAME_M1, a, b)
            if r is not None and len(r):
                parts.append(_rates_to_df(r, self.point))
            a = b
        raw = pd.concat(parts)
        raw = raw[~raw.index.duplicated(keep="last")]
        self.bars = clean(raw.iloc[:-1], "XAUUSD")       # the newest bar is still forming

    def poll(self) -> pd.DataFrame:
        """Fetch recent bars; append newly CLOSED ones. Returns the new closed bars (may be empty)."""
        r = self.mt5.copy_rates_from_pos(self.symbol, self.mt5.TIMEFRAME_M1, 0, 300)
        if r is None or len(r) < 2:
            return self.bars.iloc[0:0]
        df = _rates_to_df(r, self.point).iloc[:-1]       # drop the forming bar
        old_last = self.bars.index[-1]
        if not (df.index > old_last).any():
            return self.bars.iloc[0:0]
        merged = clean(pd.concat([self.bars, df[df.index > old_last]]), "XAUUSD")
        self.bars = merged[merged.index >= merged.index[-1] - pd.Timedelta(days=self.days)]
        return self.bars[self.bars.index > old_last]

    def quote(self) -> tuple[float, float] | None:
        t = self.mt5.symbol_info_tick(self.symbol)
        return (t.bid, t.ask) if t else None


class ReplayFeed:
    """Serves history: the buffer starts `days` before `start`, then grows by `chunk` minutes per poll."""

    def __init__(self, start: str, end: str, days: int = 120, chunk: str = "1D", allow_lockbox: bool = False):
        s, e = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
        allb = load_bars("XAUUSD", str((s - pd.Timedelta(days=days + 2)).date()), str(e.date()),
                         allow_lockbox=allow_lockbox)
        self.all = allb[allb.index < e]
        self.days = days
        self.bars = self.all[self.all.index < s]
        self.edges = pd.date_range(s, e, freq=chunk, tz="UTC")[1:].append(pd.DatetimeIndex([e]))
        self.k = 0

    def poll(self) -> pd.DataFrame:
        if self.k >= len(self.edges):
            return self.all.iloc[0:0]
        last = self.bars.index[-1]
        upto = self.edges[self.k]
        self.k += 1
        new = self.all[(self.all.index > last) & (self.all.index < upto)]
        if len(new):
            self.bars = self.all[(self.all.index >= upto - pd.Timedelta(days=self.days)) & (self.all.index < upto)]
        return new

    def done(self) -> bool:
        return self.k >= len(self.edges)

    def quote(self):
        return None


_ = config  # keep import (paths) for callers that patch config
