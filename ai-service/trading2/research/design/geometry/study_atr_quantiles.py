"""Study 1c: whole-distribution stability of the normalized forward 60-min range by year
(p10/p50/p90 of fwd_rng60 / scaler) and the max/min ratio across years for each quantile.
Output: out/atr_quantiles.txt"""
import numpy as np
import pandas as pd
from common import OUT, candidates

c = candidates()
c = c[c.entry_ok].dropna(subset=["atr_m5_14", "seas_h1_20", "atr_m15_14", "fwd_rng60"]).copy()
c["vu"] = np.sqrt(c.atr_m5_14 * c.seas_h1_20)
lines = []
for s in ("vu", "atr_m15_14", "atr_h1_14", "atr_d20", "raw_usd"):
    x = c.fwd_rng60 / (c[s] if s != "raw_usd" else 1.0)
    q = x.groupby(c.year).quantile([0.1, 0.5, 0.9]).unstack()
    q = q / q.mean()
    lines.append(f"\n-- {s}: yearly quantiles of fwd_rng60/{s}, divided by their 2016-2023 mean\n{q.round(2).to_string()}"
                 f"\nmax/min across years: {(q.max() / q.min()).round(2).to_dict()}")
txt = "\n".join(lines)
(OUT / "atr_quantiles.txt").write_text(txt)
print(txt)
