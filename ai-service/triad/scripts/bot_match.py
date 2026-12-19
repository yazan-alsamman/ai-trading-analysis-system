"""How do the REAL bot's entries differ from the replica's candidate minutes? (Oct 14 – Nov 26 2026, the bot's live window)"""
import numpy as np, pandas as pd
from tsr import config
from tsr.levels import htf_atr
P = pd.read_parquet(config.DATA / "raw" / "bots" / "bot1_positions.parquet")
E1 = P[P.entry_kind == "E1"].copy()
b = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
b = b[~b.index.duplicated()].sort_index()
A = htf_atr(b, "1h", 24).to_numpy()
c, h, l = b.close.to_numpy(), b.high.to_numpy(), b.low.to_numpy()
idx = b.index
win = (idx >= "2026-10-14 15:00") & (idx <= "2026-11-26 08:00")
rows = []
for i in np.flatnonzero(win):
    if i < 241 or not np.isfinite(A[i]): continue
    for s in (1, -1):
        rows.append((i, s, s*(c[i]-c[i-60])/A[i], s*(c[i]-c[i-15])/A[i], s*(c[i]-c[i-5])/A[i], s*(c[i]-c[i-1])/A[i], s*(c[i]-c[i-240])/A[i]))
G = pd.DataFrame(rows, columns=["i","s","m60","m15","m5","m1","m240"])
# real entries: decision bar = bar before the entry minute
ei = idx.searchsorted(E1.t_open.dt.floor("min")) - 1
real = pd.DataFrame({"i": ei, "s": E1.s.to_numpy()})
G = G.merge(real.assign(real=1), on=["i","s"], how="left").fillna({"real": 0})
R = G[G.real == 1]
print("real entries found in grid:", len(R), "of", len(E1))
print(R[["m60","m15","m5","m1","m240"]].describe(percentiles=[.05,.1,.25,.5,.75,.9]).round(3).to_string())
rep = (G.m60 >= 0.3) & (G.m15 > 0) & (G.m5 < 0)
print("replica-rule share among real entries:", rep[G.real == 1].mean().round(3))
print("which replica conditions fail on real entries:", {"m60<0.3": (R.m60 < 0.3).mean().round(3), "m15<=0": (R.m15 <= 0).mean().round(3), "m5>=0": (R.m5 >= 0).mean().round(3)})
# gap between consecutive real entries (minutes) and time since the previous setup closed
E1s = E1.sort_values("t_open")
gap = E1s.t_open.diff().dt.total_seconds()/60
prev_close = P[P.entry_kind.notna()].groupby("sl_init").t_close.max()
E1s["prev_close"] = E1s.t_open.map(lambda t: (prev_close[prev_close < t].max()))
wait = (E1s.t_open - E1s.prev_close).dt.total_seconds()/60
print("minutes between entries:", gap.describe(percentiles=[.1,.25,.5]).round(1).to_dict())
print("minutes from previous setup close to next entry:", wait.describe(percentiles=[.05,.1,.25,.5]).round(1).to_dict())
print("open setups overlapping:", (E1s.t_open < E1s.t_open.shift().where(False)).sum())
