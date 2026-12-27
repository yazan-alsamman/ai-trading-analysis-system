"""Independent labeling of candidates with a fixed bracket (provisional geometry).

Same price model as research/engine/sim.py, vectorized, one candidate at a time
(no position overlap):
- decision at the close of bar pos, market fill at the open of bar j = pos+1:
  long at ask = open + spread_px, short at bid = open
- no entry if bar j is in a news window, 23:00-01:00, spread > 60 pts, or more than 5 min after pos
- SL / TP at sl_mult / tp_mult x atr_ref from the FILL; R_px = SL distance + commission
- exits on the exit side (long: bid, short: ask = bid + spread); stop and target in one bar -> stop;
  a gap through a barrier at a bar open fills at that open
- time exit at the close of bar j+max_bars-1, or earlier at the engine's forced exits
  (23:45, Friday 23:30, next bar > 30 min away)
costs="zero" gives the gross label (no spread, no commission).
"""
import numpy as np
import pandas as pd

from generators import Ctx

FORBID = (23 * 60, 60)


def _arrays(ctx: Ctx, costs: str):
    m = ctx.m
    t = m.index.to_numpy()
    o, h, l, c = (m[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    sp = m["spread_px"].to_numpy(float)
    sp_used = np.zeros_like(sp) if costs == "zero" else sp
    comm = 0.0 if costs == "zero" else 0.07
    mod, dow = m["mod"].to_numpy(), m["dow"].to_numpy()
    nxt_gap = np.r_[(t[1:] - t[:-1]) > np.timedelta64(30, "m"), True]
    forced = (mod >= 23 * 60 + 45) | ((dow == 4) & (mod >= 23 * 60 + 30)) | nxt_gap
    n = len(t)
    idx = np.where(forced, np.arange(n), n - 1)
    next_forced = np.minimum.accumulate(idx[::-1])[::-1]
    entry_ok = ~m["entry_blocked"].to_numpy() & ~((mod >= FORBID[0]) | (mod < FORBID[1])) & (sp <= 0.60 + 1e-9)
    return dict(t=t, o=o, h=h, l=l, c=c, sp=sp_used, comm=comm, next_forced=next_forced,
                entry_ok=entry_ok, n=n)


def label(ctx: Ctx, cands: pd.DataFrame, costs: str = "recorded", sl_mult: float = 1.0,
          tp_mult: float = 1.0, max_bars: int = 180, chunk: int = 20000, A=None) -> pd.DataFrame:
    A = A or _arrays(ctx, costs)
    n = A["n"]
    pos = cands["pos"].to_numpy(np.int64)
    side = cands["side"].to_numpy(np.int64)
    dist = cands["atr_ref"].to_numpy(float) * sl_mult
    tdist = cands["atr_ref"].to_numpy(float) * tp_mult
    j = pos + 1
    ok = j < n
    jj = np.minimum(j, n - 1)
    ok &= (A["t"][jj] - A["t"][pos]) <= np.timedelta64(5, "m")
    ok &= A["entry_ok"][jj]
    out = {k: np.full(len(pos), np.nan) for k in ("r", "mfe_r", "mae_r", "bars", "r_px", "fill")}
    reason = np.full(len(pos), "", dtype=object)
    cols = np.arange(max_bars)
    comm = A["comm"]
    for s in range(0, len(pos), chunk):
        sel = np.flatnonzero(ok[s:s + chunk]) + s
        if not len(sel):
            continue
        js, sd = j[sel], side[sel]
        sp_j = A["sp"][js]
        fill = A["o"][js] + np.where(sd > 0, sp_j, 0.0)
        sl = fill - sd * dist[sel]
        tp = fill + sd * tdist[sel]
        r_px = dist[sel] + comm
        end = np.minimum(js + max_bars - 1, A["next_forced"][js])
        I = np.minimum(js[:, None] + cols[None, :], n - 1)
        valid = I <= end[:, None]
        spI = A["sp"][I]
        long = (sd > 0)[:, None]
        ex_o = A["o"][I] + np.where(long, 0.0, spI)
        ex_h = A["h"][I] + np.where(long, 0.0, spI)
        ex_l = A["l"][I] + np.where(long, 0.0, spI)
        ex_c = A["c"][I] + np.where(long, 0.0, spI)
        fav = np.where(long, ex_h, ex_l)
        adv = np.where(long, ex_l, ex_h)
        sdc = sd[:, None]
        stop_hit = valid & ((adv - sl[:, None]) * sdc <= 0)
        tp_hit = valid & ((fav - tp[:, None]) * sdc >= 0)
        big = max_bars + 1
        fs = np.where(stop_hit.any(1), stop_hit.argmax(1), big)
        ft = np.where(tp_hit.any(1), tp_hit.argmax(1), big)
        ce = end - js                                   # last valid column
        ex_col = np.minimum(np.minimum(fs, ft), ce)
        rows = np.arange(len(sel))
        o_at = ex_o[rows, ex_col]
        is_stop = (fs <= ft) & (fs < big)
        is_tp = (~is_stop) & (ft < big)
        px = ex_c[rows, ex_col]
        gap_stop = (ex_col > 0) & ((o_at - sl) * sd <= 0)
        px = np.where(is_stop, np.where(gap_stop, o_at, sl), px)
        gap_tp = (ex_col > 0) & ((o_at - tp) * sd >= 0)
        px = np.where(is_tp, np.where(gap_tp, o_at, tp), px)
        pnl = sd * (px - fill) - comm
        r = pnl / r_px
        before = cols[None, :] < ex_col[:, None]
        best = np.where(before, (fav - fill[:, None]) * sdc, -np.inf).max(1)
        worst = np.where(before, (adv - fill[:, None]) * sdc, np.inf).min(1)
        mfe = np.maximum((best - comm) / r_px, r)
        mae = np.minimum((worst - comm) / r_px, r)
        out["r"][sel], out["mfe_r"][sel], out["mae_r"][sel] = r, mfe, mae
        out["bars"][sel], out["r_px"][sel], out["fill"][sel] = ex_col + 1, r_px, fill
        reason[sel] = np.where(is_stop, "sl", np.where(is_tp, "tp", np.where(ex_col < max_bars - 1, "forced", "time")))
    res = pd.DataFrame(out, index=cands.index)
    res["exit_reason"] = reason
    res["traded"] = ok
    res["win"] = np.where(ok, (res["r"] > 0).astype(float), np.nan)
    return res
