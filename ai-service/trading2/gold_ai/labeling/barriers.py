"""Triple-barrier labels on M1 bid bars (gold_ai/plans/E0_LABELING_PLAN.md §5, §6).

Rules mirror research/engine/sim.py (market entry, fixed sl/tp, max_bars = H, no management):
long fills at ask = open + spread, exits at bid; short fills at bid, exits at ask.
Per bar k >= j: gap through stop at open -> open; stop in bar -> stop (wins over target);
target in bar -> target (or the better open if the bar gaps past it, k > j);
then time exits at the exit-side close: forced flat, next bar > 30 min away, H bars held.
"""
from __future__ import annotations

import numpy as np
from numba import njit, prange

REASONS = {0: "sl", 1: "stop_gap", 2: "tp", 3: "forced", 4: "gap", 5: "time", 6: "end"}
GAP_NS = np.int64(30 * 60 * 10**9)


@njit(cache=True)
def _one(j, side, d, m, H, comm, use_spread, o, h, l, c, sp, t, flat):
    n = o.shape[0]
    s0 = sp[j] if use_spread else 0.0
    fill = o[j] + s0 if side > 0 else o[j]
    sl = fill - side * d
    tp = fill + side * m * d
    r_px = d + comm
    best = -np.inf
    worst = np.inf
    k = j
    reason = 6
    exit_px = np.nan
    ambig = False
    while k < n:
        s = sp[k] if use_spread else 0.0
        if side > 0:
            ex_o, ex_hi, ex_lo, ex_c = o[k], h[k], l[k], c[k]
        else:
            ex_o, ex_hi, ex_lo, ex_c = o[k] + s, h[k] + s, l[k] + s, c[k] + s
        fav = ex_hi if side > 0 else ex_lo
        adv = ex_lo if side > 0 else ex_hi
        hit_tp = (fav >= tp) if side > 0 else (fav <= tp)
        if k > j and ((side > 0 and ex_o <= sl) or (side < 0 and ex_o >= sl)):
            exit_px = ex_o
            reason = 1
            break
        if (side > 0 and adv <= sl) or (side < 0 and adv >= sl):
            exit_px = sl
            reason = 0
            ambig = hit_tp
            break
        if hit_tp:
            if k > j:
                exit_px = max(tp, ex_o) if side > 0 else min(tp, ex_o)
            else:
                exit_px = tp
            reason = 2
            break
        rb = (side * (fav - fill) - comm) / r_px
        rw = (side * (adv - fill) - comm) / r_px
        if rb > best:
            best = rb
        if rw < worst:
            worst = rw
        held = k - j + 1
        nxt_gap = (k + 1 >= n) or (t[k + 1] - t[k] > GAP_NS)
        if t[k] >= flat[j]:
            reason = 3
        elif nxt_gap:
            reason = 4
        elif held >= H:
            reason = 5
        else:
            k += 1
            continue
        exit_px = ex_c
        break
    if reason == 6:
        k = n - 1
        exit_px = c[k] if side > 0 else c[k] + (sp[k] if use_spread else 0.0)
    r = (side * (exit_px - fill) - comm) / r_px
    if r > best:
        best = r
    if r < worst:
        worst = r
    return r, reason, k, best, worst, ambig, fill


@njit(parallel=True, cache=True)
def label_batch(js, sides, ds, ms, Hs, comm, use_spread, o, h, l, c, sp, t, flat):
    n = js.shape[0]
    r = np.empty(n, np.float64)
    reason = np.empty(n, np.int8)
    kexit = np.empty(n, np.int32)
    mfe = np.empty(n, np.float64)
    mae = np.empty(n, np.float64)
    ambig = np.empty(n, np.bool_)
    fill = np.empty(n, np.float64)
    for q in prange(n):
        a = _one(js[q], sides[q], ds[q], ms[q], Hs[q], comm, use_spread, o, h, l, c, sp, t, flat)
        r[q], reason[q], kexit[q], mfe[q], mae[q], ambig[q], fill[q] = a
    return r, reason, kexit, mfe, mae, ambig, fill


def arrays(b):
    """Contiguous numpy views needed by the kernel. b: output of sampler.prepare_bars."""
    return dict(o=b["open"].to_numpy(np.float64), h=b["high"].to_numpy(np.float64),
                l=b["low"].to_numpy(np.float64), c=b["close"].to_numpy(np.float64),
                sp=b["spread_px"].to_numpy(np.float64),
                t=b.index.as_unit("ns").asi8.astype(np.int64),
                flat=b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy() if hasattr(b["flat_utc"], "dt")
                else b["flat_utc"].to_numpy().astype(np.int64))


def label(arr: dict, js, sides, ds, ms, Hs, comm: float, gross: bool = False):
    """Vectorised labels. gross=True: spread 0 and commission 0 (same rules)."""
    js = np.asarray(js, np.int64)
    n = len(js)
    sides = np.broadcast_to(np.asarray(sides, np.int64), n).copy()
    ds = np.broadcast_to(np.asarray(ds, np.float64), n).copy()
    ms = np.broadcast_to(np.asarray(ms, np.float64), n).copy()
    Hs = np.broadcast_to(np.asarray(Hs, np.int64), n).copy()
    return label_batch(js, sides, ds, ms, Hs, 0.0 if gross else comm, not gross,
                       arr["o"], arr["h"], arr["l"], arr["c"], arr["sp"], arr["t"], arr["flat"])
