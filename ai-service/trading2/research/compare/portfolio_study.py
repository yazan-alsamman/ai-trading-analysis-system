"""Descriptive (not a trial): can a combination of the existing engines give smoother profit (more positive days/months,
better Sharpe, less give-back after big days)? Engines: LEVELS (t11 Y_C), LVL-R (t11 M_R), SWARM, TREND, T10.
All combination rules are causal and fixed here, not tuned. OLD 2019-23 and MAIN 2024-01..2026-06 reported separately."""
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, "research/trials")
from run_t6 import stats
pd.set_option("display.width", 250)
O = "research/trials/out/"; P = "D:/trading_senior/data/processed/"
PER = {"OLD 2019-23": ("2019-01-01", "2024-01-01"), "MAIN 2024-26H1": ("2024-01-01", "2026-07-01")}
sec = lambda t: ((pd.DatetimeIndex(t) - pd.Timestamp("1970-01-01", tz="UTC")) / pd.Timedelta(seconds=1)).to_numpy()


def td(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


def prep(d, rcol, w, name):
    x = pd.DataFrame({"entry_time": pd.DatetimeIndex(d.entry_time), "side": d.side.to_numpy(), "r": d[rcol].to_numpy()})
    x["w"] = w if np.isscalar(w) else np.asarray(w, float)
    x["pnl"] = x.w * x.r; x["day"] = td(x.entry_time); x["eng"] = name
    return x[(x.day >= "2019-01-01") & (x.day < "2026-07-01")].reset_index(drop=True)


yc = pd.read_parquet(O + "t11_book_Y_C.parquet"); mr = pd.read_parquet(O + "t11_book_M_R.parquet")
sw = pd.read_parquet(P + "regime_gate_swarm_books.parquet"); sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
E = {"LEVELS": prep(yc, "r", yc.w, "LEVELS"), "LVL-R": prep(mr, "r", mr.w, "LVL-R"),
     "SWARM": prep(sw, "r", 0.25, "SWARM"), "TREND": prep(pd.read_parquet(P + "intra5_cd_tp2_book.parquet"), "r_tp2", 0.5, "TREND"),
     "T10": prep(pd.read_parquet(O + "t10_book_main.parquet"), "r", 0.5, "T10")}
TRENDS = ["LVL-R", "SWARM", "TREND", "T10"]
days = pd.DatetimeIndex(sorted(set().union(*[set(b.day) for b in E.values()])))
days = days[days.dayofweek != 5]
DS = pd.DataFrame({n: b.groupby("day").pnl.sum().reindex(days, fill_value=0.0) for n, b in E.items()})


def invvol(cols, look=60):
    """each engine scaled to equal trailing daily volatility (previous `look` days only), then summed / n."""
    out = pd.Series(0.0, index=DS.index)
    for c in cols:
        sd = DS[c].rolling(look, min_periods=20).std().shift(1)
        ref = DS[c].std()  # only used to keep the overall scale comparable; scale-free metrics unaffected
        w = (ref / sd).clip(upper=3).fillna(1.0)
        out += DS[c] * w
    return out / len(cols) * len(cols) ** 0.5


def trend_block(cap=4, agree_size=False):
    """trend trades of all trend engines merged; same-side entries within 15 min = one trade (the first); at most `cap`
    trend trades per day in entry order; 0.5R each (1R if 2+ engines in the cluster and agree_size)."""
    U = pd.concat([E[n][["entry_time", "side", "r", "day", "eng"]] for n in TRENDS]).sort_values("entry_time").reset_index(drop=True)
    t = sec(U.entry_time); s = U.side.to_numpy()
    cl = np.empty(len(U), int); last = {1: -1e18, -1: -1e18}; cur = {1: -1, -1: -1}; c = -1
    for k in range(len(U)):
        if t[k] - last[s[k]] > 900:
            c += 1; cur[s[k]] = c
        cl[k] = cur[s[k]]; last[s[k]] = t[k]
    U["cl"] = cl
    G = U.groupby("cl").agg(entry_time=("entry_time", "first"), day=("day", "first"), r=("r", "first"), n=("eng", "nunique"))
    G = G.sort_values("entry_time"); G["k"] = G.groupby("day").cumcount()
    G = G[G.k < cap]
    G["pnl"] = np.where(agree_size & (G.n >= 2), 1.0, 0.5) * G.r
    return G.groupby("day").pnl.sum().reindex(days, fill_value=0.0), len(G)


tb4, n4 = trend_block(4); tb4a, _ = trend_block(4, True); tb2, _ = trend_block(2)
V = {"A all 5 stacked (native sizes)": DS.sum(axis=1),
     "B TRIAD-like: LEVELS+SWARM+TREND": DS.LEVELS + DS.SWARM + DS.TREND,
     "C LEVELS + LVL-R": DS.LEVELS + DS["LVL-R"],
     "D equal-risk (inv vol) all 5": invvol(list(E)),
     "E equal-risk LEVELS + trend-avg": invvol(["LEVELS"]) * 0 + DS.LEVELS + DS[TRENDS].mean(axis=1),
     "F LEVELS + trend block dedup, cap 4/day": DS.LEVELS + tb4,
     "G LEVELS + trend block dedup, cap 2/day": DS.LEVELS + tb2,
     "H LEVELS + trend block cap 4, 1R if 2+ agree": DS.LEVELS + tb4a}
for n in E:
    V["single: " + n] = DS[n]


def giveback(x, q=0.95, h=20):
    """for the best (top 5%) days: sum of the next h trading days / that day's pnl. median and share < -0.5."""
    big = x[x >= x[x != 0].quantile(q)].index
    pos = {d: i for i, d in enumerate(x.index)}
    g = np.array([x.iloc[pos[d] + 1: pos[d] + 1 + h].sum() / x[d] for d in big if pos[d] + h < len(x)])
    return np.median(g), (g < -0.5).mean() * 100


rows = []
for per, (a, b) in PER.items():
    for name, x in V.items():
        x = x[(x.index >= a) & (x.index < b)]
        if (x != 0).sum() < 50:
            continue
        s = stats(x)
        wk = x.groupby(x.index.to_period("W")).sum()
        act = x[x != 0]
        gb, gb50 = giveback(x)
        rows.append({"period": per, "portfolio": name, "total R": s["total_R"], "max DD": s["max_dd_R"], "ret/DD": s["ret/dd"],
                     "Sharpe": s["daily_SR_ann"], "pos days%": (act > 0).mean() * 100, "pos weeks%": (wk[wk != 0] > 0).mean() * 100,
                     "pos months%": s["pos_months%"], "top10 days share%": act.nlargest(10).sum() / x.sum() * 100 if x.sum() > 0 else np.nan,
                     "R w/o top10% days": s["R_wo_top10%days"], "give-back median": gb, "big days given back >50%": gb50})
R = pd.DataFrame(rows).set_index(["period", "portfolio"])
print(R.round(2).to_string())
print(f"\ntrend block cap 4: {n4} trades kept")
print("\nMAIN daily corr:\n", DS[(DS.index >= "2024-01-01")].corr().round(2).to_string())
print("\nOLD daily corr:\n", DS[(DS.index < "2024-01-01")].drop(columns="T10").corr().round(2).to_string())
