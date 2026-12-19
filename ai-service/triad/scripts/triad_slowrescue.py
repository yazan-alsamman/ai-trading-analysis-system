"""SLOW-RESCUE (docs/TRIAD_SLOWRESCUE.md): close a TRIAD trade that is still against us T minutes after entry the first time it
touches +X R. Research only. Writes reports/triad_slowrescue.md."""
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
src = open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0]
exec(src)                                       # bars, idx, A, T (2026 TRIAD book: e, x, side, stop, r, w, book, ep)
from tsr import config  # noqa: E402

RNG = np.random.default_rng(20261130)
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
spr = bars.spread.to_numpy(); tns = idx.as_unit("ns").asi8; N = len(c)


def mk(e, x, side, stop, r, w, brain, year):
    e = np.asarray(e, int); x = np.minimum(np.asarray(x, int), N - 1)
    return pd.DataFrame({"e": e, "x": x, "side": np.asarray(side, int), "stop": np.asarray(stop, float), "r": np.asarray(r, float),
                         "w": np.asarray(w, float), "brain": brain, "year": year, "ep": o[e],
                         "cost": (spr[e] + 0.07 + 0.05) / np.asarray(stop, float)})


books = []
i5 = pd.read_parquet(config.DATA / "processed" / "intra5_cd_tp2_book.parquet")
for y in (2024, 2025, 2026):
    g = i5[i5.entry_time.dt.year == y]
    books.append(mk(g.entry_idx, g.exit_idx_tp2, g.side, A[g.entry_idx.to_numpy() - 1], g.r_tp2, 1.0, "TREND", y))
sw = pd.read_parquet(config.DATA / "processed" / "regime_gate_swarm_books.parquet")
sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
for y in (2024, 2025):
    g = sw[sw.entry_time.dt.year == y]
    books.append(mk(g.entry_idx, g.exit_idx, g.side, 15.0, g.r, 1.0, "SWARM", y))
for b_, nm in (("INTRA-F", "SWARM"), ("v1.2", "LEVELS")):
    g = T[T.book == b_]
    books.append(mk(g.e, g.x, g.side, g.stop, g.r, g.w, nm, 2026))
BK = pd.concat(books, ignore_index=True).dropna(subset=["stop", "r"])
BK = BK[(BK.stop > 0) & (BK.x > BK.e)].reset_index(drop=True)
BK["td"] = (idx[BK.e].tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


@njit(cache=True)
def scan(h, l, c, tns, e, x, side, stop, ep, Tmin, X):
    m = len(e); openT = np.zeros(m, np.bool_); slow = np.zeros(m, np.bool_); touch = np.zeros(m, np.bool_)
    for q in range(m):
        tT = tns[e[q]] + Tmin * 60_000_000_000
        jT = np.searchsorted(tns, tT)
        if jT >= x[q]:
            continue
        openT[q] = True
        slow[q] = side[q] * (c[jT] - ep[q]) / stop[q] < 0
        lvl = ep[q] + side[q] * X * stop[q]
        for j in range(jT + 1, x[q]):
            if (side[q] > 0 and h[j] >= lvl) or (side[q] < 0 and l[j] <= lvl):
                touch[q] = True
                break
    return openT, slow, touch


def rdd(d):
    eq = d.cumsum(); dd = (eq - eq.cummax()).min()
    return float(eq.iloc[-1] / abs(dd)) if dd < 0 else np.nan


rows = []
for Tm in (60, 120, 180):
    for X in (0.0, 0.25, 0.5):
        openT, slow, touch = scan(h, l, c, tns, BK.e.to_numpy(), BK.x.to_numpy(), BK.side.to_numpy(), BK.stop.to_numpy(),
                                  BK.ep.to_numpy(), Tm, X)
        chg_any = np.where(openT & touch, (X - BK.cost.to_numpy()) - BK.r.to_numpy(), 0.0) * BK.w.to_numpy()
        resc = slow & touch
        chg = np.where(resc, chg_any, 0.0)
        for (br, y), g in BK.groupby(["brain", "year"]):
            ii = g.index.to_numpy()
            base_d = (g.r * g.w).groupby(g.td).sum(); new_d = (g.r * g.w + chg[ii]).groupby(g.td).sum()
            pool = ii[openT[ii]]; k = int(slow[ii].sum())
            plc = [chg_any[RNG.choice(pool, k, replace=False)].sum() for _ in range(300)] if 0 < k <= len(pool) else [0.0]
            tot = float(chg[ii].sum())
            rows.append({"brain": br, "year": y, "T min": Tm, "X R": X, "trades": len(ii), "slow %": 100 * k / len(ii),
                         "rescued": int(resc[ii].sum()), "rescued: orig avg R": float(g.r[resc[ii]].mean()) if resc[ii].any() else np.nan,
                         "rescued: new R": float(X - g.cost[resc[ii]].mean()) if resc[ii].any() else np.nan,
                         "R change": tot, "placebo q95": float(np.quantile(plc, 0.95)), "base R": float((g.r * g.w).sum()),
                         "ret/DD base": rdd(base_d), "ret/DD new": rdd(new_d)})
R = pd.DataFrame(rows)
R["year ok"] = (R["R change"] > 0) & (R["R change"] > R["placebo q95"]) & (R["ret/DD new"] >= R["ret/DD base"])
J = R[R.brain.isin(["TREND", "SWARM"])].groupby(["brain", "T min", "X R"])["year ok"].agg(["sum", "count"])
J["PASS"] = J["sum"] == J["count"]
md = ["# SLOW-RESCUE — results\n", "Pre-registration: docs/TRIAD_SLOWRESCUE.md (before the run). R in each brain's own R (LEVELS × weight).\n",
      "## Verdict per cell (PASS = all 3 years: R change > 0, > placebo q95, ret/DD not lower)\n", J.to_markdown(),
      f"\n**Cells passing: {int(J.PASS.sum())}** → {'candidate exit rule(s)' if J.PASS.any() else 'STOP'}\n",
      "\n## All cells\n", R.round(3).to_markdown(index=False)]
(config.REPORTS / "triad_slowrescue.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md[:5]))
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(R[["brain", "year", "T min", "X R", "slow %", "rescued", "rescued: orig avg R", "rescued: new R", "R change", "placebo q95", "base R", "ret/DD base", "ret/DD new"]].round(2).to_string())
