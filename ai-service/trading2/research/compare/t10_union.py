"""Descriptive (not a trial): split T10 / SWARM / TREND trades into SHARED (a same-side trade of another engine within
+-15 min) and DISTINCT, and compare a de-duplicated union with plain stacking. 2024-01 .. 2026-06.
Caveat: SWARM / TREND were designed seeing this period (in-sample numbers)."""
import numpy as np
import pandas as pd
src = open("research/compare/t10_vs_triad.py", encoding="utf-8").read()
exec(src.split("rows = {}")[0])
sec = lambda t: ((t - pd.Timestamp("1970-01-01", tz="UTC")) / pd.Timedelta(seconds=1)).to_numpy()
W = 15 * 60


def twin(a, b):
    """bool per trade of a: b has a same-side entry within +-15 min."""
    out = np.zeros(len(a), bool)
    for sd in (1, -1):
        m = (a.side == sd).to_numpy()
        t = np.sort(sec(b.entry_time[b.side == sd])); x = sec(a.entry_time[m])
        k = np.searchsorted(t, x - W); out[m] = (k < len(t)) & (t[np.minimum(k, len(t) - 1)] <= x + W)
    return out


E = ["T10", "SWARM", "TREND"]
for n in E:
    b = B[n]
    for o in E:
        if o != n:
            b["tw_" + o] = twin(b, B[o])
    b["shared"] = b[[c for c in b if c.startswith("tw_")]].any(axis=1)
    ny = b.entry_time.dt.tz_convert("America/New_York"); h = ny.dt.hour
    b["asia"] = (h >= 18) | (h < 3); b["sun"] = (ny.dt.dayofweek == 6) | ((ny.dt.dayofweek == 0) & (h < 3))

print("=== shared vs distinct trades, per engine")
rows = []
for n in E:
    for lab, g in B[n].groupby("shared"):
        rows.append({"engine": n, "group": "SHARED" if lab else "DISTINCT", "n": len(g), "share%": len(g) / len(B[n]) * 100,
                     "R/trade": g.r.mean(), "total R (book weight)": g.pnl.sum(), "long%": (g.side > 0).mean() * 100,
                     "Asia%": g.asia.mean() * 100, "Sunday%": g.sun.mean() * 100,
                     "R long": g.r[g.side > 0].mean(), "R short": g.r[g.side < 0].mean()})
print(pd.DataFrame(rows).set_index(["engine", "group"]).round(3).to_string())
for n in E:
    print(n, "shared with:", {o: f"{B[n]['tw_' + o].mean():.1%}" for o in E if o != n})


def daily(x):
    return x.groupby("day").pnl.sum().reindex(days, fill_value=0.0)


d = {n: daily(B[n]) for n in E}
dT10u = daily(B["T10"][~B["T10"].shared])
dSWu = daily(B["SWARM"][~B["SWARM"].shared]); dTRu = daily(B["TREND"][~B["TREND"].shared])
print("\n=== correlation of DISTINCT T10 trades (daily) with SWARM+TREND:", round(np.corrcoef(dT10u, d["SWARM"] + d["TREND"])[0, 1], 3),
      "| all T10:", round(np.corrcoef(d["T10"], d["SWARM"] + d["TREND"])[0, 1], 3))

# de-duplicated union: every cluster of same-side entries within 15 min = ONE trade at 0.5R; result = mean r of its members
U = pd.concat([B[n].assign(eng=n)[["entry_time", "side", "r", "day", "eng"]] for n in E]).sort_values("entry_time").reset_index(drop=True)
U["t"] = sec(U.entry_time)
cl = np.zeros(len(U), int); last = {1: -1e18, -1: -1e18}; cid = {1: -1, -1: -1}; c = -1
for k, (t, s) in enumerate(zip(U.t.to_numpy(), U.side.to_numpy())):
    if t - last[s] > W:
        c += 1; cid[s] = c
    cl[k] = cid[s]; last[s] = t
U["cl"] = cl
G = U.groupby("cl").agg(day=("day", "first"), side=("side", "first"), r=("r", "first"), n_eng=("eng", "nunique"))
G["pnl"] = 0.5 * G.r
dU = G.groupby("day").pnl.sum().reindex(days, fill_value=0.0)
print(f"\nunion: {len(U)} trades -> {len(G)} clusters; clusters seen by 2+ engines {(G.n_eng > 1).mean():.1%}; "
      f"R first trade of cluster {G.r.mean():+.3f}; R when 2+ engines agree {G.r[G.n_eng > 1].mean():+.3f}, single {G.r[G.n_eng == 1].mean():+.3f}")
lv = d_lev = daily(B["LEVELS"]) + daily(B["COMPRESS"])
combos = {"SWARM+TREND (stacked)": d["SWARM"] + d["TREND"],
          "SWARM+TREND+T10 (stacked)": d["SWARM"] + d["TREND"] + d["T10"],
          "SWARM+TREND + DISTINCT T10 only": d["SWARM"] + d["TREND"] + dT10u,
          "UNION de-duplicated (0.5R per cluster)": dU,
          "UNION scaled to SWARM+TREND max DD": dU * (stats(d["SWARM"] + d["TREND"])["max_dd_R"] / stats(dU)["max_dd_R"]),
          "T10 alone": d["T10"], "DISTINCT T10 alone": dT10u}
C = {k: {c: stats(v)[c] for c in ("total_R", "max_dd_R", "ret/dd", "pos_months%", "daily_SR_ann", "R_wo_top10%days")} for k, v in combos.items()}
print(pd.DataFrame(C).T.round(2).to_string())
print("\nwith CORE (LEVELS + 0.5 COMPRESS) added:")
C2 = {k: {c: stats(v + lv)[c] for c in ("total_R", "max_dd_R", "ret/dd", "pos_months%", "daily_SR_ann")} for k, v in combos.items() if "alone" not in k}
print(pd.DataFrame(C2).T.round(2).to_string())
