"""Phase 0 data-quality report. Market statistics come from the dev set only; the lockbox
gets structural checks only (counts, duplicates, OHLC validity), so its prices stay unseen.

Usage: python scripts/data_quality.py XAUUSD
"""
import sys

import numpy as np
import pandas as pd

from tsr import config
from tsr.data import load_bars, lockbox_path

symbol = sys.argv[1]
df = load_bars(symbol)
out: list[str] = [f"# Data quality: {symbol} M1 (dev set)\n",
                  f"Dev range: {df.index[0]} → {df.index[-1]} UTC, {len(df):,} bars.\n"]


def structural(d: pd.DataFrame) -> dict:
    o, h, l, c = d.open, d.high, d.low, d.close
    return {
        "duplicate timestamps": int(d.index.duplicated().sum()),
        "unsorted": int((~d.index.to_series().diff().dropna().gt(pd.Timedelta(0))).sum()),
        "high < max(open,close)": int((h < np.maximum(o, c)).sum()),
        "low > min(open,close)": int((l > np.minimum(o, c)).sum()),
        "non-positive prices": int((d[["open", "high", "low", "close"]] <= 0).any(axis=1).sum()),
        "negative spread": int((d.spread < 0).sum()),
    }


out.append("## Structural checks\n| check | dev | lockbox |\n|---|---|---|")
lock = pd.read_parquet(lockbox_path(symbol))
s_dev, s_lock = structural(df), structural(lock)
for k in s_dev:
    out.append(f"| {k} | {s_dev[k]} | {s_lock[k]} |")
out.append(f"\nLockbox: {len(lock):,} bars, {lock.index[0]} → {lock.index[-1]} (prices not examined).\n")

# --- coverage
ts = df.index.to_series()
days = ts.dt.date
per_year = pd.DataFrame({"bars": ts.groupby(ts.dt.year).size(),
                         "trading_days": days.groupby(ts.dt.year).nunique()})
per_year["bars_per_day"] = (per_year.bars / per_year.trading_days).round(0)
out.append("## Coverage by year\n" + per_year.to_markdown() + "\n")

# --- gaps
gap = ts.diff().dt.total_seconds().div(60)
prev = ts.shift()
g = pd.DataFrame({"prev": prev, "ts": ts, "gap_min": gap}).dropna()
weekend = g.gap_min >= 24 * 60
# daily break: ~60 min gap starting at 21:00/22:00 UTC (17:00 New York)
ny_close = g.ts.dt.tz_convert("America/New_York").dt.hour.isin([17, 18])
daily_break = (g.gap_min >= 50) & (g.gap_min <= 75) & ny_close
small = g[(g.gap_min > 1) & (g.gap_min < 50)]
large = g[(g.gap_min >= 50) & ~weekend & ~daily_break]
expected_minutes = len(df) + small.gap_min.sub(1).sum()
out.append("## Gaps\n"
           f"- Weekend gaps: {int(weekend.sum())}\n"
           f"- Daily-break gaps (17:00 New York): {int(daily_break.sum())}\n"
           f"- Short intraday holes (2–49 min): {len(small):,}, missing minutes {int(small.gap_min.sub(1).sum()):,} "
           f"({small.gap_min.sub(1).sum() / expected_minutes:.3%} of session minutes)\n"
           f"- Other gaps ≥50 min (holidays / outages): {len(large)}\n")
out.append("Daily-break resume time in New York time (validates the timezone; should be 18:00):\n")
resume_ny = g[daily_break].ts.dt.tz_convert("America/New_York").dt.strftime("%H:%M").value_counts()
out.append(resume_ny.head(5).to_frame("count").to_markdown() + "\n")
out.append("Largest non-weekend gaps:\n")
out.append(large.sort_values("gap_min", ascending=False).head(15)
           .assign(gap_h=lambda x: (x.gap_min / 60).round(1))[["prev", "ts", "gap_h"]]
           .to_markdown(index=False) + "\n")

# --- spread
sp = df.spread.groupby(df.index.year).describe(percentiles=[.5, .9, .99])[["50%", "90%", "99%", "max"]]
sp["zero_share"] = (df.spread == 0).groupby(df.index.year).mean().round(4)
out.append("## Spread ($ per oz) by year\n" + sp.round(3).to_markdown() + "\n")
hour_sp = df.spread.groupby(df.index.hour).median()
out.append("Median spread by UTC hour (widest 5):\n" + hour_sp.sort_values(ascending=False).head(5)
           .to_frame("median_spread").to_markdown() + "\n")

# --- outlier bars: range far beyond the local norm
rng = df.high - df.low
norm = rng.rolling(600, min_periods=100).median()
ratio = (rng / norm).replace([np.inf], np.nan)
jump = (df.open - df.close.shift()).abs()
jump_ratio = (jump / norm).replace([np.inf], np.nan)
flat = ((df.open == df.high) & (df.high == df.low) & (df.low == df.close)).mean()
out.append("## Outliers\n"
           f"- Bars with range > 30× local median: {int((ratio > 30).sum())}\n"
           f"- Open-vs-previous-close jumps > 30× local median range: {int((jump_ratio > 30).sum())}\n"
           f"- Flat bars (O=H=L=C): {flat:.3%}\n")
top = pd.DataFrame({"range": rng, "x_median": ratio.round(1), "spread": df.spread}).dropna()
out.append("Top 10 bars by range ÷ local median:\n" +
           top.sort_values("x_median", ascending=False).head(10).to_markdown() + "\n")

config.REPORTS.mkdir(exist_ok=True)
path = config.REPORTS / f"phase0_data_quality_{symbol}.md"
path.write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
