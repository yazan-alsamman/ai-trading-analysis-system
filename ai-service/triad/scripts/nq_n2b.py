"""NQ path N2b — high-volatility momentum with WIDER stops (user 2026-11-26). Design years 2016-03 → 2021-12 only.
Fixed BEFORE running. Same regime, side (sign of close − cash open), costs and 15:59 NY exit as nq_n2.py F1.

GRID (12 trials, each with its own random-side placebo on the same events):
  entry   E1030 one per high-vol day at 10:29 NY (after the first hour) | E1200 one per day at 11:59 | EVERY every 30 min 10:00–15:00
  stop    2 A | 3 A    (A = H1 ATR)
  exit    no TP, hold to 15:59 | TP 2R
GATE (written now): day-clustered t ≥ 2, avg net R ≥ placebo + 0.05, positive in ≥ 4 of the 6 years. The count rule of N2
(≥ 300/yr, for a model) cannot be met by one-trade-a-day variants (~85/yr); a variant that passes only that way can go on as a
RULES-ONLY strategy (no model), which the user accepted by asking for this test. The best passing variant (by t) is then also
shown on calm days (contrast) — it should be clearly worse there.
"""
import io
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

with redirect_stdout(io.StringIO()):
    import nq_n2 as N
from tsr import config

rng = np.random.default_rng(1)
base = N.cash & N.known & np.isfinite(N.A) & np.isfinite(N.CO) & (N.side_mom != 0)
ENTRY = {"E1030": base & (N.tod == 629), "E1200": base & (N.tod == 719),
         "EVERY": base & (N.tod >= 600) & (N.tod <= 900) & (N.tod % 30 == 29)}
rows, keep = [], {}
for en, mask in ENTRY.items():
    for k in (2.0, 3.0):
        for tp in (np.nan, 2.0):
            name = f"{en} stop {k:.0f}A {'no TP' if np.isnan(tp) else 'TP 2R'}"
            i = np.flatnonzero(mask & N.HV)
            real = N.trade(i, N.side_mom[i], k * N.A[i], tp_r=tp)
            plac = N.trade(i, rng.choice([-1, 1], len(i)), k * N.A[i], tp_r=tp)
            a, b = N.summ(name, real), N.summ("placebo", plac)
            yrs_pos = int(a["years > 0"].split("/")[0])
            ok = a["day-clustered t"] >= 2 and a["avg net R"] >= b["avg net R"] + 0.05 and yrs_pos >= 4
            rows.append({**a, "placebo avg R": b["avg net R"], "gate": "PASS" if ok else "FAIL"})
            keep[name] = (mask, k, tp)
T = pd.DataFrame(rows)
md = [__doc__.replace("\n", "  \n"), "## High-volatility days (design years, net R per trade)\n",
      T.drop(columns=["win"]).round(3).to_markdown(index=False)]
P = T[T.gate == "PASS"]
if len(P):
    best = P.sort_values("day-clustered t", ascending=False).iloc[0]["family"]
    mask, k, tp = keep[best]
    i = np.flatnonzero(mask & ~N.HV)
    cst = N.summ(best + " — CALM days", N.trade(i, N.side_mom[i], k * N.A[i], tp_r=tp))
    md += ["\n## Contrast for the best passing variant\n", pd.DataFrame([cst]).round(3).to_markdown(index=False)]
md.append(f"\nPassing variants: {len(P)} of {len(T)}")
(config.REPORTS / "nq_n2b_wide.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
