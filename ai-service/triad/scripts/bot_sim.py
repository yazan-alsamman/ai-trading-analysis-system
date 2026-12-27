"""Shared simulator for the bot replica (management variants)."""
import numpy as np
from numba import njit


@njit(cache=True)
def cands(o, h, l, c, spr, A, end_i, ok, slip, tpm, e2m, be):
    n = len(c); out = []
    for i in range(61, n - 2):
        if not ok[i] or not np.isfinite(A[i]):
            continue
        m60, m15, m5 = c[i] - c[i - 60], c[i] - c[i - 15], c[i] - c[i - 5]
        s = 1 if (m60 >= 0.3 * A[i] and m15 > 0 and m5 < 0) else (-1 if (m60 <= -0.3 * A[i] and m15 < 0 and m5 > 0) else 0)
        if s == 0:
            continue
        k = i + 1
        e1 = o[k] + (spr[k] if s > 0 else 0.0) + s * slip
        stop = (l[i - 44:i + 1].min() - 0.05 * A[i]) if s > 0 else (h[i - 44:i + 1].max() + spr[i] + 0.05 * A[i])
        d = min(max(s * (e1 - stop), 0.3 * A[i]), 1.5 * A[i])
        stop = e1 - s * d; tp = e1 + s * tpm * d; e2p = e1 - s * 0.15 * d
        e2 = 0.0; f2 = False; pnl1 = 0.0; pnl2 = 0.0; done = False; moved = False
        last = end_i[k]; j = k
        while j <= last:
            if e2m > 0 and not f2 and j > k and not moved:
                if (s > 0 and l[j] + spr[j] <= e2p) or (s < 0 and h[j] >= e2p):
                    f2 = True; e2 = min(e2p, o[j] + spr[j]) if s > 0 else max(e2p, o[j])
            adv = l[j] if s > 0 else h[j] + spr[j]
            fav = h[j] if s > 0 else l[j] + spr[j]
            if s * (adv - stop) <= 0:
                px = stop - s * slip; pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0; done = True; break
            if j > k and s * (fav - tp) >= 0:
                pnl1 = s * (tp - e1); pnl2 = s * (tp - e2) if f2 else 0.0; done = True; break
            if be and not moved and s * (fav - e1) >= 0.5 * d:
                stop = e1; moved = True
            j += 1
        if not done:
            j = min(last + 1, n - 1); px = o[j] + (spr[j] if s < 0 else 0.0) - s * slip
            pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0
        risk = d + (e2m * s * (e2 - (e1 - s * d)) if f2 else 0.0)
        out.append((i, (pnl1 + e2m * pnl2) / risk, j))
    return out


@njit(cache=True)
def cands_thr(o, h, l, c, spr, A, end_i, ok, slip, tpm, e2m, thr):
    """Same as cands() without break-even, with the 60-min move threshold (× H1 ATR) as a parameter."""
    n = len(c); out = []
    for i in range(61, n - 2):
        if not ok[i] or not np.isfinite(A[i]):
            continue
        m60, m15, m5 = c[i] - c[i - 60], c[i] - c[i - 15], c[i] - c[i - 5]
        s = 1 if (m60 >= thr * A[i] and m15 > 0 and m5 < 0) else (-1 if (m60 <= -thr * A[i] and m15 < 0 and m5 > 0) else 0)
        if s == 0:
            continue
        k = i + 1
        e1 = o[k] + (spr[k] if s > 0 else 0.0) + s * slip
        stop = (l[i - 44:i + 1].min() - 0.05 * A[i]) if s > 0 else (h[i - 44:i + 1].max() + spr[i] + 0.05 * A[i])
        d = min(max(s * (e1 - stop), 0.3 * A[i]), 1.5 * A[i])
        stop = e1 - s * d; tp = e1 + s * tpm * d; e2p = e1 - s * 0.15 * d
        e2 = 0.0; f2 = False; pnl1 = 0.0; pnl2 = 0.0; done = False
        last = end_i[k]; j = k
        while j <= last:
            if e2m > 0 and not f2 and j > k:
                if (s > 0 and l[j] + spr[j] <= e2p) or (s < 0 and h[j] >= e2p):
                    f2 = True; e2 = min(e2p, o[j] + spr[j]) if s > 0 else max(e2p, o[j])
            adv = l[j] if s > 0 else h[j] + spr[j]
            fav = h[j] if s > 0 else l[j] + spr[j]
            if s * (adv - stop) <= 0:
                px = stop - s * slip; pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0; done = True; break
            if j > k and s * (fav - tp) >= 0:
                pnl1 = s * (tp - e1); pnl2 = s * (tp - e2) if f2 else 0.0; done = True; break
            j += 1
        if not done:
            j = min(last + 1, n - 1); px = o[j] + (spr[j] if s < 0 else 0.0) - s * slip
            pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0
        risk = d + (e2m * s * (e2 - (e1 - s * d)) if f2 else 0.0)
        out.append((i, (pnl1 + e2m * pnl2) / risk, j))
    return out


