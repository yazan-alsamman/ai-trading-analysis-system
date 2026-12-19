"""The ICT entry model as one causal sequence on M5:

  1. LIQUIDITY SWEEP   price trades through a liquidity level and the M5 candle closes back inside
                       (bullish case: a low is taken; the sweep extreme is that candle's low)
  2. CHoCH / MSS       within `window` M5 bars, a close above the last swing high known at the sweep
                       (the "lower high" that held price down), before the sweep extreme is taken again
  3. FVG               the last bullish fair value gap created between the sweep and the CHoCH close
  4. ENTRY             resting limit at the FVG top (or its midpoint, CE), placed at the CHoCH close,
                       valid `expiry` M5 bars; stop below the sweep extreme (buffer); target R or day end
Bearish is the mirror image. Every step uses only bars that have closed by the time it is used.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .smc import _known_series, swings


def session_sweeps(tf: pd.DataFrame, lv: pd.DataFrame, bars_index: pd.DatetimeIndex) -> pd.DataFrame:
    """Sweeps of session liquidity on M5: previous day high/low and the Asia range high/low.
    A level counts once per trading day."""
    last_m1 = bars_index.searchsorted(pd.DatetimeIndex(tf.close_time), side="left") - 1
    ok = last_m1 >= 0
    out = []
    h, l, c = tf.high.to_numpy(), tf.low.to_numpy(), tf.close.to_numpy()
    day = lv["day"].to_numpy()[np.clip(last_m1, 0, None)]
    for col, sgn in (("pdh", 1), ("pdl", -1), ("ash", 1), ("asl", -1)):
        lvl = lv[col].to_numpy()[np.clip(last_m1, 0, None)]
        hit = ok & np.isfinite(lvl) & ((h > lvl) if sgn > 0 else (l < lvl)) & (sgn * (c - lvl) < 0)
        t = np.flatnonzero(hit)
        if len(t):
            df = pd.DataFrame({"t": t, "day": day[t], "level": lvl[t], "col": col})
            df = df.drop_duplicates(["day", "col"])
            df["side"] = -sgn
            df["extreme"] = np.where(sgn > 0, h[df.t], l[df.t])
            df["kind"] = f"SESSION_{col.upper()}"
            out.append(df)
    return pd.concat(out).sort_values("t").reset_index(drop=True)


def sequence(tf: pd.DataFrame, sweeps: pd.DataFrame, n: int = 2, window: int = 12) -> pd.DataFrame:
    """Turn sweep events (t, side, extreme) into full setups with CHoCH bar and FVG.
    side = expected direction after the sweep (+1 = bullish setup after a low was swept)."""
    sw = swings(tf, n)
    shp, shb = _known_series(len(tf), sw, "H")
    slp, slb = _known_series(len(tf), sw, "L")
    h, l, c = tf.high.to_numpy(), tf.low.to_numpy(), tf.close.to_numpy()
    N = len(tf)
    out = []
    for s in sweeps.itertuples():
        t0, side, ext = int(s.t), int(s.side), float(s.extreme)
        ref = shp[t0] if side > 0 else slp[t0]          # the swing that must break for the CHoCH
        if not np.isfinite(ref) or side * (ref - c[t0]) <= 0:
            continue
        tc = -1
        for k in range(t0 + 1, min(t0 + 1 + window, N)):
            if (l[k] < ext) if side > 0 else (h[k] > ext):   # sweep extreme taken again → setup dead
                break
            if side * (c[k] - ref) > 0:
                tc = k
                break
        if tc < 0:
            continue
        fvg = None
        for k in range(tc, t0 + 1, -1):                  # last FVG inside the displacement leg
            if side > 0 and l[k] > h[k - 2]:
                fvg = (l[k], h[k - 2])
                break
            if side < 0 and h[k] < l[k - 2]:
                fvg = (l[k - 2], h[k])
                break
        if fvg is None:
            continue
        top, bot = fvg
        out.append({"t_sweep": t0, "t_choch": tc, "side": side, "extreme": ext, "choch_level": ref,
                    "fvg_top": top, "fvg_bot": bot, "sweep_kind": getattr(s, "kind", "SWEEP")})
    return pd.DataFrame(out)
