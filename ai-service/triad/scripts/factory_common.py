"""Regime factory: shared data, generic one-trade-at-a-time simulator and the pre-registered family library.

See docs/REGIME_FACTORY.md. Everything here is FIXED before the walk-forward run (2026-11-27).
Costs: STANDARD (as BOTX). Signals are on M1 closes; entry at the next bar's open; stop = STOPK x H1 ATR;
target = tpm x stop; optional E2 scale-in (limit 15% of the stop deeper, e2m x lot, same stop, as BOTX); exit at day end.
R = P&L / PLANNED risk d x (1 + 0.85 e2m), fixed at entry. (Correction 2026-11-27: the BOTX scripts divide by the REALISED
risk, which is bigger when E2 fills — a look-ahead that turns a zero-edge scale-in into a fake profit.)
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, "scripts")
from tsr import config  # noqa: E402
from tsr.costs import CostModel  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.levels import build_levels, day_end_utc, htf_atr  # noqa: E402

STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
END = pd.Timestamp("2026-11-26 08:00", tz="UTC")
STOPK = 0.6                       # stop = 0.6 x H1 ATR for every family (≈ BOTX's typical stop)
TARGETS = (0.5, 1.0, 2.0)
E2S = (0.0, 2.0)


def load():
    b1 = load_bars("XAUUSD", allow_lockbox=True)
    b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
    b2 = b2[b2.index > b1.index[-1]]
    bars = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index()
    bars = bars[~bars.index.duplicated()]
    bars = bars[bars.index <= END]
    idx = bars.index
    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    mins = lv["mins"].to_numpy()
    end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy())), side="left") - 1).astype(np.int64)
    ok = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A)
    D = dict(bars=bars, idx=idx, day=lv["day"].to_numpy(), mins=mins, A=A, end_i=end_i, ok=ok,
             o=bars.open.to_numpy(), h=bars.high.to_numpy(), l=bars.low.to_numpy(), c=bars.close.to_numpy(),
             spr=STD.effective_spread(bars["spread"]))
    return D


@njit(cache=True)
def book(o, h, l, c, spr, A, end_i, sig, slip, stopk, tpm, e2m):
    n = len(c); out = []; busy = -1
    for i in range(1, n - 2):
        if i <= busy:
            continue
        s = sig[i]
        if s == 0 or not np.isfinite(A[i]):
            continue
        k = i + 1
        e1 = o[k] + (spr[k] if s > 0 else 0.0) + s * slip
        d = stopk * A[i]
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
        risk = d * (1.0 + e2m * 0.85)          # EX-ANTE planned risk (E1 + E2 both stopped); never the realised risk
        out.append((i, (pnl1 + e2m * pnl2) / risk, j))
        busy = j
    return out


def _mv(c, k):
    m = np.full(len(c), np.nan); m[k:] = c[k:] - c[:-k]; return m


def families(D) -> dict:
    """Pre-registered library: family -> {param: signal array (int8, +1 buy / -1 sell / 0)}. Invented ideas, not literature."""
    c, h, l, A, ok = D["c"], D["h"], D["l"], D["A"], D["ok"]
    m5, m15, m30, m60, m240 = (_mv(c, k) for k in (5, 15, 30, 60, 240))
    F = {}

    def sg(buy, sell):
        s = np.zeros(len(c), np.int8); s[buy & ok] = 1; s[sell & ok] = -1; return s

    # 1 CONT: a clean 60-min push still pushing (15 and 5 min the same way) -> follow
    F["CONT"] = {t: sg((m60 >= t * A) & (m15 > 0) & (m5 > 0), (m60 <= -t * A) & (m15 < 0) & (m5 < 0)) for t in (0.3, 0.5, 0.8)}
    # 2 EXHFADE: a very large 60-min move that has started to give back (5 min against) -> fade
    F["EXHFADE"] = {t: sg((m60 <= -t * A) & (m5 > 0), (m60 >= t * A) & (m5 < 0)) for t in (0.8, 1.2, 1.6)}
    # 3 RBO / 4 RFADE: close through the high/low of the previous N minutes -> follow / fade
    H, L = pd.Series(h), pd.Series(l)
    rbo, rfd = {}, {}
    for N in (60, 120, 240):
        hi = H.shift(1).rolling(N).max().to_numpy(); lo = L.shift(1).rolling(N).min().to_numpy()
        up, dn = c > hi, c < lo
        rbo[N] = sg(up, dn); rfd[N] = sg(dn, up)
    F["RBO"], F["RFADE"] = rbo, rfd
    # 5 TWAPMR: price stretched far from today's time-weighted average -> fade toward it
    cs = pd.Series(c)
    twap = cs.groupby(D["day"]).cumsum().to_numpy() / (cs.groupby(D["day"]).cumcount().to_numpy() + 1)
    dev = c - twap
    F["TWAPMR"] = {t: sg(dev <= -t * A, dev >= t * A) for t in (0.8, 1.2, 1.6)}
    # 6 PB240: 4-hour trend, a real 30-min pullback, and the last 5 min turning back with the trend -> rejoin
    F["PB240"] = {t: sg((m240 >= t * A) & (m30 <= -0.3 * A) & (m5 > 0), (m240 <= -t * A) & (m30 >= 0.3 * A) & (m5 < 0))
                  for t in (0.8, 1.2, 1.6)}
    # 7 IGNITE: 15-min bar ranges suddenly much wider than the last 4 hours -> follow the 15-min direction
    rg = pd.Series(h - l)
    ratio = (rg.rolling(15).mean() / rg.rolling(240).mean()).to_numpy()
    F["IGNITE"] = {t: sg((ratio >= t) & (m15 > 0), (ratio >= t) & (m15 < 0)) for t in (1.5, 2.0, 2.5)}
    return F


def run_cfg(D, sig, tpm, e2m) -> pd.DataFrame:
    r = book(D["o"], D["h"], D["l"], D["c"], D["spr"], D["A"], D["end_i"], sig, STD.slip_market, STOPK, tpm, e2m)
    return pd.DataFrame(r, columns=["i", "R", "j"])


def monthly(D, T: pd.DataFrame, allm) -> tuple[pd.Series, pd.Series]:
    m = D["idx"][T.i.to_numpy()].tz_convert(None).to_period("M")
    g = pd.DataFrame({"m": m, "R": T.R.to_numpy()}).groupby("m").R.agg(["size", "sum"])
    return g["size"].reindex(allm, fill_value=0), g["sum"].reindex(allm, fill_value=0.0)


@njit(cache=True)
def botx_book(o, h, l, c, spr, A, end_i, ok, slip, tpm, e2m, thr):
    """BOTX (bot_sim.cands_thr signal, stop and E2) as a one-at-a-time book with EX-ANTE risk."""
    n = len(c); out = []; busy = -1
    for i in range(61, n - 2):
        if i <= busy or not ok[i] or not np.isfinite(A[i]):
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
        out.append((i, (pnl1 + e2m * pnl2) / (d * (1.0 + e2m * 0.85)), j))
        busy = j
    return out
