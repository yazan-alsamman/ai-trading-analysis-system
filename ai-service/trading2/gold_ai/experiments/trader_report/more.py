import sys
import numpy as np, pandas as pd
from gold_ai.experiments.cand_lab import load
from gold_ai.experiments.cand_families2 import trend_sign
d = sys.argv[1]
X = pd.read_parquet(d + "/matched.parquet"); P = pd.read_parquet(d + "/pos.parquet"); B = pd.read_parquet(d + "/baskets.parquet")
b = load(); srv = pd.DatetimeIndex(b["srv"])
m = srv.searchsorted(X.t.dt.floor("min"))
for tf in ("1h", "4h"):
    tr = trend_sign(b, tf)[m]
    print(f"with {tf} trend share:", round(float((tr == X.side).mean()), 3), " R with/against:",
          round(X[tr == X.side].R.mean(), 3), round(X[tr != X.side].R.mean(), 3))
c, o = b["close"].to_numpy(), b["open"].to_numpy()
# was the last completed M1 bar before entry a pullback bar (against the trade) or a resume bar (with it)?
prev = np.sign(c[m - 1] - o[m - 1]) * X.side.to_numpy()
print("bar before entry: with trade", round(float((prev > 0).mean()), 3), "against", round(float((prev < 0).mean()), 3))
print("entry minute % 5:", pd.Series(X.t.dt.minute % 5).value_counts().to_dict())
ids = set(pd.concat([B["t"]]).astype(str))
n_ah = len(B) + int(B.has2.sum())
print("positions:", len(P), " in AH baskets:", n_ah, " outside:", len(P) - n_ah)
ah_open = set(zip(B.t, B.f1)) | set(zip(B.t2.dropna(), B.f2.dropna()))
P["ah"] = [(t, p) in ah_open for t, p in zip(P.t_open, P.p_open)]
Q = P[~P.ah]
print("non-AH positions: n", len(Q), " lots", Q.vol.value_counts().to_dict(), " profit sum", round(Q.profit.sum(), 2))
print(Q[["t_open", "type", "vol", "p_open", "sl", "tp", "t_close", "p_close", "profit"]].head(12).to_string())
