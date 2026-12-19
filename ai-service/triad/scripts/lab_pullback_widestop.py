"""Pullback states with a FIXED stop distance in H1 ATR (user 2026-11-27: "widen the stop"). Gold 2016–2020 only.
Same states as lab_pullback_tf.py (M5 and M15), entry at the next bar's open, stop k × H1 ATR (k = 0.5 … 3), target 2R,
out 16:55 NY, FxPro Raw costs; the reversed side shown too. Today's equivalent in points uses a 2026 H1 ATR of ≈ $17."""
import sys
sys.path.insert(0, "scripts")
import numpy as np
import pandas as pd
import lab_pullback_tf as L
from tsr import config
L.REVERSE = True
rows = []
for tf in (5, 15):
    for k in (0.5, 1.0, 1.5, 2.0, 3.0):
        L.STOPK = k
        S = L.run_tf(tf).dropna(subset=["r", "rev_r"])
        rows.append({"tf": f"M{tf}", "stop (H1 ATR)": k, "≈ points today": round(k * 17 / 0.10), "trades": len(S),
                     "net R": S.r.mean(), "before commission": S.r_gross.mean(), "reversed net R": S.rev_r.mean(),
                     "by year": " ".join(f"{y % 100}:{v:+.2f}" for y, v in S.groupby("year").r.mean().items())})
        print(rows[-1], flush=True)
T = pd.DataFrame(rows)
with open(config.REPORTS / "lab_pullback_tf.md", "a", encoding="utf-8") as f:
    f.write("\n\n## 4. Fixed stops in H1 ATR\n\n" + __doc__ + "\n" + T.round(3).to_markdown(index=False))
print(T.round(3).to_string(index=False))
