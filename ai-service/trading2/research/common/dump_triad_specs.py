"""Dump, per M1 bar, TRIAD's H1 ATR (A, as used for the TREND 1.0 A and SWARM 0.9 A stops) and the TRIAD forced exit for a
signal on that bar (16:55 NY day end, or 5 min before the next USD high-impact release if earlier), using TRIAD's own code
read-only. Output: gold_ai/datasets/raw_cands/triad_bar_specs.parquet (index = bar time UTC; columns A, force_exit_ts).
    D:/trading_senior/.venv/Scripts/python.exe research/common/dump_triad_specs.py
"""
from __future__ import annotations

import os

import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import build_levels, day_end_utc, htf_atr

END = pd.Timestamp("2026-11-05 22:00", tz="UTC")

if __name__ == "__main__":
    HERE = os.path.dirname(os.path.abspath(__file__))
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[bars.index < END]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < END + pd.Timedelta(days=2)]
    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    idx = bars.index
    fe = day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy()))
    nxt = next_news_utc(cal, idx + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~(nxt.notna() & (nxt < fe)), nxt)
    out = pd.DataFrame({"A": A, "force_exit_ts": fe}, index=idx)
    p = os.path.join(HERE, "..", "..", "gold_ai", "datasets", "raw_cands", "triad_bar_specs.parquet")
    out.to_parquet(p)
    print(out.shape, out.index.min(), out.index.max(), out.isna().mean().round(4).to_dict())
