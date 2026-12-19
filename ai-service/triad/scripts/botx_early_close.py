"""BOTX early-close rules (user 2026-11-27), modelled on the real bot's own closes (reports in RESEARCH_LOG follow-up 4:
median MFE 0.30R, closed at ~+0.11R, 5/15-min momentum usually still with the trade). Rules FIXED before running.
Base = real-bot mechanics (E2 limit 15% deeper ×2 with E1's original TP; E1 TP → 2×; E1 to entry after E2's TP), thr 0.3,
E1 TP 0.45 × stop, day-end exit, STANDARD costs, one setup at a time. HONEST R = P&L / (stop × 2.7) fixed at entry.
Early close = close ALL open legs at the M1 close (+ slippage) when the rule fires (checked after stops/targets):
  NONE        baseline
  TRAIL a/g   once MFE >= a × stop, close if price gives back g × stop from the best      (a 0.2/0.3, g 0.1/0.2)
  TIME T      after T minutes, close if E1 is >= +0.1 × stop in profit                       (T 20/45)
  FADE        E1 >= +0.1 × stop and the last 5 min moved against the trade
  SPIKE k     E1 >= +0.1 × stop and the last 5 min moved >= k × H1 ATR WITH the trade       (k 0.2/0.3)
Each rule also on the same signal minutes with a RANDOM side (placebo). Gate: 2025-26 honest R > 0 with t >= 2, better than
NONE, and better than its own placebo by >= 0.02R.
"""
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, "scripts")
from factory_common import STD, load  # noqa: E402
from tsr import config  # noqa: E402


@njit(cache=True)
def sim(o, h, l, c, spr, A, end_i, ok, slip, rule, pa, pb, rnd):
    tpm = 0.45; e2m = 2.0; thr = 0.3
    n = len(c); out = []; busy = -1; q = 0
    for i in range(61, n - 2):
        if i <= busy or not ok[i] or not np.isfinite(A[i]):
            continue
        m60, m15, m5 = c[i] - c[i - 60], c[i] - c[i - 15], c[i] - c[i - 5]
        s = 1 if (m60 >= thr * A[i] and m15 > 0 and m5 < 0) else (-1 if (m60 <= -thr * A[i] and m15 < 0 and m5 > 0) else 0)
        if s == 0:
            continue
        if rnd.shape[0] > 1:
            s = rnd[q % rnd.shape[0]]; q += 1
        k = i + 1; e1 = o[k] + (spr[k] if s > 0 else 0.0) + s * slip
        st = (l[i - 44:i + 1].min() - 0.05 * A[i]) if s > 0 else (h[i - 44:i + 1].max() + spr[i] + 0.05 * A[i])
        d = min(max(s * (e1 - st), 0.3 * A[i]), 1.5 * A[i])
        stop0 = e1 - s * d; stop1 = stop0; tp1 = e1 + s * tpm * d; tp2 = tp1; e2p = e1 - s * 0.15 * d
        open1 = True; open2 = False; f2 = False; e2 = 0.0; p1 = 0.0; p2 = 0.0; last = end_i[k]; j = k; be_next = False
        mfe = 0.0; early = 0.0
        while j <= last:
            if be_next:
                stop1 = e1; be_next = False
            if not f2 and open1 and j > k:
                if (s > 0 and l[j] + spr[j] <= e2p) or (s < 0 and h[j] >= e2p):
                    f2 = True; open2 = True; e2 = min(e2p, o[j] + spr[j]) if s > 0 else max(e2p, o[j])
                    tp2 = tp1; tp1 = e1 + s * 2.0 * tpm * d
            adv = l[j] if s > 0 else h[j] + spr[j]; fav = h[j] if s > 0 else l[j] + spr[j]
            if open1 and s * (adv - stop1) <= 0:
                p1 = s * (stop1 - s * slip - e1); open1 = False
            if open2 and s * (adv - stop0) <= 0:
                p2 = s * (stop0 - s * slip - e2); open2 = False
            if j > k:
                if open2 and s * (fav - tp2) >= 0:
                    p2 = s * (tp2 - e2); open2 = False; be_next = True
                if open1 and s * (fav - tp1) >= 0:
                    p1 = s * (tp1 - e1); open1 = False
            if not open1 and not open2:
                break
            # early-close rules on the bar close
            px = c[j] + (spr[j] if s < 0 else 0.0)          # exit price (bid for a buy, ask for a sell)
            mfe = max(mfe, s * (fav - e1) / d)
            cur = s * (px - e1) / d
            fire = False
            if rule == 1:
                fire = mfe >= pa and (mfe - cur) >= pb
            elif rule == 2:
                fire = (j - k) >= pa and cur >= 0.1
            elif rule == 3:
                fire = cur >= 0.1 and s * (c[j] - c[j - 5]) < 0
            elif rule == 4:
                fire = cur >= 0.1 and s * (c[j] - c[j - 5]) >= pa * A[i]
            if fire:
                ex = px - s * slip
                if open1: p1 = s * (ex - e1)
                if open2: p2 = s * (ex - e2)
                open1 = False; open2 = False; early = 1.0
                break
            j += 1
        if open1 or open2:
            j = min(last + 1, n - 1); px = o[j] + (spr[j] if s < 0 else 0.0) - s * slip
            if open1: p1 = s * (px - e1)
            if open2: p2 = s * (px - e2)
        out.append((i, (p1 + e2m * p2) / (d * (1.0 + e2m * 0.85)), early, 1.0 if f2 else 0.0)); busy = j
    return out


