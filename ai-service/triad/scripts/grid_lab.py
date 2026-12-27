"""GRID-LAB (docs/GRID_LAB.md): neutral gold grid + drawdown-limiting layers. One run. Writes reports/grid_lab.md."""
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
o, h, l, c = D["o"], D["h"], D["l"], D["c"]
spr = np.asarray(COST.effective_spread(bars["spread"]), dtype=np.float64)
COMM = 2 * COST.commission_per_unit_side          # $ per oz round trip
SLIP = COST.slip_market
F = pd.read_parquet(P / "quiet_fade_forecast.parquet")
F = F[F.ts >= pd.Timestamp("2024-01-01", tz="UTC")].reset_index(drop=True)
# news: flat 5 min before, no fills until 30 min after
cal = cal_mod.load_all()
ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").drop_duplicates()
ev = pd.DatetimeIndex(ev[(ev >= pd.Timestamp("2024-01-01", tz="UTC"))])
flat_at = np.zeros(len(idx), np.bool_); blocked = np.zeros(len(idx), np.bool_)
for t in ev:
    j0 = idx.searchsorted(t - pd.Timedelta(minutes=5)); j1 = idx.searchsorted(t + pd.Timedelta(minutes=30))
    if j0 < len(idx):
        flat_at[j0] = True; blocked[j0:j1] = True
no_news = np.zeros(len(idx), np.bool_)


@njit(cache=True)
def run(o, h, l, c, spr, a_arr, e_arr, step, L, edge, basket, flat_at, blocked, comm, slip):
    nd = len(a_arr)
    day_pnl = np.zeros(nd); fills = np.zeros(nd); eq_min = np.zeros(nd); eq_max = np.zeros(nd)
    eq_path = np.zeros(0)
    for d in range(nd):
        a = a_arr[d]; e = e_arr[d]
        if a < 0:
            continue
        A = o[a]
        bo = np.zeros(L, np.bool_); so = np.zeros(L, np.bool_)
        bfb = np.zeros(L, np.int64); sfb = np.zeros(L, np.int64)
        real = 0.0; nf = 0; mn = 0.0; mx = 0.0; stopped = False
        for i in range(a, e + 1):
            if flat_at[i]:
                for k in range(L):
                    if bo[k]:
                        real += (o[i] - slip) - (A - (k + 1) * step) - comm; bo[k] = False
                    if so[k]:
                        real += (A + (k + 1) * step) - (o[i] + spr[i] + slip) - comm; so[k] = False
            if not blocked[i]:
                for k in range(L):
                    lv = A - (k + 1) * step
                    if (not bo[k]) and l[i] + spr[i] <= lv:
                        bo[k] = True; bfb[k] = i; nf += 1
                    lv = A + (k + 1) * step
                    if (not so[k]) and h[i] >= lv:
                        so[k] = True; sfb[k] = i; nf += 1
            for k in range(L):
                if bo[k] and bfb[k] < i and h[i] >= A - k * step:
                    real += step - comm; bo[k] = False
                if so[k] and sfb[k] < i and l[i] + spr[i] <= A + k * step:
                    real += step - comm; so[k] = False
            if basket > 0:
                fw = 0.0
                for k in range(L):
                    if bo[k]:
                        fw += l[i] - (A - (k + 1) * step) - comm
                    if so[k]:
                        fw += (A + (k + 1) * step) - (h[i] + spr[i]) - comm
                if real + fw <= -basket:
                    for k in range(L):
                        if bo[k]:
                            real += (l[i] - slip) - (A - (k + 1) * step) - comm; bo[k] = False
                        if so[k]:
                            real += (A + (k + 1) * step) - (h[i] + spr[i] + slip) - comm; so[k] = False
                    stopped = True
            if (not stopped) and edge and (c[i] > A + (L + 1) * step or c[i] < A - (L + 1) * step):
                for k in range(L):
                    if bo[k]:
                        real += (c[i] - slip) - (A - (k + 1) * step) - comm; bo[k] = False
                    if so[k]:
                        real += (A + (k + 1) * step) - (c[i] + spr[i] + slip) - comm; so[k] = False
                stopped = True
            fl = 0.0
            for k in range(L):
                if bo[k]:
                    fl += c[i] - (A - (k + 1) * step) - comm
                if so[k]:
                    fl += (A + (k + 1) * step) - (c[i] + spr[i]) - comm
            eqv = real + fl
            if eqv < mn:
                mn = eqv
            if eqv > mx:
                mx = eqv
            if stopped:
                break
        if not stopped:
            for k in range(L):
                if bo[k]:
                    real += (c[e] - slip) - (A - (k + 1) * step) - comm
                if so[k]:
                    real += (A + (k + 1) * step) - (c[e] + spr[e] + slip) - comm
        day_pnl[d] = real; fills[d] = nf; eq_min[d] = mn; eq_max[d] = mx
    return day_pnl, fills, eq_min, eq_max


