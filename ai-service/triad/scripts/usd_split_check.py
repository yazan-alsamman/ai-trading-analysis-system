"""USD-driven vs gold-specific moves, quick check (reports/usd_split_check.md). Design and GO rule FIXED before running (2026-11-28).

Idea: split every gold move into the part explained by the dollar and the part that is gold's own. Hypothesis:
- the USD part is already priced (lead-lag and news studies), so it carries no follow-through;
- the gold-specific part (gold moves while the DXY does not explain it) is real demand and CONTINUES.
The mirror (the gold-specific part fades) is checked with the same rule.

Data:
- gold `factory_common.load()`;
- synthetic DXY (data/processed/drivers + data/lockbox/drivers, used before), forward-filled ≤ 5 min onto gold's minutes.

Split:
- β = rolling OLS slope of gold's 15-min log returns on the DXY's 15-min log returns, over the previous 20 days
  (1,920 15-min bars), lagged one day (past only);
- for a lookback w ∈ {30, 60} min at decision bar t: move = ln G_t − ln G_{t−w}; USD part = β × (ln DXY_t − ln DXY_{t−w});
  RES = move − USD part;
- each series is z-scored by its own std over the previous 20 days of decision bars (lagged one day).

Decision bars:
- the M1 bars closing on the quarter hour, between 02:00 and 14:00 NY;
- families: RES (|z_res| ≥ 1.5, side = sign of RES), RAW (|z_move| ≥ 1.5, side = sign of the move; plain momentum
  baseline) and USD (|z_usd| ≥ 1.5, side = sign of the USD part);
- 60-min cool-down per family, side and w;
- CONT = trade the side above; REV = the opposite side.

Trade:
- market at the next M1 open;
- stop 1 × H1 ATR, no target;
- time exit after h ∈ {60, 120} bars; hard exit at 16:55 NY, or 5 min before the next USD high-impact release;
- GOLD_FXPRO_RAW, R = net ÷ the stop fixed at entry (`tsr.backtest.simulate`).

Windows: 2017–2023, 2024-01 → end, 2017 → end.

GO if RES (CONT or REV) has at least one (w, h) cell where all of these hold:
  (a) net R > 0 in BOTH 2017–23 and 2024 → end, and t ≥ 2.5 over 2017 → end;
  (b) it beats RAW of the same direction and (w, h) by ≥ 0.03R in BOTH periods (the gold-specific part adds information
      beyond the plain move);
  (c) the daily correlation (NY entry date, 0 on no-trade days) with INTRA-5 `intra5_cd_tp2_R` ≤ 0.10 over 2024 → end.
Otherwise STOP.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
c, A, mins, day = D["c"], D["A"], D["mins"], D["day"]
dx = pd.concat([pd.read_parquet(config.DATA / "processed" / "drivers" / "DXY_M1.parquet"),
                pd.read_parquet(config.DATA / "lockbox" / "drivers" / "DXY_M1.parquet")]).close
dx = dx[~dx.index.duplicated()].sort_index()
dxa = dx.reindex(idx, method="ffill", tolerance=pd.Timedelta(minutes=5)).to_numpy()
lg, ld = np.log(c), np.log(dxa)
N = len(c); pos = np.arange(N)
ny = idx.tz_convert("America/New_York")
# rolling beta on 15-min returns (all hours), lagged one day
q = np.flatnonzero(ny.minute % 15 == 14)
r_g = pd.Series(np.r_[np.nan, np.diff(lg[q])]); r_d = pd.Series(np.r_[np.nan, np.diff(ld[q])])
ok = r_g.notna() & r_d.notna() & (np.r_[0, np.diff(q)] <= 20)          # skip gaps
r_g[~ok] = np.nan; r_d[~ok] = np.nan
beta_q = (r_g.rolling(1920, min_periods=1000).cov(r_d) / r_d.rolling(1920, min_periods=1000).var()).shift(96).to_numpy()
beta = np.full(N, np.nan); beta[q] = beta_q
dec = q[(mins[q] >= 480) & (mins[q] < 1200) & np.isfinite(A[q]) & np.isfinite(beta[q])]
cal = cal_mod.load_all()
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]


def zscore(x):
    s = pd.Series(x)
    return (x / s.rolling(960, min_periods=500).std().shift(48)).to_numpy()   # 20 days × 48 decision bars, lagged ~1 day


def cooldown(cands, side):
    out = []
    for sd in (1, -1):
        last = -10 ** 9
        for i in cands[side == sd]:
            if i - last >= 60:
                out.append((i, sd)); last = i
    return out


orders = []
diag = []
for w in (30, 60):
    i = dec[dec >= w]
    move = lg[i] - lg[i - w]
    usd = beta[i] * (ld[i] - ld[i - w])
    res = move - usd
    ok2 = np.isfinite(move) & np.isfinite(usd)
    i, move, usd, res = i[ok2], move[ok2], usd[ok2], res[ok2]
    zs = {"RES": zscore(res), "RAW": zscore(move), "USD": zscore(usd)}
    raws = {"RES": res, "RAW": move, "USD": usd}
    fwd = np.array([lg[min(j + 60, N - 1)] - lg[j] for j in i])
    diag.append({"w": w, "corr(fwd60, RES)": np.corrcoef(fwd, res)[0, 1], "corr(fwd60, USD part)": np.corrcoef(fwd, usd)[0, 1],
                 "corr(fwd60, move)": np.corrcoef(fwd, move)[0, 1], "median beta": np.nanmedian(beta[i]),
                 "share of move variance from USD": np.var(usd) / np.var(move)})
    for fam, z in zs.items():
        m = np.isfinite(z) & (np.abs(z) >= 1.5)
        for j, sd in cooldown(i[m], np.sign(raws[fam][m]).astype(int)):
            for h in (60, 120):
                for mode, s in (("CONT", sd), ("REV", -sd)):
                    orders.append((fam, mode, w, h, j, s))
O = pd.DataFrame(orders, columns=["fam", "mode", "w", "h", "i", "side"])
ts = idx[O.i.to_numpy()]
fe = day_end_utc(day[O.i.to_numpy()])
nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
t = simulate(bars, pd.DataFrame({"ts": ts, "side": O.side.to_numpy(), "entry_type": "market", "sl_dist": A[O.i.to_numpy()],
                                 "time_stop_bars": O.h.to_numpy(), "force_exit_ts": fe}), GOLD_FXPRO_RAW)
O["r"] = t.r.to_numpy(); O = O[t.filled.to_numpy()].copy()
O["year"] = ts[t.filled.to_numpy()].year
O["d"] = ts[t.filled.to_numpy()].tz_convert("America/New_York").date
ALLD = pd.Index(sorted(set(pd.DatetimeIndex(np.unique(day)).date) | set(I5.index)))
rows = []
for (fam, mode, w, h), g in O.groupby(["fam", "mode", "w", "h"]):
    r = {"fam": fam, "mode": mode, "w": w, "h": h}
    for nm, lo, hi in (("17-23", 2017, 2023), ("24-26", 2024, 2026), ("17→", 2017, 2026)):
        gg = g[(g.year >= lo) & (g.year <= hi)]
        r[f"n {nm}"] = len(gg); r[f"R {nm}"] = gg.r.mean(); r[f"t {nm}"] = gg.r.mean() / (gg.r.std() / np.sqrt(len(gg)))
    g24 = g[g.year >= 2024]
    dd_ = pd.Index([d for d in ALLD if d >= pd.Timestamp("2024-01-01").date()])
    r["corr INTRA-5 24→"] = g24.groupby("d").r.sum().reindex(dd_, fill_value=0.0).corr(I5.reindex(dd_, fill_value=0.0))
    rows.append(r)
T = pd.DataFrame(rows)
md = [__doc__.replace("\n", "  \n"), "\n## Diagnostics (decision bars 2016 → end)\n", pd.DataFrame(diag).round(4).to_markdown(index=False),
      "\n## All cells\n", T.round(3).to_markdown(index=False)]
verdict = "STOP"; lines = []
for mode in ("CONT", "REV"):
    res_ = T[(T.fam == "RES") & (T["mode"] == mode)]
    for _, r in res_.iterrows():
        raw = T[(T.fam == "RAW") & (T["mode"] == mode) & (T.w == r.w) & (T.h == r.h)].iloc[0]
        a_ = r["R 17-23"] > 0 and r["R 24-26"] > 0 and r["t 17→"] >= 2.5
        b_ = (r["R 17-23"] - raw["R 17-23"] >= 0.03) and (r["R 24-26"] - raw["R 24-26"] >= 0.03)
        c_ = r["corr INTRA-5 24→"] <= 0.10
        lines.append(f"RES {mode} w={r.w} h={r.h}: (a) {'Y' if a_ else 'N'} (b) {'Y' if b_ else 'N'} "
                     f"[vs RAW {r['R 17-23'] - raw['R 17-23']:+.3f} / {r['R 24-26'] - raw['R 24-26']:+.3f}] (c) {'Y' if c_ else 'N'}")
        if a_ and b_ and c_:
            verdict = f"GO (RES {mode} w={r.w} h={r.h})"
md += ["\n## Gate per RES cell\n", "  \n".join(lines), f"\n# Verdict: **{verdict}**"]
(config.REPORTS / "usd_split_check.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
