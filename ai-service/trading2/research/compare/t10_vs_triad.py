"""Descriptive comparison (not a trial): trial-10 engine vs TRIAD TREND (INTRA-5 C+D, TP2) and SWARM (INTRA-F-6 TOP-7, $15,
stop/ATR >= 0.6), plus LEVELS and COMPRESS. Period 2024-01-01 .. 2026-06-30 (our cut; HOLDOUT not used).
Weights as in TRIAD: TREND 0.5 R per trade, SWARM 0.25 R per trade; trial 10 0.5 R; LEVELS as booked; COMPRESS 0.5."""
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, "research/trials")
from run_t6 import stats
P = "D:/trading_senior/data/processed/"
OUT = "research/trials/out/"
D0, D1 = pd.Timestamp("2024-01-01"), pd.Timestamp("2026-07-01")


def td(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


def prep(df, rcol, w, name):
    x = pd.DataFrame({"entry_time": pd.DatetimeIndex(df.entry_time), "side": df.side.to_numpy(), "r": df[rcol].to_numpy()})
    x["pnl"] = w * x.r; x["day"] = td(x.entry_time); x["eng"] = name
    return x[(x.day >= D0) & (x.day < D1)].reset_index(drop=True)


i5 = pd.read_parquet(P + "intra5_cd_tp2_book.parquet")
sw = pd.read_parquet(P + "regime_gate_swarm_books.parquet"); sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
t10 = pd.read_parquet(OUT + "t10_book_main.parquet")
lev = pd.read_parquet(OUT + "t4_book_main.parquet"); com = pd.read_parquet(OUT + "t6_compress_book.parquet")
B = {"T10": prep(t10, "r", 0.5, "T10"), "TREND": prep(i5, "r_tp2", 0.5, "TREND"), "SWARM": prep(sw, "r", 0.25, "SWARM")}
for n, d, w in (("LEVELS", lev, 1.0), ("COMPRESS", com, 0.5)):
    x = pd.DataFrame({"entry_time": pd.DatetimeIndex(d.entry_time), "side": d.side.to_numpy(), "r": d.r.to_numpy(),
                      "pnl": w * d.pnl.to_numpy()})
    x["day"] = td(x.entry_time); x["eng"] = n
    B[n] = x[(x.day >= D0) & (x.day < D1)].reset_index(drop=True)
days = pd.DatetimeIndex(sorted(set(td(pd.read_parquet(P + "pick_quality_trend.parquet", columns=["entry_time"]).entry_time))))
days = days[(days >= D0) & (days < D1) & (days.dayofweek < 6)]
days = days.union(pd.DatetimeIndex(sorted(set().union(*[set(b.day) for b in B.values()]))))
DS = pd.DataFrame({n: b.groupby("day").pnl.sum().reindex(days, fill_value=0.0) for n, b in B.items()})

rows = {}
for n, b in B.items():
    s = stats(DS[n], len(b))
    ny = b.entry_time.dt.tz_convert("America/New_York")
    sun = (ny.dt.day_of_week == 6) | ((ny.dt.day_of_week == 0) & (ny.dt.hour < 3))
    asia = (ny.dt.hour >= 18) | (ny.dt.hour < 3)
    act = DS[n][DS[n] != 0].sort_values(ascending=False)
    rows[n] = {"trades": len(b), "trades/day": len(b) / len(days), "R/trade": b.r.mean(), "total R": DS[n].sum(),
               "max DD": s["max_dd_R"], "ret/DD": s["ret/dd"], "pos months%": s["pos_months%"], "pos days%": s["pos_days%"],
               "Sharpe ann": s["daily_SR_ann"], "top10 days share%": act.head(10).sum() / DS[n].sum() * 100,
               "R w/o top10% days": s["R_wo_top10%days"], "long%": (b.side > 0).mean() * 100,
               "R long": b.r[b.side > 0].mean(), "R short": b.r[b.side < 0].mean(),
               "Sunday-night share of R%": b.pnl[sun].sum() / b.pnl.sum() * 100, "Asia-session share of R%": b.pnl[asia].sum() / b.pnl.sum() * 100}
print("=== each book, 2024-01 .. 2026-06"); print(pd.DataFrame(rows).round(2).to_string())
for y in (2024, 2025, 2026):
    m = DS.index.year == y
    print(y, {n: round(DS.loc[m, n].sum(), 1) for n in DS})
print("\n=== daily correlation"); print(DS.corr().round(3).to_string())
MS = DS.groupby(DS.index.to_period("M")).sum()
print("\n=== monthly correlation"); print(MS.corr().round(3).to_string())
def sec(t):  # times are datetime64[us]; use seconds explicitly
    return ((t - pd.Timestamp("1970-01-01", tz="UTC")) / pd.Timedelta(seconds=1)).to_numpy()


# overlap of trades: T10 entry within +-15 min and same side as a TREND / SWARM entry
for n in ("TREND", "SWARM"):
    hit = 0
    for sd in (1, -1):
        a = np.sort(sec(B[n].entry_time[B[n].side == sd]))
        x = sec(B["T10"].entry_time[B["T10"].side == sd])
        k = np.searchsorted(a, x - 15 * 60)
        hit += ((k < len(a)) & (a[np.minimum(k, len(a) - 1)] <= x + 15 * 60)).sum()
    print(f"T10 trades with a {n} trade same side within 15 min: {hit / len(B['T10']):.1%}")
TS = DS.TREND + DS.SWARM
print(f"\nmonths TREND+SWARM negative: {(MS.TREND + MS.SWARM < 0).sum()}, T10 positive in them: {((MS.TREND + MS.SWARM < 0) & (MS.T10 > 0)).sum()}")
print(f"days TREND+SWARM negative: T10 sum on them {DS.T10[TS < 0].sum():+.1f}; days TREND+SWARM positive: T10 sum {DS.T10[TS > 0].sum():+.1f}")
print(f"top-10 T10 days that are also top-10% days of TREND+SWARM: {DS.T10.nlargest(10).index.isin(TS.nlargest(int(0.1 * (TS != 0).sum())).index).sum()} of 10")
combos = {"CORE (LEVELS+0.5 COMPRESS)": DS.LEVELS + DS.COMPRESS, "TREND+SWARM": TS, "T10": DS.T10,
          "CORE+T10": DS.LEVELS + DS.COMPRESS + DS.T10, "CORE+TREND+SWARM (TRIAD-like)": DS.LEVELS + DS.COMPRESS + TS,
          "CORE+TREND+SWARM+T10": DS.LEVELS + DS.COMPRESS + TS + DS.T10, "TREND+SWARM+T10": TS + DS.T10}
C = {k: {c: stats(v)[c] for c in ("total_R", "max_dd_R", "ret/dd", "pos_months%", "pos_days%", "daily_SR_ann", "R_wo_top10%days")}
     for k, v in combos.items()}
print("\n=== combinations"); print(pd.DataFrame(C).T.round(2).to_string())
print("\n=== monthly table"); print(MS.round(1).to_string())
