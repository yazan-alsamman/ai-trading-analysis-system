"""Cross-check label.py against research/engine/sim.py on sparse candidates (one per day)."""
import sys
sys.path.insert(0, "research/design/generator")
import numpy as np, pandas as pd
from generators import build_ctx, generate
from label import label
from engine.sim import simulate, Manage
from engine.data import Arrays
from engine.config import Costs

ctx = build_ctx(start=pd.Timestamp("2019-01-01"), end=pd.Timestamp("2019-12-31 23:59"))
c = pd.read_parquet("research/design/generator/out/_test2019.parquet")
c = c.groupby(c["t"].dt.normalize()).head(1).reset_index(drop=True)   # sparse: no overlap
c = c[ctx.m["mod"].to_numpy()[c["pos"]] < 20 * 60].reset_index(drop=True)
lab = label(ctx, c)
c = c[lab["traded"]].reset_index(drop=True); lab = lab[lab["traded"]].reset_index(drop=True)
side = c["side"].to_numpy(); fill = lab["fill"].to_numpy(); d = c["atr_ref"].to_numpy()
sig = pd.DataFrame({"bar": c["pos"], "side": side, "kind": "market", "price": np.nan,
                    "sl": fill - side * d, "tp": fill + side * d, "expiry": 1, "atr": d, "tag": c["setup"], "grade": "B"})
tr = simulate(Arrays.from_frame(ctx.m), sig, Manage(max_bars=180), Costs())
print(len(c), len(tr))
diff = np.abs(tr["r"].to_numpy() - lab["r"].to_numpy())
print("max |r diff|", diff.max(), "mismatch>1e-6:", (diff > 1e-6).sum())
print(pd.crosstab(tr["reason"].to_numpy(), lab["exit_reason"].to_numpy()))
