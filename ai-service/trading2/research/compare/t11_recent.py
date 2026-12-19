"""Descriptive (not a trial): the four trial-11 arms on 2024-01 .. 2026-06 only, at every time scale, with concentration,
overlap and portfolio fit vs TRIAD SWARM / TREND and T10. Nothing here is chosen or changed."""
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, "research/trials")
from run_t6 import stats
pd.set_option("display.width", 250)
O = "research/trials/out/"; P = "D:/trading_senior/data/processed/"
D0, D1 = pd.Timestamp("2024-01-01"), pd.Timestamp("2026-07-01")


def td(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


def prep(d, rcol, w):
    x = pd.DataFrame({"entry_time": pd.DatetimeIndex(d.entry_time), "side": d.side.to_numpy(), "r": d[rcol].to_numpy(),
                      "w": w if np.isscalar(w) else np.asarray(w)})
    x["pnl"] = x.w * x.r; x["day"] = td(x.entry_time)
    if "entry_idx" in d:
        x["entry_idx"] = d.entry_idx.to_numpy()
    return x[(x.day >= D0) & (x.day < D1)].reset_index(drop=True)


A = {a: prep(pd.read_parquet(O + f"t11_book_{a}.parquet"), "r", pd.read_parquet(O + f"t11_book_{a}.parquet").w) for a in ("Y_C", "M_R", "Y_R", "M_C")}
sw = pd.read_parquet(P + "regime_gate_swarm_books.parquet"); sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
X = {"SWARM": prep(sw, "r", 0.25), "TREND": prep(pd.read_parquet(P + "intra5_cd_tp2_book.parquet"), "r_tp2", 0.5),
     "T10": prep(pd.read_parquet(O + "t10_book_main.parquet"), "r", 0.5)}
B = {**A, **X}
days = pd.DatetimeIndex(sorted(set().union(*[set(b.day) for b in B.values()])))
DS = pd.DataFrame({n: b.groupby("day").pnl.sum().reindex(days, fill_value=0.0) for n, b in B.items()})

rows = {}
for n in A:
    b = A[n]; s = stats(DS[n], len(b))
    ny = b.entry_time.dt.tz_convert("America/New_York"); h = ny.dt.hour
    sun = (ny.dt.dayofweek == 6) | ((ny.dt.dayofweek == 0) & (h < 3)); asia = (h >= 18) | (h < 3)
    act = DS[n][DS[n] != 0].sort_values(ascending=False)
    rows[n] = {"trades": len(b), "trades/day": len(b) / len(days), "R/risk": b.pnl.sum() / b.w.sum(), "flat r": b.r.mean(),
               "win%": (b.r > 0).mean() * 100, "total R": b.pnl.sum(), "max DD": s["max_dd_R"], "ret/DD": s["ret/dd"],
               "Sharpe ann": s["daily_SR_ann"], "pos days%": s["pos_days%"], "pos months%": s["pos_months%"],
               "top10 days share%": act.head(10).sum() / b.pnl.sum() * 100, "R w/o top10% days": s["R_wo_top10%days"],
               "long%": (b.side > 0).mean() * 100, "R long": b.r[b.side > 0].mean(), "R short": b.r[b.side < 0].mean(),
               "Asia share of R%": b.pnl[asia].sum() / b.pnl.sum() * 100, "Sunday share of R%": b.pnl[sun].sum() / b.pnl.sum() * 100}
print("=== 2024-01 .. 2026-06, each arm"); print(pd.DataFrame(rows).round(3).to_string())

print("\n=== by half-year (R per unit risk | total R)")
for n in A:
    b = A[n]; hy = b.day.dt.year.astype(str) + np.where(b.day.dt.month <= 6, "H1", "H2")
    g = b.groupby(hy).apply(lambda x: f"{x.pnl.sum() / x.w.sum():+.3f} | {x.pnl.sum():+.1f}")
    print(n, " ; ".join(f"{k}: {v}" for k, v in g.items()))
print("\n=== by quarter, total R"); Q = DS[list(A)].groupby(DS.index.to_period("Q")).sum(); print(Q.round(1).T.to_string())
print("\n=== monthly total R"); M = DS[list(A) + list(X)].groupby(DS.index.to_period("M")).sum(); print(M.round(1).to_string())
print("positive months %:", (M > 0).mean().mul(100).round(0).to_dict())
print("\n=== weekly: positive weeks %, worst week"); W = DS[list(A)].groupby(DS.index.to_period("W")).sum()
print(pd.DataFrame({"pos weeks%": (W[W != 0] > 0).mean() * 100, "worst week": W.min(), "best week": W.max()}).round(1).T.to_string())
print("\n=== daily correlation (2024-26)"); print(DS.corr().round(3).to_string())
print("\n=== monthly correlation"); print(M.corr().round(3).to_string())

k = lambda b: set(zip(b.entry_idx, b.side))
sh = k(A["M_R"]) & k(A["Y_C"])
m = A["M_R"][[(i, s) in sh for i, s in zip(A["M_R"].entry_idx, A["M_R"].side)]]
nm = A["M_R"][[(i, s) not in sh for i, s in zip(A["M_R"].entry_idx, A["M_R"].side)]]
print(f"\nM_R trades shared with Y_C: {len(m)} R {m.r.mean():+.3f} | only in M_R: {len(nm)} R {nm.r.mean():+.3f} (Asia {((nm.entry_time.dt.tz_convert('America/New_York').dt.hour >= 18) | (nm.entry_time.dt.tz_convert('America/New_York').dt.hour < 3)).mean():.0%}, long {(nm.side > 0).mean():.0%})")

TS = DS.SWARM + DS.TREND
combos = {"Y_C (LEVELS now)": DS.Y_C, "M_R": DS.M_R, "SWARM+TREND": TS, "Y_C + SWARM+TREND": DS.Y_C + TS,
          "M_R + SWARM+TREND": DS.M_R + TS, "Y_C + M_R": DS.Y_C + DS.M_R, "Y_C + T10": DS.Y_C + DS.T10, "M_R + T10": DS.M_R + DS.T10}
print("\n=== portfolios (2024-26)")
print(pd.DataFrame({c: {k_: stats(v)[k_] for k_ in ("total_R", "max_dd_R", "ret/dd", "pos_months%", "daily_SR_ann", "R_wo_top10%days")}
                    for c, v in combos.items()}).T.round(2).to_string())
print(f"\nmonths SWARM+TREND negative: {(M.SWARM + M.TREND < 0).sum()}; M_R positive in them {((M.SWARM + M.TREND < 0) & (M.M_R > 0)).sum()}, Y_C positive in them {((M.SWARM + M.TREND < 0) & (M.Y_C > 0)).sum()}")
print(f"days SWARM+TREND negative: M_R sum {DS.M_R[TS < 0].sum():+.1f}, Y_C sum {DS.Y_C[TS < 0].sum():+.1f}")
