"""Add-on positions to v1.2 after a PAUSE and RESUMPTION (user idea 2026-11-27). Fixed BEFORE running.

Parent = each v1.2 trade (walk-forward, default seed, OOS 2019–22 / VALID 2023–25), left exactly as it is.
While the parent is open (long shown; short mirrored), on M1 bars:
  PAUSE      price has made no new high for ≥ N minutes since its best high after entry (N = 15 or 30). ANY depth counts
             (sideways consolidation, tiny or deep pullback).
  RESUMPTION the first M1 CLOSE above that best high after the pause → ADD a position at the next bar's open, same direction.
  Up to 2 adds per parent; after an add the search restarts from the new best.
ADD exits: own stop — STRUCT (lowest low of the pause − 0.1 × H1 ATR) or WIDE (1.5 × H1 ATR, as v1.2) — no TP, closed 5 min before
  the next high-impact USD release or at 16:55 NY (v1.2's rule). Raw costs. Adds do not use v1.2's 3-position limit.
SIZE: 0.5R or 1R per add.  → 8 variants (N × stop × size).
DESCRIPTION: add results by pause depth (0–0.25 / 0.25–0.5 / 0.5–1 / > 1 H1 ATR below the best high).
CHOICE on OOS 2019–22 (best combined return ÷ max DD); GATE (written now), in BOTH OOS and VALID:
  combined (v1.2 + adds) total R > v1.2's AND combined return ÷ max DD ≥ v1.2's AND the adds alone avg R > 0.
  Only a PASS gets ONE look at 2026 (`--final`, lockbox trades).
"""
import sys

import numpy as np
import pandas as pd
from numba import njit

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import build_levels, day_end_utc, htf_atr
from tsr.pipeline import apply_v12, build_trades, walk_forward

FINAL = "--final" in sys.argv
cal = cal_mod.load_all() if FINAL else cal_mod.load()
bars = load_bars("XAUUSD", allow_lockbox=FINAL)
if FINAL:
    P = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])
    P["pnl"] = P.w * P.r
else:
    t, X = build_trades(bars, cal, COST, 25.0, k=1.5)
    p, _ = walk_forward(t, X)
    P = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], bars, COST)
    P = P[P.entry_time < pd.Timestamp("2026-01-01", tz="UTC")].reset_index(drop=True)
idx = bars.index
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()
A = htf_atr(bars, "1h", 24).to_numpy()
day = build_levels(bars, 25.0)["day"].to_numpy()


@njit(cache=True)
def find_adds(e_idx, x_idx, side, h, l, c, N, max_adds):
    M = len(e_idx) * max_adds
    out_p = np.zeros(M, np.int64); out_sig = np.zeros(M, np.int64); out_low = np.zeros(M); out_depth_px = np.zeros(M)
    n = 0
    for k in range(len(e_idx)):
        s = side[k]
        best = h[e_idx[k]] if s > 0 else l[e_idx[k]]
        t_best = e_idx[k]
        worst = l[e_idx[k]] if s > 0 else h[e_idx[k]]
        adds = 0
        for j in range(e_idx[k] + 1, x_idx[k]):
            if adds >= max_adds:
                break
            paused = (j - t_best) >= N
            if s > 0:
                if paused and c[j] > best:
                    out_p[n] = k; out_sig[n] = j; out_low[n] = worst; out_depth_px[n] = best - worst; n += 1
                    adds += 1
                if h[j] > best:
                    best = h[j]; t_best = j; worst = l[j]
                elif l[j] < worst:
                    worst = l[j]
            else:
                if paused and c[j] < best:
                    out_p[n] = k; out_sig[n] = j; out_low[n] = worst; out_depth_px[n] = worst - best; n += 1
                    adds += 1
                if l[j] < best:
                    best = l[j]; t_best = j; worst = h[j]
                elif h[j] > worst:
                    worst = h[j]
    return out_p[:n], out_sig[:n], out_low[:n], out_depth_px[:n]


def adds_for(N, stop):
    k, sig, wlow, dpx = find_adds(P.entry_idx.to_numpy().astype(np.int64), P.exit_idx.to_numpy().astype(np.int64),
                                  P.side.to_numpy().astype(np.int64), h, l, c, N, 2)
    s = P.side.to_numpy()[k]
    a = A[sig]
    ts = idx[sig]
    fe = day_end_utc(pd.DatetimeIndex(day[sig]))
    nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
    o = pd.DataFrame({"ts": ts, "side": s, "entry_type": "market", "force_exit_ts": fe})
    if stop == "STRUCT":
        o["sl"] = wlow - s * 0.1 * a
    else:
        o["sl_dist"] = 1.5 * a
    tr = simulate(bars, o, COST)
    ok = tr.filled.to_numpy() & np.isfinite(tr.r.to_numpy())
    return pd.DataFrame({"parent": k[ok], "entry_time": tr.entry_time[ok].to_numpy(), "exit_idx": tr.exit_idx[ok].to_numpy(),
                         "r": tr.r[ok].to_numpy(), "depth_atr": (dpx / a)[ok],
                         "reason": tr.reason[ok].to_numpy(), "exit_px": tr.exit_px[ok].to_numpy()})


