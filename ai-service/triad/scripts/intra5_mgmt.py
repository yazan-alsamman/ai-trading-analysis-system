"""INTRA-5 C+D management round (docs/INTRA5_MGMT.md). Writes reports/intra5_mgmt.md."""
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402  (the same bars the INTRA-5 rows were built on)
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
R = pd.read_parquet(P / "intra5_rows.parquet")
p = np.load(P / "intra5_scores_regens.npy")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[k - 3:k]).sum())))
B = R[sel].assign(s=p[sel]).sort_values(["entry_idx", "s"], ascending=[True, False]).drop_duplicates("entry_idx").reset_index(drop=True)
assert (idx[B.entry_idx.to_numpy()] == pd.DatetimeIndex(B.entry_time)).all(), "bars do not match the rows"
sig_i = B.entry_idx.to_numpy() - 1
force_idx = B.exit_idx.to_numpy()          # placeholder; recomputed below from the M0 run
# M0 exit time = the research forced exit unless the stop came first; rebuild the forced-exit timestamps
from tsr import calendar as cal_mod  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
cal = cal_mod.load_all()
fe = day_end_utc(D["day"][sig_i])
nxt = next_news_utc(cal, idx[sig_i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
base = pd.DataFrame({"ts": idx[sig_i], "side": B.side.to_numpy(), "entry_type": "market", "sl_dist": B.risk.to_numpy(),
                     "time_stop_bars": 0, "force_exit_ts": fe})
atr_h1 = pd.Series(D["A"], index=idx)
VAR = {"M0": {}, "TP1": {"tp_r": 1.0}, "TP2": {"tp_r": 2.0}, "TP3": {"tp_r": 3.0},
       "P1": {"partial_r": 1.0, "partial_frac": 0.5}, "P1BE": {"partial_r": 1.0, "partial_frac": 0.5, "be_trigger_r": 1.0, "be_offset_r": 0.02},
       "BE1": {"be_trigger_r": 1.0, "be_offset_r": 0.02}, "TRAIL": {"trail_atr": 1.0, "trail_start_r": 1.0}}
res = {}
for name, kw in VAR.items():
    o = base.copy()
    for k_, v in kw.items():
        o[k_] = v
    t = simulate(bars, o, COST, atr=atr_h1)
    res[name] = t.r.to_numpy()
    print(name, round(np.nanmean(res[name]), 4), flush=True)
print("M0 vs research r corr:", np.corrcoef(res["M0"], B.r.to_numpy())[0, 1].round(4), " mean", B.r.mean().round(4))

# ---- M8 (custom): M5 swings confirmed 2 bars later, ATR(14, M5), decisions at M5 close
m5 = bars.resample("5min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
last_m1 = idx.searchsorted(m5.index + pd.Timedelta(minutes=5), side="left") - 1     # M1 position of each M5 bar's last minute
hi5, lo5, cl5 = m5.high.to_numpy(), m5.low.to_numpy(), m5.close.to_numpy()
tr5 = np.maximum(hi5 - lo5, np.maximum(np.abs(hi5 - np.r_[np.nan, cl5[:-1]]), np.abs(lo5 - np.r_[np.nan, cl5[:-1]])))
atr5 = pd.Series(tr5).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean().to_numpy()
n5 = len(m5)
sw_lo = np.full(n5, np.nan); sw_hi = np.full(n5, np.nan)
last_l, last_h = np.nan, np.nan
for j in range(4, n5):
    k = j - 2                                  # bar k is confirmed at the close of bar j = k + 2
    if lo5[k] <= min(lo5[k - 2], lo5[k - 1], lo5[k + 1], lo5[k + 2]):
        last_l = lo5[k]
    if hi5[k] >= max(hi5[k - 2], hi5[k - 1], hi5[k + 1], hi5[k + 2]):
        last_h = hi5[k]
    sw_lo[j], sw_hi[j] = last_l, last_h
# per M1 bar: is it an M5 close, and the M5 values at that close
is5 = np.full(len(idx), -1, np.int64)
ok = (last_m1 >= 0) & (last_m1 < len(idx))
is5[last_m1[ok]] = np.flatnonzero(ok)


@njit(cache=True)
def m8(o, h, l, c, spr, entry_i, side, d, force_i, is5, hi5, lo5, sw_lo, sw_hi, atr5, slip_m, slip_s, comm_rt):
    out = np.full(len(entry_i), np.nan)
    for t in range(len(entry_i)):
        e = entry_i[t]; s = side[t]; D_ = d[t]; f = force_i[t]
        ep = o[e] + (spr[e] if s > 0 else 0.0) + s * slip_m
        sl = ep - s * D_; armed = False; px = np.nan
        j = e
        while j < len(o):
            if j >= f:                                         # forced exit at this bar's open
                px = o[j] + (spr[j] if s < 0 else 0.0) - s * slip_m; break
            adv = l[j] if s > 0 else h[j] + spr[j]
            if s * (adv - sl) <= 0:
                px = sl - s * slip_s; break
            k5 = is5[j]
            if k5 >= 0:                                        # an M5 bar closed with this M1 bar
                fav = hi5[k5] if s > 0 else lo5[k5] + spr[j]
                if not armed and s * (fav - ep) >= D_:
                    armed = True
                    be = ep + s * (spr[j] + comm_rt)           # entry + cost
                    if s * (be - sl) > 0:
                        sl = be
                if armed:
                    sw = sw_lo[k5] - 0.1 * atr5[k5] if s > 0 else sw_hi[k5] + 0.1 * atr5[k5] + spr[j]
                    if sw == sw and s * (sw - sl) > 0 and s * ((c[j] if s > 0 else c[j] + spr[j]) - sw) > 0:
                        sl = sw
            j += 1
        if px == px:
            out[t] = (s * (px - ep) - comm_rt) / D_
    return out


spr = COST.effective_spread(bars["spread"])
fidx = idx.searchsorted(pd.DatetimeIndex(fe), side="left")
res["M8"] = m8(bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy(), spr,
               B.entry_idx.to_numpy().astype(np.int64), B.side.to_numpy().astype(np.int64), B.risk.to_numpy(), fidx.astype(np.int64),
               is5, hi5, lo5, sw_lo, sw_hi, atr5, COST.slip_market, COST.slip_stop, 2 * COST.commission_per_unit_side)
print("M8", round(np.nanmean(res["M8"]), 4))

days_all = {}


def metrics(r, lo, hi):
    g = B.assign(r=r)
    g = g[(g.m >= pd.Period(lo, "M")) & (g.m <= pd.Period(hi, "M"))]
    nd = tdays[(tdays.index >= pd.Period(lo, "M")) & (tdays.index <= pd.Period(hi, "M"))]
    days = pd.Index(sorted(R[R.m.isin(nd.index)].d.unique()))
    day = g.r.groupby(g.d).sum().reindex(days, fill_value=0.0); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"R": g.r.mean(), "win%": 100 * (g.r > 0).mean(), "totR": day.sum(), "Sharpe(d)": day.mean() / day.std() * np.sqrt(252),
            "maxDD": dd, "ret/DD": day.sum() / abs(dd), "worst day": day.min()}


rows = []
for name, r in res.items():
    for per, lo, hi in (("2017-23", "2017-04", "2023-12"), ("2024-26", "2024-01", "2026-12"), ("2025-26", "2025-01", "2026-12")):
        rows.append({"variant": name, "period": per, **metrics(r, lo, hi)})
T = pd.DataFrame(rows)
piv = T.pivot(index="variant", columns="period").reindex(list(res))
m0 = piv.loc["M0"]
gate = {v: bool(piv.loc[v, ("Sharpe(d)", "2017-23")] > m0[("Sharpe(d)", "2017-23")] and piv.loc[v, ("Sharpe(d)", "2024-26")] > m0[("Sharpe(d)", "2024-26")]
                and piv.loc[v, ("ret/DD", "2024-26")] >= m0[("ret/DD", "2024-26")] and piv.loc[v, ("R", "2024-26")] >= m0[("R", "2024-26")] - 0.02)
        for v in res if v != "M0"}
Y = pd.DataFrame({k: B.assign(r=v).groupby(B.m.dt.year).r.mean() for k, v in res.items()})
md = [open("docs/INTRA5_MGMT.md", encoding="utf-8").read(), "\n# Results\n", piv.round(3).to_markdown(),
      "\nGate vs M0: " + ", ".join(f"{k} {'PASS' if g else 'fail'}" for k, g in gate.items()),
      "\n## Avg R by year\n", Y.round(3).to_markdown()]
(config.REPORTS / "intra5_mgmt.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print(piv.round(3).to_string()); print(gate); print(Y.round(3).to_string())
