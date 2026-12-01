"""Rebuilt rule of the user's third-party gold bot, tested on 2016–2025 (and its own live window Oct–Nov 2026). Fixed before running.

Inferred from the bot's real orders (scripts/bot_analyze.py): M1 decisions, ≈ 24 h, one setup at a time.
ENTRY (long; short mirrored), at the close of an M1 bar:
  close − close 60 min ago ≥ 0.3 × H1 ATR   (short-term up move)          AND close − close 15 min ago > 0
  AND close − close 5 min ago < 0             (a small dip against it)
  → E1: market at the next bar's open, 1 unit.
STOP: below the lowest low of the last 45 minutes − 0.05 × H1 ATR, kept within 0.3–1.5 × H1 ATR from the entry.
TARGET: E1 entry + 0.4 × stop distance (both orders share it).
E2: limit 15% of the stop distance below E1's entry, 2 units, same stop and target, live while E1 is open.
EXITS: stop, target, 16:55 NY (daily break). Variant TS30: the bot also closes everything 30 min after entry (its own ~27% closes
  are unknown; this is a stand-in). Costs: STANDARD (no commission, spread + $0.22 — the bot's account type) and RAW.
Result per setup in R of the setup's total risk = (pnl E1 + pnl E2) ÷ (risk E1 + risk E2 if filled).
usage: python scripts/bot_replica.py
"""
import numpy as np
import pandas as pd
from numba import njit

from tsr import config
from tsr.costs import INSTRUMENTS, CostModel
from tsr.data import load_bars
from tsr.levels import build_levels, day_end_utc, htf_atr

RAW = INSTRUMENTS["XAUUSD"]["cost"]
STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)


@njit(cache=True)
def run(o, h, l, c, spr, A, end_i, ok, slip, comm, ts_bars):
    n = len(c)
    out = []
    i = 61
    while i < n - 2:
        if not ok[i] or not np.isfinite(A[i]):
            i += 1; continue
        m60, m15, m5 = c[i] - c[i - 60], c[i] - c[i - 15], c[i] - c[i - 5]
        s = 0
        if m60 >= 0.3 * A[i] and m15 > 0 and m5 < 0:
            s = 1
        elif m60 <= -0.3 * A[i] and m15 < 0 and m5 > 0:
            s = -1
        if s == 0:
            i += 1; continue
        k = i + 1
        e1 = o[k] + (spr[k] if s > 0 else 0.0) + s * slip
        if s > 0:
            ext = l[i - 44:i + 1].min()
            stop = ext - 0.05 * A[i]
        else:
            ext = h[i - 44:i + 1].max() + spr[i]
            stop = ext + 0.05 * A[i]
        d = s * (e1 - stop)
        if d < 0.3 * A[i]:
            d = 0.3 * A[i]
        if d > 1.5 * A[i]:
            d = 1.5 * A[i]
        stop = e1 - s * d
        tp = e1 + s * 0.4 * d
        e2p = e1 - s * 0.15 * d
        e2 = 0.0; f2 = False
        pnl1 = 0.0; pnl2 = 0.0; done = False
        last = end_i[k]
        if ts_bars > 0 and k + ts_bars < last:
            last = k + ts_bars
        j = k
        while j <= last:
            bid_lo, bid_hi = l[j], h[j]
            ask_lo, ask_hi = l[j] + spr[j], h[j] + spr[j]
            if not f2 and j > k:                                   # E2 limit (not on the E1 fill bar)
                if (s > 0 and ask_lo <= e2p) or (s < 0 and bid_hi >= e2p):
                    f2 = True
                    e2 = min(e2p, o[j] + spr[j]) if s > 0 else max(e2p, o[j])
            adv = bid_lo if s > 0 else ask_hi
            fav = bid_hi if s > 0 else ask_lo
            if s * (adv - stop) <= 0:
                px = stop - s * slip
                pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0; done = True; break
            if j > k and s * (fav - tp) >= 0:
                pnl1 = s * (tp - e1); pnl2 = s * (tp - e2) if f2 else 0.0; done = True; break
            j += 1
        if not done:
            j = min(last + 1, n - 1)
            px = o[j] - (0.0 if s > 0 else -spr[j]) - s * slip
            pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0
        pnl1 -= comm
        if f2:
            pnl2 -= comm
        risk = d + (2 * s * (e2 - stop) if f2 else 0.0)
        out.append((i, s, d, f2, pnl1 / d, (pnl2 / (s * (e2 - stop))) if f2 else np.nan, (pnl1 + 2 * pnl2) / risk, j))
        i = j + 1                                                  # one setup at a time
    return out


def book(bars, cost, ts_bars):
    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    mins = lv["mins"].to_numpy()
    end_i = (bars.index.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy())), side="left") - 1).astype(np.int64)
    ok = (mins >= 30) & (mins < 22 * 60 - 10)
    spr = cost.effective_spread(bars["spread"])
    R = run(bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy(), spr, A, end_i, ok,
            cost.slip_market, 2 * cost.commission_per_unit_side, ts_bars)
    df = pd.DataFrame(R, columns=["i", "side", "d", "e2", "r1", "r2", "R", "j"])
    df["ts"] = bars.index[df.i.to_numpy()]
    df["year"] = df.ts.dt.year
    return df


def summ(df, label):
    out = []
    for y, g in list(df.groupby("year")) + [("ALL", df)]:
        out.append({"set": label, "year": y, "setups": len(g), "per day": len(g) / max(g.ts.dt.date.nunique(), 1),
                    "win %": 100 * (g.R > 0).mean(), "E2 filled %": 100 * g.e2.mean(), "avg R / setup": g.R.mean(),
                    "E1 R": g.r1.mean(), "E2 R": g.r2.mean(),
                    "t": g.R.mean() / (g.R.std() / np.sqrt(len(g))) if len(g) > 2 else np.nan})
    return out


rows = []
live = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
live = live[~live.index.duplicated()].sort_index()
for tsb, tag in ((0, "no time stop"), (30, "TS30")):
    w = book(live, STD, tsb)
    w = w[(w.ts >= "2026-10-14 15:00") & (w.ts <= "2026-11-26 08:00")]
    rows += summ(w.assign(year="live window"), f"REPLICA {tag}, STANDARD, bot's live window")
dev = load_bars("XAUUSD")
for cost, cn in ((STD, "STANDARD"), (RAW, "RAW")):
    for tsb, tag in ((0, "no time stop"), (30, "TS30")):
        rows += summ(book(dev, cost, tsb), f"REPLICA {tag}, {cn}")
T = pd.DataFrame(rows)
T = T[(T.year == "ALL") | T.set.str.contains("STANDARD")]
md = [__doc__.replace("\n", "  \n"), "The real bot in its live window (setups, from the account): 257 setups (7.6/day), win 70%, +0.035R / setup.\n",
      T.round(3).to_markdown(index=False)]
(config.REPORTS / "bot_replica.md").write_text("\n".join(md), encoding="utf-8")
print(T.round(3).to_string(index=False))
