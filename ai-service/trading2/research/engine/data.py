"""Market data for the engine: M1 bars (Raw account, server time) plus the
columns every strategy and the simulator need."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import NEWS_A, NEWS_B, NEWS_B_WINDOW, NEWS_WINDOWS, POINT, SERVER_TZ, Costs

M1_PATH = "data/processed/gold_m1.parquet"
NEWS_PATH = "data/processed/news.parquet"


def load_bars(costs: Costs, start=None, end=None, path: str = M1_PATH) -> pd.DataFrame:
    """M1 bars with: spread_px (bar spread + safety, price units), atr_d (mean of
    the previous 20 daily ranges, price units), mod (server minute of day), dow."""
    m = pd.read_parquet(path)
    day = m.index.normalize()
    dr = m["high"].groupby(day).max() - m["low"].groupby(day).min()
    m["atr_d"] = dr.rolling(20).mean().shift(1).reindex(day).to_numpy()
    m = m.dropna(subset=["atr_d"])
    # a zero spread is a recording gap (8.7k minutes in 2016, a few hundred a year after):
    # use the last real spread instead, so no trade gets a free entry
    sp = m["spread"].where(m["spread"] > 0).ffill().bfill()
    if costs.spread_model == "profile":
        ref = sp[(sp.index >= "2024-01-01") & (sp.index < "2025-07-01")]
        prof = ref.groupby(ref.index.hour).median()
        sp = pd.Series(prof.reindex(m.index.hour).to_numpy(), index=m.index)
    if costs.spread_model == "zero":
        m["spread_px"] = 0.0
    else:
        m["spread_px"] = (sp + costs.safety_pts) * POINT
    if start is not None:
        m = m[m.index >= start]
    if end is not None:
        m = m[m.index <= end]
    m["mod"] = m.index.hour * 60 + m.index.minute
    m["dow"] = m.index.dayofweek
    return m


def news_events(path: str = NEWS_PATH) -> pd.DataFrame:
    """USD events of category A and B, times in server clock (naive)."""
    n = pd.read_parquet(path)
    n = n[(n["currency"] == "USD") & (n["event"].isin(NEWS_A | NEWS_B))].copy()
    n["t"] = n["time"].dt.tz_convert(SERVER_TZ).dt.tz_localize(None)
    n["cat"] = np.where(n["event"].isin(NEWS_A), "A", "B")
    return n[["t", "event", "cat"]].sort_values("t").reset_index(drop=True)


def add_news(bars: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """entry_blocked: True inside any news window.
    mins_to_a: minutes until the next category-A event (inf if none within 24h)."""
    idx = bars.index
    blocked = np.zeros(len(bars), dtype=bool)
    for t, ev, cat in events[["t", "event", "cat"]].itertuples(index=False):
        pre, post = NEWS_WINDOWS.get(ev, NEWS_B_WINDOW) if cat == "A" else NEWS_B_WINDOW
        a = idx.searchsorted(t - pd.Timedelta(minutes=pre))
        b = idx.searchsorted(t + pd.Timedelta(minutes=post))
        blocked[a:b] = True
    a_times = events.loc[events["cat"] == "A", "t"].drop_duplicates().to_numpy()
    pos = np.searchsorted(a_times, idx.to_numpy(), side="left")
    nxt = np.where(pos < len(a_times), a_times[np.minimum(pos, len(a_times) - 1)], np.datetime64("NaT"))
    mins = (nxt - idx.to_numpy()) / np.timedelta64(1, "m")
    mins = np.where(np.isnan(mins) | (mins > 1440), np.inf, mins)
    out = bars.copy()
    out["entry_blocked"] = blocked
    out["mins_to_a"] = mins
    return out


def load_market(costs: Costs, start=None, end=None) -> pd.DataFrame:
    return add_news(load_bars(costs, start, end), news_events())


@dataclass
class Arrays:
    """Plain numpy views of the bars, used by the simulator loop."""
    time: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread: np.ndarray
    mod: np.ndarray
    dow: np.ndarray
    blocked: np.ndarray
    mins_to_a: np.ndarray

    @classmethod
    def from_frame(cls, b: pd.DataFrame) -> "Arrays":
        return cls(
            time=b.index.to_numpy(), open=b["open"].to_numpy(float), high=b["high"].to_numpy(float),
            low=b["low"].to_numpy(float), close=b["close"].to_numpy(float),
            spread=b["spread_px"].to_numpy(float), mod=b["mod"].to_numpy(int), dow=b["dow"].to_numpy(int),
            blocked=b["entry_blocked"].to_numpy(bool) if "entry_blocked" in b else np.zeros(len(b), bool),
            mins_to_a=b["mins_to_a"].to_numpy(float) if "mins_to_a" in b else np.full(len(b), np.inf),
        )


def higher_tf(bars: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Resample M1 to a higher timeframe. Column `pos` is the M1 position of the
    last bar inside each HTF bar: a signal decided on that HTF close uses it."""
    pos = pd.Series(np.arange(len(bars)), index=bars.index)
    r = bars.resample(rule, label="left", closed="left")
    h = pd.DataFrame({
        "open": r["open"].first(), "high": r["high"].max(), "low": r["low"].min(),
        "close": r["close"].last(), "atr_d": r["atr_d"].last(), "pos": pos.resample(rule, label="left", closed="left").last(),
    }).dropna(subset=["close"])
    h["pos"] = h["pos"].astype(int)
    return h


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()
