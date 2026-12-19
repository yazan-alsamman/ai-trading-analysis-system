"""MICRO TIMING check (docs/MICRO.md): does the micro MOVE probability at entry separate good and bad TRIAD trades?
Research only. Writes reports/micro_timing.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from numba import njit

sys.path.insert(0, "src"); sys.path.insert(0, "scripts")
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

RNG = np.random.default_rng(20261130)
S_PCT, MOVE_MIN = 0.004, 120
b1 = load_bars("XAUUSD", start="2018-12-01", allow_lockbox=True)
b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet"); b2 = b2[b2.index > b1.index[-1]]
b = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index(); b = b[~b.index.duplicated()]
idx = b.index; n = len(b); t_ns = idx.as_unit("ns").asi8
o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
tv, spr = b.tick_volume.to_numpy().astype(float), b.spread.to_numpy()
ny = idx.tz_convert("America/New_York").tz_localize(None)
td = (ny + pd.Timedelta(hours=6)).normalize(); tod = ny.hour * 60 + ny.minute

# ---------------- full-length micro feature arrays (same definitions as micro_step0.py)
B = b[["open", "high", "low", "close"]]
m5 = B.resample("5min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
pc = m5.close.shift(); tr = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
m5["atr"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
rng5 = (m5.high - m5.low).replace(0, np.nan)
m5["body"] = (m5.close - m5.open) / rng5; m5["uw"] = (m5.high - m5[["open", "close"]].max(axis=1)) / rng5
m5["lw"] = (m5[["open", "close"]].min(axis=1) - m5.low) / rng5; m5["cl"] = (m5.close - m5.low) / rng5
m15 = B.resample("15min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
r15 = (m15.high - m15.low).replace(0, np.nan)
m15f = pd.DataFrame({"m15_body": (m15.close - m15.open) / r15, "m15_uw": (m15.high - m15[["open", "close"]].max(axis=1)) / r15,
                     "m15_lw": (m15[["open", "close"]].min(axis=1) - m15.low) / r15, "m15_cl": (m15.close - m15.low) / r15})
cs, hs, ls = pd.Series(c), pd.Series(h), pd.Series(l)
FULL = {}
for w in (30, 60):
    FULL[f"hh{w}"] = hs.rolling(w).max().to_numpy(); FULL[f"ll{w}"] = ls.rolling(w).min().to_numpy()
    FULL[f"ph{w}"] = hs.shift(1).rolling(w).max().to_numpy(); FULL[f"pl{w}"] = ls.shift(1).rolling(w).min().to_numpy()
d1 = cs.diff()
FULL["volr"] = (d1.rolling(15).std() / d1.rolling(60).std()).to_numpy()
tvs = pd.Series(tv); FULL["tvr"] = (tvs.rolling(15).sum() / (tvs.rolling(120).sum() / 8)).to_numpy()
FULL["sprr"] = (pd.Series(spr) / pd.Series(spr).rolling(60).median()).to_numpy()
FULL["p60h"] = hs.shift(5).rolling(60).max().to_numpy(); FULL["p60l"] = ls.shift(5).rolling(60).min().to_numpy()
FULL["h5"] = hs.rolling(5).max().to_numpy(); FULL["l5"] = ls.rolling(5).min().to_numpy()
FULL["shi"] = 59 - hs.rolling(60).apply(np.argmax, raw=True).to_numpy()
FULL["slo"] = 59 - ls.rolling(60).apply(np.argmin, raw=True).to_numpy()
print("full arrays ready", flush=True)


def feats(I):
    t = idx[I]
    bk5 = (t + pd.Timedelta(minutes=1)).floor("5min") - pd.Timedelta(minutes=5)       # last completed M5 bucket
    bk15 = (t + pd.Timedelta(minutes=1)).floor("15min") - pd.Timedelta(minutes=15)
    F = pd.DataFrame(index=np.arange(len(I)))
    atr5 = m5.atr.reindex(bk5).to_numpy()
    for lag in (0, 1, 2):
        sh = m5[["body", "uw", "lw", "cl"]].shift(lag).reindex(bk5)
        for col in sh:
            F[f"m5_{col}_{lag}"] = sh[col].to_numpy()
    for col in m15f:
        F[col] = m15f[col].reindex(bk15).to_numpy()
    for nn in (1, 3, 5, 10, 15, 30, 60):
        F[f"ret{nn}"] = (c[I] - c[I - nn]) / atr5
    for w in (30, 60):
        hh, ll = FULL[f"hh{w}"][I], FULL[f"ll{w}"][I]
        F[f"pos{w}"] = (c[I] - ll) / np.where(hh - ll > 0, hh - ll, np.nan); F[f"rng{w}"] = (hh - ll) / atr5
        F[f"brk{w}"] = np.where(c[I] > FULL[f"ph{w}"][I], 1, np.where(c[I] < FULL[f"pl{w}"][I], -1, 0))
    F["volr"] = FULL["volr"][I]; F["tvr"] = FULL["tvr"][I]; F["sprr"] = FULL["sprr"][I]
    F["sweep"] = np.where((FULL["h5"][I] > FULL["p60h"][I]) & (c[I] < FULL["p60h"][I]), -1,
                          np.where((FULL["l5"][I] < FULL["p60l"][I]) & (c[I] > FULL["p60l"][I]), 1, 0))
    F["since_hi60"] = FULL["shi"][I]; F["since_lo60"] = FULL["slo"][I]
    S = S_PCT * c[I]
    for st in (5.0, 10.0):
        F[f"d{int(st)}"] = (c[I] - np.round(c[I] / st) * st) / S
    F["tod"] = tod[I]; F["wd"] = td[I].dayofweek
    return F


# ---------------- training grid (Step 0 moments) with the MOVE label
cand = np.flatnonzero((ny.minute % 5 == 4) & ((tod >= 18 * 60 + 30) | (tod <= 14 * 60 + 55)) & (td.dayofweek < 5))
cand = cand[(cand > 300) & (cand < n - 2)]
cand = cand[(idx[cand] - idx[cand - 240]) <= pd.Timedelta(minutes=260)]
cal = cal_mod.load_all(); ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts
evn = np.sort(pd.DatetimeIndex(ev).tz_convert("UTC").as_unit("ns").asi8)
k = np.searchsorted(evn, t_ns[cand], side="right")
nxt = np.where(k < len(evn), evn[np.minimum(k, len(evn) - 1)], np.iinfo(np.int64).max)
cand = cand[(nxt - t_ns[cand]) > 10 * 60_000_000_000]
day_end = (pd.DatetimeIndex(td[cand]) + pd.Timedelta(hours=16, minutes=55)).tz_localize("America/New_York").tz_convert("UTC")
jmove = np.searchsorted(t_ns, np.minimum(t_ns[cand] + MOVE_MIN * 60_000_000_000, day_end.as_unit("ns").asi8), side="right") - 1


@njit(cache=True)
def move_lab(o, h, l, c, cand, jmove, spct):
    out = np.zeros(len(cand), np.int8)
    for q in range(len(cand)):
        i = cand[q]; e = o[i + 1]; S = spct * c[i]
        for j in range(i + 1, jmove[q] + 1):
            if h[j] >= e + S or l[j] <= e - S:
                out[q] = 1; break
    return out


mv = move_lab(o, h, l, c, cand, jmove, S_PCT)
G = feats(cand); gy = td[cand].year.to_numpy()
FEATS = list(G.columns)
print("grid", len(cand), flush=True)

# ---------------- trade books
def tday(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


P = config.DATA / "processed"
i5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
books = [pd.DataFrame({"brain": "TREND", "t": i5.entry_time, "r": i5.r_tp2})]
sw = pd.read_parquet(P / "regime_gate_swarm_books.parquet"); sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
sw = sw[sw.entry_time < pd.Timestamp("2026-01-01", tz="UTC")]
books.append(pd.DataFrame({"brain": "SWARM", "t": sw.entry_time, "r": sw.r}))
acc = open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0]
ns2 = {}
exec(acc, ns2)
T = ns2["T"]
books.append(pd.DataFrame({"brain": "SWARM", "t": T[T.book == "INTRA-F"].t_in, "r": T[T.book == "INTRA-F"].r}))
books.append(pd.DataFrame({"brain": "LEVELS", "t": T[T.book == "v1.2"].t_in, "r": T[T.book == "v1.2"].r * T[T.book == "v1.2"].w}))
TR = pd.concat(books, ignore_index=True)
TR["t"] = pd.DatetimeIndex(TR.t).tz_convert("UTC")
TR = TR[(TR.t >= pd.Timestamp("2024-01-01", tz="UTC"))].reset_index(drop=True)
TR["y"] = TR.t.dt.year; TR["td"] = tday(TR.t)
TR["i"] = np.searchsorted(t_ns, pd.DatetimeIndex(TR.t).as_unit("ns").asi8, side="left") - 1
X = feats(TR.i.to_numpy())

TR["p"] = np.nan; TR["thr20"] = np.nan; TR["thr40"] = np.nan
for Y in (2024, 2025, 2026):
    trn = (gy < Y) & (gy >= 2019)
    m = LGBMClassifier(**PARAMS, random_state=0).fit(G[trn].to_numpy(), mv[trn])
    prev = m.predict_proba(G[gy == Y - 1].to_numpy())[:, 1]
    sel = (TR.y == Y).to_numpy()
    TR.loc[sel, "p"] = m.predict_proba(X[sel].to_numpy())[:, 1]
    TR.loc[sel, "thr20"] = np.quantile(prev, 0.2); TR.loc[sel, "thr40"] = np.quantile(prev, 0.4)
    print(Y, "scored", flush=True)


def rdd(g):
    d = g.groupby("td").r.sum().sort_index(); eq = d.cumsum(); dd = (eq - eq.cummax()).min()
    return float(eq.iloc[-1] / abs(dd)) if dd < 0 else np.nan


rows = []
for (br, Y), g in TR.groupby(["brain", "y"]):
    for f in ("thr20", "thr40"):
        skip = (g.p < g[f]).to_numpy(); kept = g[~skip]
        pl = []
        for _ in range(500):
            sk = np.zeros(len(g), bool); sk[RNG.choice(len(g), skip.sum(), replace=False)] = True
            pl.append(rdd(g[~sk]))
        r1 = g[skip].r.mean() < kept.r.mean(); r2 = rdd(kept) > np.nanquantile(pl, 0.95); r3 = kept.r.sum() >= 0.9 * g.r.sum()
        rows.append({"brain": br, "year": Y, "filter": "F20" if f == "thr20" else "F40", "trades": len(g), "skipped": int(skip.sum()),
                     "R all": g.r.mean(), "R skipped": g[skip].r.mean(), "R kept": kept.r.mean(), "tot all": g.r.sum(),
                     "tot kept": kept.r.sum(), "ret/DD all": rdd(g), "ret/DD kept": rdd(kept), "placebo q95": np.nanquantile(pl, 0.95),
                     "rule1": r1, "rule2": r2, "rule3": r3, "year pass": r1 and r2 and r3})
R = pd.DataFrame(rows)
qs = TR.groupby(["brain", pd.qcut(TR.p, 5, labels=["Q1 low", "Q2", "Q3", "Q4", "Q5 high"])], observed=True).r.agg(["size", "mean"]).round(3)
F20 = R[R["filter"] == "F20"]
verd = {b_: int(F20[F20.brain == b_]["year pass"].sum()) for b_ in ("TREND", "SWARM")}
ok = all(v >= 2 for v in verd.values())
md = ["# MICRO TIMING check — micro MOVE probability vs TRIAD trades\n",
      "Pre-registration: docs/MICRO.md (TIMING check). Research only. R in each book's own units.\n",
      R.round(3).to_markdown(index=False), "\n### R by MOVE-probability quintile (all years 2024–2026 pooled)\n", qs.to_markdown(),
      f"\nF20 years passed: TREND {verd['TREND']}/3, SWARM {verd['SWARM']}/3.\n",
      f"**Verdict: {'PASS → candidate for a TRIAD v3 shadow track (user decision)' if ok else 'STOP — micro timing does not help TRIAD'}**\n"]
(config.REPORTS / "micro_timing.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md))
