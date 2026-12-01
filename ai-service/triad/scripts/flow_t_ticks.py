"""FLOW-T step 1 (docs/FLOW_T.md): per-minute tick-flow features from data/ticks/GOLD → data/processed/flow_t_minute.parquet."""
from pathlib import Path

import numpy as np
import pandas as pd

from tsr import config

SRC = config.DATA / "ticks" / "GOLD"
out = []
for f in sorted(SRC.glob("*.parquet")):
    d = pd.read_parquet(f)
    d = d[(d["flags"].to_numpy() & 6) > 0]
    d = d[~(d.index.duplicated() & d.bid.eq(d.bid.shift()) & d.ask.eq(d.ask.shift()))]
    if len(d) < 100:
        continue
    bid = d.bid.to_numpy(); db = np.diff(bid, prepend=bid[0])
    m = d.index.floor("min")
    sec = (d.index - m).total_seconds().to_numpy()
    up = (db > 0).astype(np.int32); dn = (db < 0).astype(np.int32)
    late = sec >= 40
    # longest same-direction run inside each minute
    sgn = np.sign(db).astype(np.int8)
    g = pd.DataFrame({"m": m, "up": up, "dn": dn, "absd": np.abs(db), "spr": d.spread.to_numpy(), "bid": bid,
                      "up_late": up * late, "dn_late": dn * late, "up_early": up * ~late, "dn_early": dn * ~late, "sgn": sgn})
    ch = (g.sgn != g.sgn.shift()) | (g.m != g.m.shift())
    g["run"] = g.groupby(ch.cumsum()).cumcount() + 1
    g.loc[g.sgn == 0, "run"] = 0
    a = g.groupby("m").agg(n=("bid", "size"), up=("up", "sum"), dn=("dn", "sum"), path=("absd", "sum"), b0=("bid", "first"),
                           b1=("bid", "last"), spr_mean=("spr", "mean"), spr_max=("spr", "max"), up_late=("up_late", "sum"),
                           dn_late=("dn_late", "sum"), up_early=("up_early", "sum"), dn_early=("dn_early", "sum"), run=("run", "max"))
    out.append(a)
M = pd.concat(out).sort_index()
M = M[~M.index.duplicated()]
M.index = M.index.tz_convert("UTC") if M.index.tz is not None else M.index.tz_localize("UTC")
M.to_parquet(config.DATA / "processed" / "flow_t_minute.parquet")
print(M.shape, M.index.min(), M.index.max())
print(M.describe().round(2).T[["mean", "50%", "max"]])
