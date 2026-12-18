"""How much does the M1 bar spread understate the spread a trade actually pays?

Hypothesis (from the user's brief): the MT5 bar spread is the per-minute MINIMUM.
We only have Standard-account ticks (2025-01 .. 2026-11, Standard = Raw + markup), so we measure
the gap between the per-minute tick-weighted MEAN spread and the per-minute MINIMUM on Standard,
and compare the per-minute minimum with the Raw bar spread (should differ by a constant markup
if the bar spread is a minimum). Uses every 3rd tick day up to 2026-06-30 (HOLDOUT excluded).
Writes research/regime/out/cost_check.txt
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
sys.path.insert(0, "research")
from engine.config import PERIODS, SERVER_TZ  # noqa: E402

OUT = "research/regime/out"


def main():
    os.makedirs(OUT, exist_ok=True)
    files = [f for f in sorted(glob.glob("GOLD/*.parquet"))
             if os.path.basename(f)[:10] <= str(PERIODS["RECENT"][1].date())][::3]
    rows = []
    for f in files:
        t = pd.read_parquet(f, columns=["bid", "ask"])
        t.index = t.index.tz_convert(SERVER_TZ).tz_localize(None)
        sp = ((t["ask"] - t["bid"]) * 100).round(1)          # points
        sp = sp[sp > 0]
        g = sp.groupby(sp.index.floor("min"))
        rows.append(pd.DataFrame({"s_min": g.min(), "s_mean": g.mean(), "s_med": g.median(), "n": g.size()}))
    m = pd.concat(rows)
    bars = pd.read_parquet("data/processed/gold_m1.parquet", columns=["spread"])
    j = m.join(bars, how="inner")
    j = j[j["spread"] > 0]
    j["markup_min"] = j["s_min"] - j["spread"]           # constant if bar spread = per-minute minimum
    j["markup_mean"] = j["s_mean"] - j["spread"]
    j["intra_gap"] = j["s_mean"] - j["s_min"]            # what a minimum-based bar spread misses
    j["hour"] = j.index.hour
    q = lambda s: s.quantile([0.1, 0.5, 0.9]).round(2).tolist()  # noqa: E731
    lines = [f"days {len(files)}, minutes {len(j):,}  ({j.index.min()} .. {j.index.max()})",
             f"Raw bar spread (pts)        p10/50/90 {q(j['spread'])}",
             f"Standard tick min  (pts)    p10/50/90 {q(j['s_min'])}",
             f"Standard tick mean (pts)    p10/50/90 {q(j['s_mean'])}",
             f"Std min  - Raw bar          p10/50/90 {q(j['markup_min'])}   (constant => bar = minimum)",
             f"Std mean - Raw bar          p10/50/90 {q(j['markup_mean'])}",
             f"intra-minute gap mean-min   p10/50/90 {q(j['intra_gap'])}   mean {j['intra_gap'].mean():.2f}",
             "", "by server hour: median Raw bar, median gap (mean-min), mean gap"]
    h = j.groupby("hour").agg(bar=("spread", "median"), gap_med=("intra_gap", "median"), gap_mean=("intra_gap", "mean"))
    lines.append(h.round(2).to_string())
    txt = "\n".join(lines)
    open(f"{OUT}/cost_check.txt", "w").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
