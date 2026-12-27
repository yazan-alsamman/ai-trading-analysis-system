"""DEEP-PAUSE adds to v1.2 — one look at 2026 (user 2026-11-27). Rule and gate fixed BEFORE running; chosen from the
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


k, sig, dpx = find_adds(P.entry_idx.to_numpy().astype(np.int64), P.exit_idx.to_numpy().astype(np.int64),
                        P.side.to_numpy().astype(np.int64), h, l, c, 30, 2)
keep = dpx / A[sig] > 1.0
k, sig = k[keep], sig[keep]
ts = idx[sig]
fe = day_end_utc(pd.DatetimeIndex(day[sig]))
nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
tr = simulate(bars, pd.DataFrame({"ts": ts, "side": P.side.to_numpy()[k], "entry_type": "market", "sl_dist": 1.5 * A[sig],
                                  "force_exit_ts": fe}), COST)
ok = tr.filled.to_numpy()
AD = pd.DataFrame({"t": tr.exit_time[ok].to_numpy(), "r": tr.r[ok].to_numpy(), "y": tr.entry_time[ok].dt.year.to_numpy(), "et": tr.entry_time[ok].to_numpy()})
AD[AD.y == 2026].to_csv(config.DATA / "live_replay_add" / "research_adds_2026.csv", index=False)


def stats(a, b, with_adds):
    par = P[P.entry_time.dt.year.between(a, b)]
    ev = pd.DataFrame({"t": idx[np.minimum(par.exit_idx.to_numpy(), len(idx) - 1)], "pnl": par.pnl.to_numpy()})
    ad = AD[(AD.y >= a) & (AD.y <= b)]
    if with_adds:
        ev = pd.concat([ev, pd.DataFrame({"t": pd.to_datetime(ad.t, utc=True), "pnl": 0.5 * ad.r.to_numpy()})])
    ev = ev.sort_values("t")
    eq = ev.pnl.cumsum().to_numpy()
    dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    return {"total R": ev.pnl.sum(), "maxDD": dd, "ret/DD": ev.pnl.sum() / abs(dd) if dd < 0 else np.nan,
            "adds": len(ad) if with_adds else 0, "adds avg R": ad.r.mean() if with_adds else np.nan,
            "adds t": ad.r.mean() / (ad.r.std(ddof=1) / np.sqrt(len(ad))) if with_adds and len(ad) > 2 else np.nan}


rows = []
for pn, (a, b) in (("2019-22 (in-sample)", (2019, 2022)), ("2023-25 (in-sample)", (2023, 2025)), ("2026 ONE LOOK", (2026, 2026))):
    for lab, w in (("v1.2 alone", False), ("v1.2 + deep-pause adds ×0.5", True)):
        rows.append({"period": pn, "book": lab, **stats(a, b, w)})
R = pd.DataFrame(rows)
v, x = R.iloc[-2], R.iloc[-1]
ok = x["adds avg R"] > 0 and x["total R"] > v["total R"] and x["ret/DD"] >= v["ret/DD"]
md = [__doc__.replace("\n", "  \n"), R.round(3).to_markdown(index=False), f"\n**2026 verdict: {'PASS' if ok else 'FAIL'}**"]
(config.REPORTS / "v12_adds_deep_2026.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
