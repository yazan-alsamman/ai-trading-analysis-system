"""Diagnostic (not a trial): the same SAR bot on an MT5-style "1 minute OHLC" price path.

The MT5 tester in "1 minute OHLC" mode only knows 4 prices per minute. Bullish bar: Open, Low, High,
Close; bearish bar: Open, High, Low, Close. Ask = bid + bar spread (Raw bar spread, no safety).
The same days and session (01:05-22:45) as trial 3, commission $0.07/oz. Compared with the tick result.
Writes research/trials/out/t3_ohlc_diag.txt
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
sys.path.insert(0, "research/trials")
from tick_sar import pnl, sar  # noqa: E402

DS = [0.5, 1.0, 2.0, 3.0, 4.0]


def main():
    days = pd.read_parquet("research/trials/out/t3_days.parquet")
    tick = days[days["kind"] == "base"].groupby("d").agg(n=("n", "sum"), R=("sumR", "sum"), nd=("day", "nunique"))
    tick["exp"] = tick["R"] / tick["n"]
    dayset = set(pd.to_datetime(days["day"]).dt.normalize())
    m = pd.read_parquet("data/processed/gold_m1.parquet", columns=["open", "high", "low", "close", "spread"])
    m = m[(m.index >= "2025-01-01") & (m.index <= "2026-06-30 23:59")]
    mod = m.index.hour * 60 + m.index.minute
    m = m[(mod >= 65) & (mod < 22 * 60 + 45)]
    m = m[m.index.normalize().isin(dayset)]
    o, h, lo, c = (m[k].to_numpy() for k in ("open", "high", "low", "close"))
    up = c >= o
    p2 = np.where(up, lo, h)
    p3 = np.where(up, h, lo)
    path = np.stack([o, p2, p3, c], axis=1).ravel()
    spr = np.repeat(m["spread"].to_numpy() * 0.01, 4)
    dkey = np.repeat(m.index.normalize().to_numpy(), 4)
    bounds = np.flatnonzero(np.r_[True, dkey[1:] != dkey[:-1], True])
    rows = []
    for d in DS:
        n, R, wins, daily = 0, 0.0, 0, []
        for a, b in zip(bounds[:-1], bounds[1:]):
            bid, ask = path[a:b], path[a:b] + spr[a:b]
            r = pnl(sar(bid, ask, d)) / (d + 0.07)
            n += len(r)
            R += r.sum()
            wins += (r > 0).sum()
            daily.append(r.sum())
        daily = np.array(daily)
        rows.append({"d": d, "OHLC trades/day": n / len(daily), "OHLC exp_R": R / n, "OHLC win%": wins / n * 100,
                     "OHLC pos_days%": (daily > 0).mean() * 100,
                     "OHLC $/day per 0.01 lot": R / len(daily) * (d + 0.07),
                     "TICK trades/day": tick.loc[d, "n"] / tick.loc[d, "nd"], "TICK exp_R": tick.loc[d, "exp"],
                     "TICK $/day per 0.01 lot": tick.loc[d, "R"] / tick.loc[d, "nd"] * (d + 0.07)})
    t = pd.DataFrame(rows).set_index("d")
    txt = t.round(3).to_string()
    print(txt)
    open("research/trials/out/t3_ohlc_diag.txt", "w").write(txt)


if __name__ == "__main__":
    main()