a_all = (F.i.to_numpy() + 1).astype(np.int64); e_all = F.x.to_numpy().astype(np.int64)
VAR = {"G0": dict(L=10, edge=False, basket=0.0, news=False, skip=False),
       "G1": dict(L=5, edge=False, basket=0.0, news=False, skip=False),
       "G2": dict(L=5, edge=True, basket=0.0, news=False, skip=False),
       "G3": dict(L=5, edge=False, basket=80.0, news=False, skip=False),
       "G4": dict(L=5, edge=False, basket=80.0, news=True, skip=False),
       "G5": dict(L=5, edge=False, basket=80.0, news=True, skip=True),
       "G6": dict(L=5, edge=True, basket=80.0, news=True, skip=True)}
years = F.ts.dt.year.to_numpy()
rows = []
for step in (3.0, 6.0):
    for name, v in VAR.items():
        a_ = a_all.copy()
        if v["skip"]:
            a_[(F.pred_q == 5).to_numpy()] = -1
        dp, nf, mn, mx = run(o, h, l, c, spr, a_, e_all, step, v["L"], v["edge"], v["basket"],
                             flat_at if v["news"] else no_news, blocked if v["news"] else no_news, COMM, SLIP)
        for y in (2024, 2025, 2026):
            m = years == y
            cum_before = np.r_[0.0, np.cumsum(dp[m])[:-1]]
            lows = cum_before + mn[m]; highs = np.maximum(cum_before + mx[m], cum_before + dp[m])
            peak = np.maximum.accumulate(np.r_[0.0, highs])[:-1]
            peak = np.maximum(peak, cum_before)
            dd = (lows - peak).min()
            x = dp[m]
            rows.append({"step $": step, "variant": name, "year": y, "net $": x.sum(), "net % of $4k": 100 * x.sum() / 4000,
                         "daily t": x.mean() / (x.std() / np.sqrt(len(x))) if x.std() > 0 else np.nan,
                         "% days +": 100 * (x > 0).mean(), "fills/day": nf[m].mean(), "max equity DD $": dd,
                         "max DD %": 100 * dd / 4000, "worst day $": x.min(), "days": int((a_[m] >= 0).sum())})
        x = dp[years >= 2025]
        rows.append({"step $": step, "variant": name, "year": "2025→", "net $": x.sum(), "net % of $4k": 100 * x.sum() / 4000,
                     "daily t": x.mean() / (x.std() / np.sqrt(len(x))), "% days +": 100 * (x > 0).mean(),
                     "fills/day": nf[years >= 2025].mean()})
        print(step, name, round(x.sum(), 1), flush=True)
T = pd.DataFrame(rows)
gate = []
for (step, name), g in T.groupby(["step $", "variant"]):
    g = g.set_index("year")
    ok = (g.loc[2025, "net $"] > 0 and g.loc[2026, "net $"] > 0 and g.loc["2025→", "daily t"] >= 2
          and g.loc[2025, "max equity DD $"] >= -800 and g.loc[2026, "max equity DD $"] >= -800)
    gate.append({"step $": step, "variant": name, "works": "YES" if ok else "NO"})
G = pd.DataFrame(gate)
atr = pd.Series(D["A"], index=idx)
atr_y = atr[atr.index >= "2024-01-01"].groupby(atr[atr.index >= "2024-01-01"].index.year).median()
md = [open("docs/GRID_LAB.md", encoding="utf-8").read(), "\n\n# Results (one run)\n",
      "H1 ATR median by year: " + ", ".join(f"{y} ${v:.1f}" for y, v in atr_y.items()) + "\n",
      T.round(2).to_markdown(index=False), "\n## Gate\n", G.to_markdown(index=False),
      f"\n# Verdict: **{'some cell works' if (G.works == 'YES').any() else 'NO cell works'}**"]
(config.REPORTS / "grid_lab.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
