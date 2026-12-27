import sys
import numpy as np, pandas as pd
from gold_ai.experiments.cand_lab import load
B = pd.read_parquet(sys.argv[1])
b = load()
srv = pd.DatetimeIndex(b["srv"])
h, l, c, o = (b[x].to_numpy() for x in ("high", "low", "close", "open"))
atr = b["atr"].to_numpy()
B = B[B.t < "2026-11-05 20:00"].copy()
out = []
for _, r in B.iterrows():
    m = srv.searchsorted(r.t.floor("min"))           # bar opening at the entry minute
    if m >= len(b) or srv[m] != r.t.floor("min"):
        continue
    s = r.side
    lo = max(0, m - 720)                               # look back up to 12 hours
    seg_l, seg_h = l[lo:m], h[lo:m]
    # swing the stop protects: buy -> the low nearest above the stop; sell -> the high nearest below the stop
    if s > 0:
        cand = np.flatnonzero(seg_l >= r.sl - 0.05)
        ia = lo + cand[np.argmin(seg_l[cand] - r.sl)] if len(cand) else -1
        A = l[ia]; Bx = h[ia:m].max(); iB = ia + int(np.argmax(h[ia:m]))
    else:
        cand = np.flatnonzero(seg_h <= r.sl + 0.05)
        ia = lo + cand[np.argmin(r.sl - seg_h[cand])] if len(cand) else -1
        A = h[ia]; Bx = l[ia:m].min(); iB = ia + int(np.argmin(l[ia:m]))
    leg = s * (Bx - A)
    out.append(dict(t=r.t, side=s, setup=r.setup, f1=r.f1, sl=r.sl, tp1=r.tp1, e2=r.e2_px, A=A, B=Bx, leg=leg, atr=atr[m],
                    leg_atr=leg / atr[m], buf_atr=s * (A - r.sl) / atr[m], A_age=m - ia, B_age=m - iB,
                    ret_e1=s * (Bx - r.f1) / leg, ret_e2=s * (Bx - r.e2_px) / leg, ret_tp=s * (Bx - r.tp1) / leg,
                    open_m=o[m], prev_close=c[m - 1], R=r.R_norm, has2=r.has2))
X = pd.DataFrame(out)
X.to_parquet(sys.argv[2])
pd.set_option("display.width", 250)
print(len(X), "baskets matched")
print(X[["leg_atr", "buf_atr", "A_age", "B_age", "ret_e1", "ret_e2", "ret_tp"]].describe(percentiles=[.1, .25, .5, .75, .9]).round(3).to_string())
print("E1 fill vs bar open at entry minute (\$):", (X.f1 - X.open_m).describe().round(2).to_dict())
print(X[["t", "side", "f1", "sl", "A", "B", "leg_atr", "ret_e1", "ret_e2", "ret_tp", "A_age", "B_age", "R"]].head(20).round(3).to_string())