def book_stats(pnl_parent, adds, size):
    ev = pd.concat([pd.DataFrame({"t": idx[np.minimum(P.exit_idx.to_numpy(), len(idx) - 1)], "pnl": pnl_parent,
                                  "y": P.entry_time.dt.year.to_numpy()}),
                    pd.DataFrame({"t": idx[np.minimum(adds.exit_idx.to_numpy(), len(idx) - 1)], "pnl": size * adds.r.to_numpy(),
                                  "y": pd.to_datetime(adds.entry_time).dt.year.to_numpy()})]) if len(adds) else \
        pd.DataFrame({"t": idx[np.minimum(P.exit_idx.to_numpy(), len(idx) - 1)], "pnl": pnl_parent, "y": P.entry_time.dt.year.to_numpy()})
    out = {}
    pers = {"2026": (2026, 2026)} if FINAL else {"OOS": (2019, 2022), "VALID": (2023, 2025)}
    for pn, (a, b) in pers.items():
        g = ev[(ev.y >= a) & (ev.y <= b)].sort_values("t")
        eq = g.pnl.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(eq) else 0.0
        out[f"{pn} total R"], out[f"{pn} maxDD"] = g.pnl.sum(), dd
        out[f"{pn} ret/DD"] = g.pnl.sum() / abs(dd) if dd < 0 else np.nan
    return out


pers = {"2026": (2026, 2026)} if FINAL else {"OOS": (2019, 2022), "VALID": (2023, 2025)}
base = book_stats(P.pnl.to_numpy(), pd.DataFrame(columns=["exit_idx", "r", "entry_time"]), 0.0)
rows = [{"variant": "v1.2 alone", "adds": 0, **base}]
depth_rows = []
variants = [(15, "STRUCT"), (15, "WIDE"), (30, "STRUCT"), (30, "WIDE")]
if FINAL:
    variants = [tuple(v.split("-")) for v in sys.argv[sys.argv.index("--final") + 1:]][:1]
    variants = [(int(variants[0][0]), variants[0][1])]
cache = {}
for N, stop in variants:
    ad = adds_for(N, stop)
    cache[(N, stop)] = ad
    yrs = pd.to_datetime(ad.entry_time).dt.year
    for size in ((0.5, 1.0) if not FINAL else (float(sys.argv[-1]),)):
        st = book_stats(P.pnl.to_numpy(), ad, size)
        row = {"variant": f"N{N} {stop} ×{size}", "adds": len(ad), **st}
        for pn, (a, b) in pers.items():
            x = ad.r[(yrs >= a) & (yrs <= b)]
            row[f"{pn} adds avgR"] = x.mean()
            row[f"{pn} adds t"] = x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan
        rows.append(row)
    bins = pd.cut(ad.depth_atr, [-0.01, 0.25, 0.5, 1.0, 99], labels=["0–0.25 A", "0.25–0.5 A", "0.5–1 A", "> 1 A"])
    for pn, (a, b) in pers.items():
        m = ((yrs >= a) & (yrs <= b)).to_numpy()
        g = ad[m].groupby(bins[m], observed=True).r.agg(["size", "mean"])
        for bn, r in g.iterrows():
            depth_rows.append({"variant": f"N{N} {stop}", "period": pn, "pause depth": bn, "adds": int(r["size"]), "avg R": r["mean"]})
R = pd.DataFrame(rows).set_index("variant")
md = [__doc__.replace("\n", "  \n"), f"Parents (v1.2 trades): {len(P)}\n", "## Books\n", R.round(3).to_markdown()]
if not FINAL:
    b = R.loc["v1.2 alone"]
    cand = R.drop(index="v1.2 alone")
    best = cand["OOS ret/DD"].idxmax()
    r = cand.loc[best]
    ok = all(r[f"{q} total R"] > b[f"{q} total R"] and r[f"{q} ret/DD"] >= b[f"{q} ret/DD"] and r[f"{q} adds avgR"] > 0 for q in ("OOS", "VALID"))
    md.append(f"\nChosen on OOS: **{best}** → **{'PASS' if ok else 'FAIL'}**")
md += ["\n## Adds by pause depth (H1 ATR below the best price)\n", pd.DataFrame(depth_rows).round(3).to_markdown(index=False)]
name = "v12_adds_2026.md" if FINAL else "v12_adds.md"
(config.REPORTS / name).write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
