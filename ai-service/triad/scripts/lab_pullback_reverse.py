"""Reverse the pullback-state trades (user question 2026-11-27): same states, same entry / stop distance / 2R target, opposite side.
Gold 2016–2020 only. Shows net and gross R (before commission) both ways, per timeframe."""
import sys
sys.path.insert(0, "scripts")
import numpy as np
import pandas as pd
import lab_pullback_tf as L
from tsr import config
L.REVERSE = True
rows = []
for tf in (5, 15, 60):
    S = L.run_tf(tf).dropna(subset=["r", "rev_r"])
    rows.append({"tf": f"M{tf}" if tf < 60 else "H1", "trades": len(S), "original net R": S.r.mean(), "original gross R": S.r_gross.mean(),
                 "REVERSED net R": S.rev_r.mean(), "REVERSED gross R": S.rev_gross.mean(),
                 "reversed by year (net)": " ".join(f"{y % 100}:{v:+.2f}" for y, v in S.groupby("year").rev_r.mean().items())})
    print(rows[-1], flush=True)
T = pd.DataFrame(rows)
md = [__doc__, T.round(3).to_markdown(index=False)]
with open(config.REPORTS / "lab_pullback_tf.md", "a", encoding="utf-8") as f:
    f.write("\n\n## 3. Reversed trades\n\n" + "\n".join(md))
print(T.round(3).to_string(index=False))
