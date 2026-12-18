"""Audit an MT5 M1 bar export (tab separated, <DATE> <TIME> ... <SPREAD>).

Usage: python research/data_audit.py <csv path>
Prints a plain-text report: where real M1 data starts, coverage per year,
gaps, OHLC sanity, outliers, session hours and spread by hour.
"""
import sys

import numpy as np
import pandas as pd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


def load(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, sep="\t")
    df.columns = [c.strip("<>").lower() for c in df.columns]
    df["time"] = pd.to_datetime(df["date"] + " " + df["time"], format="%Y.%m.%d %H:%M:%S")
    return df.drop(columns=["date"]).set_index("time")


def section(title: str) -> None:
    print("\n" + "=" * 80 + "\n" + title + "\n" + "=" * 80)


def main(path: str) -> None:
    df = load(path)
    section("1. File")
    print(f"rows={len(df):,}  first={df.index[0]}  last={df.index[-1]}")
    print(f"duplicate timestamps={df.index.duplicated().sum()}  monotonic={df.index.is_monotonic_increasing}")

    # --- where does real M1 data start? (first day with > 500 bars)
    per_day = df.groupby(df.index.normalize()).size()
    dense = per_day[per_day > 500]
    m1_start = dense.index[0]
    section("2. Granularity")
    print(f"first day with >500 bars (real M1 start): {m1_start.date()}")
    pre = df[df.index < m1_start]
    if len(pre):
        d = pre.index.to_series().diff().dropna()
        print(f"before that: {len(pre):,} rows, typical step = {d.mode().iloc[0]}")

    m1 = df[df.index >= m1_start].copy()

    # --- coverage per year
    section("3. Coverage per year (M1 part)")
    g = m1.groupby(m1.index.year)
    cov = pd.DataFrame({
        "rows": g.size(),
        "days": g.apply(lambda x: x.index.normalize().nunique()),
        "first": g.apply(lambda x: x.index[0]),
        "last": g.apply(lambda x: x.index[-1]),
        "spread0_%": g["spread"].apply(lambda s: round((s == 0).mean() * 100, 1)),
        "spread_med": g["spread"].median(),
        "vol>0_%": g["vol"].apply(lambda s: round((s > 0).mean() * 100, 1)),
    })
    cov["bars/day"] = (cov["rows"] / cov["days"]).round(0)
    print(cov.to_string())

    # --- gaps inside the week (ignore weekend and daily break)
    section("4. Gaps > 5 min inside trading time")
    t = m1.index.to_series()
    gap = t.diff()
    big = gap[gap > pd.Timedelta(minutes=5)]
    prev = t.shift(1)[big.index]
    weekend = (prev.dt.dayofweek == 4) & (big.index.dayofweek.isin([0, 6]))
    weekend |= big > pd.Timedelta(hours=40)
    daily_break = (big <= pd.Timedelta(minutes=70)) & (big.index.hour.isin([1]))
    real = big[~weekend & ~daily_break]
    print(f"all gaps>5m={len(big):,}  weekend={int(weekend.sum()):,}  daily break={int(daily_break.sum()):,}  other={len(real):,}")
    yearly = real.groupby(real.index.year).agg(["count", "max"])
    print(yearly.to_string())
    print("\nlongest 15 'other' gaps (gap ends at):")
    print(real.sort_values(ascending=False).head(15).to_string())

    # --- OHLC sanity
    section("5. OHLC sanity")
    bad_hi = (m1["high"] < m1[["open", "close"]].max(axis=1)).sum()
    bad_lo = (m1["low"] > m1[["open", "close"]].min(axis=1)).sum()
    nonpos = (m1[["open", "high", "low", "close"]] <= 0).any(axis=1).sum()
    flat = ((m1["high"] == m1["low"])).mean() * 100
    print(f"high<max(o,c)={bad_hi}  low>min(o,c)={bad_lo}  non-positive={nonpos}  flat bars={flat:.2f}%")

    # --- outliers: bar range and bar-to-bar jumps vs rolling median range
    rng = m1["high"] - m1["low"]
    med = rng.rolling(1440, min_periods=200).median()
    spikes = m1[(rng > 25 * med) & (rng > 5)]
    jump = (m1["open"] - m1["close"].shift(1)).abs()
    same_session = gap.reindex(m1.index) <= pd.Timedelta(minutes=1)
    jumps = m1[(jump > 25 * med) & (jump > 5) & same_session]
    print(f"range spikes (>25x median and >$5)={len(spikes)}  open-vs-prev-close jumps (consecutive minutes)={len(jumps)}")
    if len(spikes):
        print("\nlargest range spikes:")
        print(spikes.assign(range=rng[spikes.index], med=med[spikes.index].round(2))
              .sort_values("range", ascending=False).head(12)[["open", "high", "low", "close", "spread", "range", "med"]].to_string())
    if len(jumps):
        print("\nlargest jumps:")
        print(jumps.assign(jump=jump[jumps.index]).sort_values("jump", ascending=False)
              .head(12)[["open", "close", "spread", "jump"]].to_string())

    # --- session hours (server time) in the last full year
    last_year = m1.index[-1].year - 1
    ly = m1[m1.index.year == last_year]
    section(f"6. Server-time session shape ({last_year})")
    hours = ly.groupby(ly.index.hour).size()
    print("bars per server hour:", dict(hours))
    first_bar = ly.groupby(ly.index.normalize()).apply(lambda x: x.index[0].strftime("%H:%M"))
    last_bar = ly.groupby(ly.index.normalize()).apply(lambda x: x.index[-1].strftime("%H:%M"))
    print("first bar of day (most common):", first_bar.value_counts().head(3).to_dict())
    print("last bar of day (most common):", last_bar.value_counts().head(3).to_dict())
    # DST check: does the daily break move during the US/EU DST mismatch weeks?
    mar = ly[(ly.index.month == 3) & (ly.index.day <= 31)]
    fb = mar.groupby(mar.index.normalize()).apply(lambda x: x.index[0].strftime("%H:%M"))
    print("first bar per day in March (DST mismatch check):", fb.value_counts().to_dict())

    # --- spread by hour (points of 0.01) for the last 2 full years
    section("7. Spread by server hour, last 2 full years (points, 1 point = $0.01)")
    rec = m1[(m1.index.year >= last_year - 1) & (m1.index.year <= last_year)]
    sp = rec.groupby(rec.index.hour)["spread"].describe(percentiles=[0.5, 0.9, 0.99])[["mean", "50%", "90%", "99%", "max"]]
    rng_h = (rec["high"] - rec["low"]).groupby(rec.index.hour).mean() * 100
    sp["avg_range_pts"] = rng_h.round(0)
    sp["cost_%range"] = ((sp["mean"] + 7) / sp["avg_range_pts"] * 100).round(1)
    print(sp.round(1).to_string())
    print("cost_%range = (mean spread + 7 pts commission) / avg M1 range")

    # --- price level per year (sanity + scale)
    section("8. Price and volatility per year")
    daily = m1["close"].resample("D").last().dropna()
    dr = (m1["high"].resample("D").max() - m1["low"].resample("D").min()).dropna()
    print(pd.DataFrame({
        "close_min": daily.groupby(daily.index.year).min(),
        "close_max": daily.groupby(daily.index.year).max(),
        "avg_daily_range_$": dr.groupby(dr.index.year).mean().round(2),
    }).to_string())


if __name__ == "__main__":
    main(sys.argv[1])
