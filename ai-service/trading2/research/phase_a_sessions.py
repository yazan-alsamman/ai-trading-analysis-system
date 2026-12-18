"""Phase A: how gold behaves by hour of day and day of week (server time).

Usage: python research/phase_a_sessions.py
Reads data/processed/gold_m1.parquet (Raw account, server time = EET/EEST).
Writes research/output/hours_*.csv, dow_*.csv and prints the report.

Everything that measures size is normalized by ATR20 (mean of the previous
20 daily ranges) because gold's daily range grew ~6x from 2016 to 2026.
Cost per round trip in points = bar spread + 2 safety + 7 commission.
"""
import os

import numpy as np
import pandas as pd

pd.set_option("display.width", 220)
OUT = "research/output"
SAFETY, COMMISSION = 2.0, 7.0
RECENT = "2024-01-01"


def load() -> pd.DataFrame:
    m = pd.read_parquet("data/processed/gold_m1.parquet")
    day = m.index.normalize()
    dr = m["high"].groupby(day).max() - m["low"].groupby(day).min()
    atr20 = dr.rolling(20).mean().shift(1)
    m["atr20"] = atr20.reindex(day).to_numpy()
    m["cost"] = m["spread"] + SAFETY + COMMISSION
    return m.dropna(subset=["atr20"])


def bars(m: pd.DataFrame, rule: str) -> pd.DataFrame:
    r = m.resample(rule, label="left", closed="left")
    b = pd.DataFrame({
        "open": r["open"].first(), "high": r["high"].max(), "low": r["low"].min(),
        "close": r["close"].last(), "atr20": r["atr20"].last(), "cost": r["cost"].mean(),
        "n": r["close"].count(),
    })
    full = {"5min": 5, "30min": 30, "60min": 60}[rule]
    return b[b["n"] >= full * 0.8]


def hour_table(m: pd.DataFrame) -> pd.DataFrame:
    b5, b30, b60 = bars(m, "5min"), bars(m, "30min"), bars(m, "60min")
    b5["r"] = (b5["close"] - b5["open"]) / b5["atr20"]
    b30["r"] = (b30["close"] - b30["open"]) / b30["atr20"]
    b60["r"] = (b60["close"] - b60["open"]) / b60["atr20"]
    h5, h30, h60 = b5.index.hour, b30.index.hour, b60.index.hour

    t = pd.DataFrame(index=range(24))
    t["range60_%atr"] = ((b60["high"] - b60["low"]) / b60["atr20"]).groupby(h60).mean() * 100
    t["range60_$"] = (b60["high"] - b60["low"]).groupby(h60).mean()
    t["absmove30_pts"] = ((b30["close"] - b30["open"]).abs() * 100).groupby(h30).mean()
    t["cost_pts"] = b60["cost"].groupby(h60).mean()
    t["cost_%move30"] = t["cost_pts"] / t["absmove30_pts"] * 100
    # variance ratio: var of 30m returns vs 6x var of 5m returns (>1 trending, <1 reverting)
    t["VR_30v5"] = (b30["r"] ** 2).groupby(h30).mean() / (6 * (b5["r"] ** 2).groupby(h5).mean())
    # lag-1 autocorrelation of consecutive 5m returns inside the same hour
    lagged = b5["r"].shift(1)
    contiguous = (b5.index.to_series().diff() == pd.Timedelta(minutes=5)).to_numpy()
    same_hour = (b5.index - pd.Timedelta(minutes=5)).hour == b5.index.hour
    ok = contiguous & same_hour
    t["ac1_5m"] = pd.DataFrame({"a": b5["r"][ok], "b": lagged[ok], "h": h5[ok]}).groupby("h").apply(
        lambda g: g["a"].corr(g["b"]))
    # drift: mean hourly return in % of ATR and t-stat, share of up hours
    g = b60["r"].groupby(h60)
    t["drift_%atr"] = g.mean() * 100
    t["drift_t"] = g.mean() / (g.std() / np.sqrt(g.count()))
    t["up_%"] = (b60["r"] > 0).groupby(h60).mean() * 100
    t["n_hours"] = g.count()
    return t.round(3)


def dow_table(m: pd.DataFrame) -> pd.DataFrame:
    d = m.resample("D").agg({"open": "first", "high": "max", "low": "min", "close": "last", "atr20": "last"}).dropna()
    d["range_%atr"] = (d["high"] - d["low"]) / d["atr20"] * 100
    d["ret_%atr"] = (d["close"] - d["open"]) / d["atr20"] * 100
    g = d.groupby(d.index.dayofweek)
    t = pd.DataFrame({
        "range_%atr": g["range_%atr"].mean(),
        "ret_%atr": g["ret_%atr"].mean(),
        "ret_t": g["ret_%atr"].mean() / (g["ret_%atr"].std() / np.sqrt(g.size())),
        "up_%": g["ret_%atr"].apply(lambda s: (s > 0).mean() * 100),
        "n": g.size(),
    })
    t.index = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][: len(t)]
    return t.round(2)


def stability(m: pd.DataFrame) -> pd.DataFrame:
    """Drift and VR per hour, per year, to see which effects are stable."""
    rows = {}
    for y in range(m.index[0].year, m.index[-1].year + 1):
        part = m[m.index.year == y]
        if len(part) < 100_000:
            continue
        ht = hour_table(part)
        rows[(y, "drift_t")] = ht["drift_t"]
        rows[(y, "VR")] = ht["VR_30v5"]
    return pd.DataFrame(rows).round(2)


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    m = load()
    rec = m[m.index >= RECENT]

    for name, part in (("all_2016_2026", m), ("recent_2024_2026", rec)):
        t = hour_table(part)
        t.to_csv(f"{OUT}/hours_{name}.csv")
        print(f"\n=== Hours (server time), {name}")
        print(t.to_string())

    st = stability(m)
    st.to_csv(f"{OUT}/hours_stability_by_year.csv")
    print("\n=== Drift t-stat per hour per year (|t|>2 = notable)")
    print(st.xs("drift_t", axis=1, level=1).to_string())
    print("\n=== Variance ratio per hour per year (>1 trend, <1 revert)")
    print(st.xs("VR", axis=1, level=1).to_string())

    for name, part in (("all_2016_2026", m), ("recent_2024_2026", rec)):
        t = dow_table(part)
        t.to_csv(f"{OUT}/dow_{name}.csv")
        print(f"\n=== Day of week, {name}")
        print(t.to_string())


if __name__ == "__main__":
    main()
