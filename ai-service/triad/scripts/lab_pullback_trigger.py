"""Pullback lab, LAB stage 2: enter on a TURN signal inside the pullback (user 2026-11-27). Gold 2016–2020 only.

Uses the impulses of lab_pullback.py (data/lab/pullback_lab_impulses.parquet). After the pullback starts (long shown):
  - wait until the pullback has reached depth ≥ FMIN of the leg (30% or 50%);
  - TURN = the first M1 close above the highest high of the previous N minutes (N = 15 or 30) while still ≥ 25% of the leg below
    the extreme (room to the target);
  - cancel if, before the turn, price breaks the impulse origin or retests the extreme.
Trade: market at the next open; TP = the extreme − 0.05 A; SL = the pullback's low so far − 0.1 A (STRUCT) or the origin − 0.05 A
(ORIGIN); out 16:55 NY; FxPro Raw costs. Random-walk baseline per trade: SL distance ÷ (TP distance + SL distance).
"""
import numpy as np
import pandas as pd
from numba import njit

from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels, day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
bars = load_bars("XAUUSD", end="2021-01-01")
idx = bars.index
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()
day = build_levels(bars, 25.0)["day"].to_numpy()
end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(day)), side="left") - 1).astype(np.int64)
I = pd.read_parquet(config.DATA / "lab" / "pullback_lab_impulses.parquet")


@njit(cache=True)
def turns(tpb, H0, L0, side, h, l, c, end_i, fmin, N):
    m = len(tpb)
    sig = np.full(m, -1); plow = np.zeros(m)
    for k in range(m):
        s = side[k]
        leg = (H0[k] - L0[k]) * s
        low = 1e18 if s > 0 else -1e18
        for j in range(tpb[k], end_i[tpb[k]]):
            hj, lj = (h[j], l[j]) if s > 0 else (-l[j], -h[j])
            Hs, Ls = H0[k] * s, L0[k] * s
            if lj <= Ls or (j > tpb[k] and hj >= Hs):
                break
            lw = lj
            if lw < low * (1 if s > 0 else 1):
                pass
            if s > 0:
                low = min(low, l[j])
                depth = (H0[k] - low) / leg
            else:
                low = max(low, h[j])
                depth = (low - H0[k]) / leg
            if depth >= fmin and j - N >= 0:
                if s > 0:
                    prev = h[j - N:j].max()
                    if c[j] > prev and (H0[k] - c[j]) >= 0.25 * leg:
                        sig[k] = j; plow[k] = low; break
                else:
                    prev = l[j - N:j].min()
                    if c[j] < prev and (c[j] - H0[k]) >= 0.25 * leg:
                        sig[k] = j; plow[k] = low; break
    return sig, plow


rows = []
for fmin in (0.3, 0.5):
    for N in (15, 30):
        sig, plow = turns(I.tpb.to_numpy().astype(np.int64), I.H0.to_numpy(), I.L0.to_numpy(), I.side.to_numpy().astype(np.int64),
                          h, l, c, end_i, fmin, N)
        ok = sig >= 0
        g = I[ok].copy()
        g["sig"], g["plow"] = sig[ok], plow[ok]
        s = g.side.to_numpy()
        a = g.A.to_numpy()
        tp = g.H0.to_numpy() - s * 0.05 * a
        for stop in ("STRUCT", "ORIGIN"):
            sl = g.plow.to_numpy() - s * 0.1 * a if stop == "STRUCT" else g.L0.to_numpy() - s * 0.05 * a
            o = pd.DataFrame({"ts": idx[g.sig.to_numpy()], "side": s, "entry_type": "market", "sl": sl, "tp": tp,
                              "force_exit_ts": day_end_utc(pd.DatetimeIndex(day[g.sig.to_numpy()]))})
            t = simulate(bars, o, RAW)
            f = t.filled.to_numpy()
            e = t.entry_px.to_numpy()[f]
            tpd, sld = s[f] * (tp[f] - e), s[f] * (e - sl[f])
            base = np.mean(sld / (tpd + sld))
            r = t.r.to_numpy()[f]
            yrs = idx[g.sig.to_numpy()[f]].year
            rows.append({"min depth": f"{fmin:.0%}", "turn N min": N, "stop": stop, "trades": int(f.sum()), "per day": f.sum() / len(np.unique(day)),
                         "P(target first)": np.mean(t.reason.to_numpy()[f] == "tp"), "random walk P": base,
                         "median TP/SL": np.median(tpd / sld), "avg net R": r.mean(), "avg gross R": t.r_gross.to_numpy()[f].mean(),
                         "t": r.mean() / (r.std() / np.sqrt(len(r))),
                         "by year": " ".join(f"{y % 100}:{v:+.2f}" for y, v in pd.Series(r).groupby(yrs).mean().items())})
T = pd.DataFrame(rows)
md = [__doc__.replace("\n", "  \n"), T.round(3).to_markdown(index=False)]
with open(config.REPORTS / "lab_pullback.md", "a", encoding="utf-8") as fh:
    fh.write("\n\n## 5. Entry on a TURN signal inside the pullback (lab_pullback_trigger.py)\n\n" + "\n".join(md))
print(T.round(3).to_string(index=False))