D = load()
arr = (D["o"], D["h"], D["l"], D["c"], D["spr"], D["A"], D["end_i"], D["ok"], STD.slip_market)
RULES = [("NONE", 0, 0, 0), ("TRAIL 0.2/0.1", 1, 0.2, 0.1), ("TRAIL 0.2/0.2", 1, 0.2, 0.2), ("TRAIL 0.3/0.1", 1, 0.3, 0.1),
         ("TRAIL 0.3/0.2", 1, 0.3, 0.2), ("TIME 20", 2, 20, 0), ("TIME 45", 2, 45, 0), ("FADE", 3, 0, 0),
         ("SPIKE 0.2", 4, 0.2, 0), ("SPIKE 0.3", 4, 0.3, 0)]
none = np.zeros(1, np.int8)
rnd = np.random.default_rng(0).choice(np.array([-1, 1], np.int8), 2_000_000)


def tt(x):
    return x.mean() / (x.std() / np.sqrt(len(x))) if len(x) > 2 else np.nan


rows, yrs = [], {}
for name, r, a, b_ in RULES:
    T = pd.DataFrame(sim(*arr, r, float(a), float(b_), none), columns=["i", "R", "early", "f2"])
    Z = pd.DataFrame(sim(*arr, r, float(a), float(b_), rnd), columns=["i", "R", "early", "f2"])
    for X in (T, Z):
        X["y"] = D["idx"][X.i.to_numpy()].year
    rec, zr = T[T.y >= 2025], Z[Z.y >= 2025]
    rows.append({"rule": name, "early-closed %": 100 * T.early.mean(), "R 2016-24": T[T.y <= 2024].R.mean(),
                 "R 2025-26": rec.R.mean(), "t 2025-26": tt(rec.R), "R 2026": T[T.y == 2026].R.mean(),
                 "placebo 2025-26": zr.R.mean(), "edge vs placebo": rec.R.mean() - zr.R.mean(), "setups 2025-26": len(rec)})
    yrs[name] = T.groupby("y").R.mean()
    print(name, flush=True)
R = pd.DataFrame(rows)
base = R.set_index("rule").loc["NONE", "R 2025-26"]
R["PASS"] = (R["R 2025-26"] > 0) & (R["t 2025-26"] >= 2) & (R["R 2025-26"] > base) & (R["edge vs placebo"] >= 0.02)
Y = pd.DataFrame(yrs)
md = [__doc__.replace("\n", "  \n"), "## Results (honest R per setup)\n", R.round(3).to_markdown(index=False),
      "\n## Honest R by year\n", Y.round(3).to_markdown()]
(config.REPORTS / "botx_early_close.md").write_text("\n".join(md), encoding="utf-8")
print(R.round(3).to_string(index=False)); print(Y.round(3).to_string())
