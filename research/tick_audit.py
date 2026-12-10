"""Audit the per-day tick files (GOLD/YYYY-MM-DD.parquet, ts in UTC) and
build an M1 dataset with REAL spread statistics from them.

Usage: python research/tick_audit.py <tick dir> <clean m1 parquet>
Outputs:
  data/processed/gold_m1_ticks.parquet  M1 bid OHLC + spread mean/max/close per minute (UTC index)
  printed report: day coverage, spread by UTC hour, server-offset check vs M1 file
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

FLAG_BID, FLAG_ASK = 2, 4


def per_day(path: str) -> pd.DataFrame:
    d = pd.read_parquet(path, columns=["bid", "ask", "flags"])
    q = d[(d["flags"].to_numpy() & (FLAG_BID | FLAG_ASK)) != 0]
    sp = (q["ask"] - q["bid"]) * 100.0                     # points (0.01)
    g = pd.DataFrame({"bid": q["bid"], "sp": sp})
    r = g["bid"].resample("1min")
    out = r.ohlc()
    out["ticks"] = r.count()
    s = g["sp"].resample("1min")
    out["spread_mean"] = s.mean()
    out["spread_max"] = s.max()
    out["spread_close"] = s.last()
    return out[out["ticks"] > 0]


def main(tick_dir: str, m1_path: str) -> None:
    files = sorted(glob.glob(os.path.join(tick_dir, "*.parquet")))
    parts, bad = [], []
    for i, f in enumerate(files):
        try:
            parts.append(per_day(f))
        except Exception as e:  # report unreadable files, keep going
            bad.append((f, str(e)[:80]))
        if i % 50 == 0:
            print(f"  {i}/{len(files)} {os.path.basename(f)}", flush=True)
    tk = pd.concat(parts).sort_index()
    tk = tk[~tk.index.duplicated(keep="last")]
    os.makedirs("data/processed", exist_ok=True)
    tk.to_parquet("data/processed/gold_m1_ticks.parquet")

    print("\n=== 1. Coverage")
    days = pd.DatetimeIndex(sorted({os.path.basename(f)[:10] for f in files}))
    print(f"files={len(files)} unreadable={len(bad)} first={days[0].date()} last={days[-1].date()}")
    for b in bad[:10]:
        print("  unreadable:", b)
    wd = pd.bdate_range(days[0], days[-1])
    missing = wd.difference(days)
    print(f"weekdays without a file: {len(missing)} -> {[d.strftime('%Y-%m-%d') for d in missing][:40]}")
    print(f"M1 bars built from ticks: {len(tk):,} ({tk.index[0]} .. {tk.index[-1]} UTC)")
    print(f"quote ticks per minute: median {tk['ticks'].median():.0f}, p99 {tk['ticks'].quantile(.99):.0f}")

    print("\n=== 2. Server offset check: compare tick-built bid closes with the M1 file")
    m1 = pd.read_parquet(m1_path)
    rows = []
    for off in (1, 2, 3, 4):
        shifted = tk.copy()
        shifted.index = (shifted.index + pd.Timedelta(hours=off)).tz_localize(None)
        j = shifted[["close"]].join(m1[["close"]], how="inner", rsuffix="_m1")
        diff = (j["close"] - j["close_m1"]).abs()
        daily = diff.groupby(j.index.normalize()).median()
        rows.append(daily.rename(f"+{off}h"))
    cmp = pd.concat(rows, axis=1)
    best = cmp.idxmin(axis=1)
    print("best offset per day (count):", best.value_counts().to_dict())
    by_month = best.groupby(best.index.to_period("M")).agg(lambda s: s.value_counts().to_dict())
    print(by_month.to_string())
    good = cmp.min(axis=1)
    print(f"median |close diff| at best offset: {good.median():.3f}$, worst day {good.max():.3f}$ on {good.idxmax().date()}")
    print("days where even the best offset differs by > $1:", good[good > 1].round(2).to_dict())

    print("\n=== 3. Price path sanity (daily bid close from ticks)")
    dclose = tk["close"].resample("D").last().dropna()
    print(dclose.resample("ME").agg(["min", "max", "last"]).round(2).to_string())

    print("\n=== 4. Real spread by UTC hour (points), from every quote tick minute")
    h = tk.groupby(tk.index.hour)
    t = pd.DataFrame({
        "mean": h["spread_mean"].mean(),
        "median": h["spread_mean"].median(),
        "p90": h["spread_mean"].quantile(.9),
        "p99_max": h["spread_max"].quantile(.99),
        "ticks/min": h["ticks"].median(),
    }).round(1)
    print(t.to_string())

    print("\n=== 5. Real spread by month (points, mean of minute means, 13-16 UTC only)")
    core = tk[(tk.index.hour >= 13) & (tk.index.hour < 16)]
    print(core["spread_mean"].resample("ME").mean().round(1).to_string())

    print("\n=== 6. M1-file spread column vs real tick spread (same minute, best offset)")
    off = int(best.mode().iloc[0][1:-1])
    s = tk.copy()
    s.index = (s.index + pd.Timedelta(hours=off)).tz_localize(None)
    j = s[["spread_mean", "spread_max"]].join(m1[["spread"]], how="inner")
    print(f"offset used +{off}h, minutes compared {len(j):,}")
    print(f"M1 column median {j['spread'].median():.1f} | tick mean median {j['spread_mean'].median():.1f} | tick max median {j['spread_max'].median():.1f}")
    print(f"share of minutes where M1 spread <= tick minute mean: {(j['spread'] <= j['spread_mean'] + 0.5).mean()*100:.1f}%")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
