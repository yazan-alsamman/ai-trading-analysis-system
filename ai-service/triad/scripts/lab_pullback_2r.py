"""Pullback lab, LAB stage 3 (user's modification 2026-11-27). Gold 2016–2020 only. Fixed before running.

Impulses = lab_pullback.py (≥ 2 H1 ATR in ≤ 120 min, pullback starts at a 20% retrace); order placed when the pullback starts.
ENTRY: limit at 30% of the leg below the extreme (long; short mirrored), valid until 16:55 NY; cancelled if the extreme is retested
  first (the simulator fills only if price trades there).
STOP: the nearest STRONG level between the entry and the impulse origin, at least 0.25 A below the entry → stop 0.1 A beyond it;
  strong = v1.2 levels known at the order (previous day / week high-low, Asia high-low, previous 4 h block, $25 round numbers) and
  the pre-impulse extreme (highest high of the 4 h before the impulse began, for a long). If none: the origin − 0.05 A.
TARGET: 2R (main); 1.5R and 3R shown as information. Out at 16:55 NY. FxPro Raw costs.
Random-walk P(target first) = 1 ÷ (1 + target R): 33% at 2R.
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import LEVEL_COLS, context_arrays
from tsr.levels import build_levels, day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
bars = load_bars("XAUUSD", end="2021-01-01")
lv = build_levels(bars, 25.0)
a = context_arrays(bars, lv)
idx = bars.index
h, l = bars.high.to_numpy(), bars.low.to_numpy()
day = lv["day"].to_numpy()
I = pd.read_parquet(config.DATA / "lab" / "pullback_lab_impulses.parquet")
I = I[I.j30 >= 0].reset_index(drop=True)               # pullbacks that reached 30% (the limit can fill)
s = I.side.to_numpy()
A = I.A.to_numpy()
leg = (I.H0 - I.L0).abs().to_numpy()
entry = I.H0.to_numpy() - s * 0.3 * leg
t0 = I.tpb.to_numpy()
LVm = np.column_stack([a[k][t0] for k in LEVEL_COLS])
pre = np.array([h[max(t - 240, 0):t].max() if sd > 0 else l[max(t - 240, 0):t].min() for t, sd in zip(I.tL.to_numpy(), s)])
cands = np.column_stack([LVm, pre])
below = s[:, None] * (entry[:, None] - cands)                          # distance from the entry toward the origin
origin_d = s * (entry - I.L0.to_numpy())
ok = (below >= 0.25 * A[:, None]) & (below < origin_d[:, None])
dist = np.where(ok, below, np.inf).min(1)
has_level = np.isfinite(dist)
sl = np.where(has_level, entry - s * (dist + 0.1 * A), I.L0.to_numpy() - s * 0.05 * A)
risk = s * (entry - sl)
md = [__doc__.replace("\n", "  \n"), f"Orders: {len(I):,} pullbacks reached 30%. Stop at a strong level: {has_level.mean():.0%}, "
      f"at the origin: {1 - has_level.mean():.0%}. Median stop {np.median(risk / A):.2f} A.\n"]
rows = []
for tr in (2.0, 1.5, 3.0):
    o = pd.DataFrame({"ts": idx[t0], "side": s, "entry_type": "limit", "entry_price": entry,
                      "expiry_bars": (np.minimum(I.tout.where(I.tout >= 0, 10**9).to_numpy(), 10**9) - t0).clip(min=1),
                      "sl": sl, "tp": entry + s * tr * risk, "force_exit_ts": day_end_utc(pd.DatetimeIndex(day[t0]))})
    o["expiry_bars"] = (pd.Series(day[t0]).map(lambda d: 0) + 1440).to_numpy()   # live until the day ends (force exit cuts it)
    t = simulate(bars, o, RAW)
    f = t.filled.to_numpy()
    for lab, m in (("ALL", f), ("stop at a level", f & has_level), ("stop at the origin", f & ~has_level)):
        r = t.r.to_numpy()[m]
        yrs = idx[t0[m]].year
        rows.append({"target": f"{tr}R", "set": lab, "trades": int(m.sum()), "per day": m.sum() / len(np.unique(day)),
                     "P(target first)": np.mean(t.reason.to_numpy()[m] == "tp"), "random walk": 1 / (1 + tr),
                     "time exits": np.mean(t.reason.to_numpy()[m] == "forced"),
                     "avg gross R": t.r_gross.to_numpy()[m].mean(), "avg net R": r.mean(), "t": r.mean() / (r.std() / np.sqrt(len(r))),
                     "by year": " ".join(f"{y % 100}:{v:+.2f}" for y, v in pd.Series(r).groupby(yrs).mean().items())})
T = pd.DataFrame(rows)
md.append(T.round(3).to_markdown(index=False))
with open(config.REPORTS / "lab_pullback.md", "a", encoding="utf-8") as fh:
    fh.write("\n\n## 6. User's modification: limit at 30%, stop under a strong level (else origin), target 2R (lab_pullback_2r.py)\n\n"
             + "\n".join(md))
print("\n".join(md[1:]))
