"""GRID around the deep-pause adds (size / depth / pause length / stop) — exploration on 2019–25; 2026 shown as information only.
Based on: DEEP-PAUSE adds to v1.2 — one look at 2026 (user 2026-11-27). Rule and gate fixed BEFORE running; chosen from the
2019–25 depth table of reports/v12_adds.md (so 2019–25 is in-sample for this rule and shown only for context).

RULE: the chosen v12_adds variant (N30 WIDE ×0.5) but an add is taken ONLY if the pause pulled back MORE THAN 1 × H1 ATR from the
best price before the resumption. v1.2's own trades untouched. Add: market at the next open, stop 1.5 × H1 ATR, no TP, out 5 min
before the next high-impact USD release or at 16:55 NY, size 0.5R, ≤ 2 per parent. Raw costs.
2026 = the official v1.2 lockbox trades as parents (entries 2026-01-10 → 2026-11-05).
GATE (2026): the adds alone avg net R > 0 AND (v1.2 + adds) total R > v1.2 alone AND (v1.2 + adds) return ÷ max DD ≥ v1.2's.
"""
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

cal = cal_mod.load_all()
bars = load_bars("XAUUSD", allow_lockbox=True)
idx = bars.index
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()
A = htf_atr(bars, "1h", 24).to_numpy()
day = build_levels(bars, 25.0)["day"].to_numpy()

# parents: dev walk-forward (context) on the dev file, mapped to the combined index; and the 2026 lockbox trades
dev_bars = load_bars("XAUUSD")
t, X = build_trades(dev_bars, cal_mod.load(), COST, 25.0, k=1.5)
p, _ = walk_forward(t, X)
Pd = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], dev_bars, COST)
Pd = Pd[Pd.entry_time < pd.Timestamp("2026-01-01", tz="UTC")].copy()
assert (idx[: len(dev_bars)] == dev_bars.index).all()       # dev bars are the first part of the combined file
Pd["pnl"] = Pd.w * Pd.r
Pl = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])
Pl["pnl"] = Pl.w * Pl.r
cols = ["entry_idx", "exit_idx", "side", "entry_px", "risk", "r", "w", "pnl", "entry_time"]
P = pd.concat([Pd[cols], Pl[cols]], ignore_index=True)
P["entry_time"] = pd.to_datetime(P.entry_time, utc=True)


@njit(cache=True)
def find_adds(e_idx, x_idx, side, h, l, c, N, max_adds):
    M = len(e_idx) * max_adds
    out_p = np.zeros(M, np.int64); out_sig = np.zeros(M, np.int64); out_depth = np.zeros(M)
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
                    out_p[n] = k; out_sig[n] = j; out_depth[n] = best - worst; n += 1; adds += 1
                if h[j] > best:
                    best = h[j]; t_best = j; worst = l[j]
                elif l[j] < worst:
                    worst = l[j]
            else:
                if paused and c[j] < best:
                    out_p[n] = k; out_sig[n] = j; out_depth[n] = worst - best; n += 1; adds += 1
                if l[j] < best:
                    best = l[j]; t_best = j; worst = h[j]
                elif h[j] > worst:
                    worst = h[j]
    return out_p[:n], out_sig[:n], out_depth[:n]



def run(N, depth, stop_k, max_adds=2):
    k, sig, dpx = find_adds(P.entry_idx.to_numpy().astype(np.int64), P.exit_idx.to_numpy().astype(np.int64),
                            P.side.to_numpy().astype(np.int64), h, l, c, N, max_adds)
    keep = dpx / A[sig] > depth
    k, sig = k[keep], sig[keep]
    ts = idx[sig]
    fe = day_end_utc(pd.DatetimeIndex(day[sig]))
    nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
    tr = simulate(bars, pd.DataFrame({"ts": ts, "side": P.side.to_numpy()[k], "entry_type": "market", "sl_dist": stop_k * A[sig],
                                      "force_exit_ts": fe}), COST)
    ok = tr.filled.to_numpy()
    return pd.DataFrame({"t": tr.exit_time[ok].to_numpy(), "r": tr.r[ok].to_numpy(), "y": tr.entry_time[ok].dt.year.to_numpy()})


def stats(AD, a, b, size):
    par = P[P.entry_time.dt.year.between(a, b)]
    ev = pd.DataFrame({"t": idx[np.minimum(par.exit_idx.to_numpy(), len(idx) - 1)], "pnl": par.pnl.to_numpy()})
    ad = AD[(AD.y >= a) & (AD.y <= b)]
    if size > 0:
        ev = pd.concat([ev, pd.DataFrame({"t": pd.to_datetime(ad.t, utc=True), "pnl": size * ad.r.to_numpy()})])
    ev = ev.sort_values("t")
    eq = ev.pnl.cumsum().to_numpy()
    dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    return ev.pnl.sum(), dd, len(ad), ad.r.mean()


rows = []
base = run(30, 1.0, 1.5)
for N, depth, stop_k, size in ([(30, 1.0, 1.5, s) for s in (0.0, 0.5, 0.75, 1.0)] +
                               [(30, d, 1.5, 0.5) for d in (0.5, 0.75, 1.25, 1.5)] +
                               [(15, 1.0, 1.5, 0.5), (45, 1.0, 1.5, 0.5), (30, 1.0, 2.0, 0.5), (30, 1.0, 1.0, 0.5)]):
    AD = base if (N, depth, stop_k) == (30, 1.0, 1.5) else run(N, depth, stop_k)
    row = {"N min": N, "depth > A": depth, "stop A": stop_k, "size R": size}
    for pn, (a, b) in (("19-22", (2019, 2022)), ("23-25", (2023, 2025)), ("2026 info", (2026, 2026))):
        tot, dd, n, av = stats(AD, a, b, size)
        row.update({f"{pn} total": tot, f"{pn} DD": dd, f"{pn} ret/DD": tot / abs(dd), f"{pn} adds": n, f"{pn} add avgR": av})
    rows.append(row)
R = pd.DataFrame(rows)
md = [__doc__.replace(chr(10), "  " + chr(10)), R.round(2).to_markdown(index=False)]
(config.REPORTS / "v12_adds_deep_grid.md").write_text(chr(10).join(md), encoding="utf-8")
print(R.round(2).to_string(index=False))
