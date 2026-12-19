"""REGIME GATE (docs/REGIME_GATE.md): weekly on/off switch for TREND and SWARM, parameters chosen walk-forward each January,
judged on 2019-01 -> 2026-11 vs a same-ON-count random-week placebo. Writes reports/regime_gate.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402

P = config.DATA / "processed"
RNG = np.random.default_rng(20261129)
D = load(); bars = D["bars"]; idx = bars.index
NY = idx.tz_convert("America/New_York")
TD = (NY.tz_localize(None) + pd.Timedelta(hours=6)).normalize()          # trading day (Sunday 18:00 NY -> Monday)
tod = NY.hour * 60 + NY.minute

# ---------------- daily features (one row per trading day)
df = pd.DataFrame({"td": TD, "A": D["A"], "spr": bars.spread.to_numpy(), "c": bars.close.to_numpy(), "tod": tod,
                   "cal": NY.tz_localize(None).normalize()})
day = df.groupby("td").agg(spr=("spr", "median"), close=("c", "last"))
at16 = df[(df.cal == df.td) & (df.tod <= 16 * 60) & (df.tod >= 8 * 60)].groupby("td").A.last()
day["A16"] = at16
day = day.dropna()
day = day[day.index.day_of_week < 5]
day["ca"] = (day.spr + 0.07) / day.A16
mv = day.close.diff().abs()
day["er"] = day.close.diff(20).abs() / mv.rolling(20).sum()
day["ca20"] = day.ca.rolling(20).mean(); day["atr20"] = day.A16.rolling(20).mean()
day["wk"] = day.index - pd.to_timedelta(day.index.day_of_week, unit="D")
# features known at the start of week W = values of the last trading day before W
weeks = pd.Index(sorted(day.wk.unique()))
lastb4 = day.groupby("wk")[["ca20", "atr20", "er"]].last().shift(1).reindex(weeks)
tdays = day.index


def book(name, e, x, r, t_in):
    t_in = pd.DatetimeIndex(t_in)
    tdi = pd.DatetimeIndex((t_in.tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize())
    tdx = TD[np.minimum(np.asarray(x, int), len(idx) - 1)]
    B = pd.DataFrame({"r": np.asarray(r, float), "td": tdi, "tdx": tdx})
    B["wk"] = B.td - pd.to_timedelta(B.td.dt.day_of_week, unit="D")
    return name, B


i5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
BOOKS = [book("TREND", i5.entry_idx, i5.exit_idx_tp2, i5.r_tp2, i5.entry_time)]
SW = pd.read_parquet(P / "regime_gate_swarm_books.parquet")
for var, nm in (("0.9 ATR", "SWARM-ATR"), ("$15", "SWARM-$15")):
    g = SW[SW.stop == var]
    if var == "$15":
        g = g[g.stop_atr >= 0.6]
    BOOKS.append(book(nm, g.entry_idx, g.exit_idx, g.r, g.entry_time))


def shadow_feature(B, N):
    """for each week: shadow R of trades whose EXIT trading day is among the last N trading days before the week."""
    dR = B.groupby("tdx").r.sum().reindex(tdays, fill_value=0.0)
    roll = dR.rolling(N, min_periods=1).sum()
    wk_last = pd.Series(roll.to_numpy(), index=tdays).groupby(day.wk.to_numpy()).last().shift(1)
    return wk_last.reindex(weeks)


def masks(B):
    M = {}
    for c in (0.010, 0.015, 0.020, 0.030, 0.050):
        M[("G-CA", c)] = (lastb4.ca20 <= c)
    for a in (4, 6, 8, 10, 12):
        M[("G-ATR", a)] = (lastb4.atr20 >= a)
    sh = {N: shadow_feature(B, N) for N in (20, 40, 60, 120)}
    for N in sh:
        M[("G-SHADOW", N)] = (sh[N] > 0)
    for e in (0.15, 0.25, 0.35):
        M[("G-ER", e)] = (lastb4.er >= e)
    for c in (0.010, 0.015, 0.020, 0.030, 0.050):
        for N in sh:
            M[("G-COMBO", (c, N))] = (lastb4.ca20 <= c) & (sh[N] > 0)
    return {k: v.fillna(True).astype(bool) for k, v in M.items()}   # unknown (warm-up) -> ON


EVAL0 = pd.Timestamp("2019-01-01")
wyear = pd.Series(weeks.year, index=weeks)


def walk_forward(B, M, gate):
    wR = B.groupby("wk").r.sum().reindex(weeks, fill_value=0.0)
    keys = [k for k in M if k[0] == gate]
    on = pd.Series(True, index=weeks); chosen = {}
    for y in range(2019, 2027):
        past = (weeks < pd.Timestamp(f"{y}-01-01"))
        best = max(keys, key=lambda k: (float((wR[past] * M[k][past]).sum()), float(M[k][past].mean())))
        chosen[y] = best[1]
        cur = wyear.to_numpy() == y
        on[cur] = M[best][cur].to_numpy()
    return on, chosen, wR


def stats(B, on):
    E = B[B.td >= EVAL0]
    keep = on.reindex(E.wk).fillna(True).astype(float).to_numpy()
    dR = E.r.groupby(E.td).sum(); dG = (E.r * keep).groupby(E.td).sum()
    out = {}
    for lab, lo, hi in (("19-23", 2019, 2023), ("24-26", 2024, 2026), ("19-26", 2019, 2026)):
        m = (E.td.dt.year >= lo) & (E.td.dt.year <= hi)
        out[f"R {lab}"] = E.r[m].sum(); out[f"gated {lab}"] = (E.r[m] * keep[m.to_numpy()]).sum()
    for lab, s in (("", dR), ("gated ", dG)):
        eq = s.cumsum(); dd = (eq - eq.cummax()).min()
        out[f"{lab}ret/DD"] = eq.iloc[-1] / abs(dd) if dd < 0 else np.nan
    w = on[weeks >= EVAL0]
    out["ON %"] = 100 * w.mean(); out["switches"] = int((w.astype(int).diff().abs() > 0).sum())
    return out, dG


def placebo(B, on, n=2000):
    E = B[B.td >= EVAL0]
    wR = E.groupby("wk").r.sum().reindex(weeks[weeks >= EVAL0], fill_value=0.0)
    w = on[weeks >= EVAL0]; yr = wR.index.year.to_numpy(); vals = wR.to_numpy()
    tot = np.zeros(n)
    for y in np.unique(yr):
        sel = np.where(yr == y)[0]; k = int(w.to_numpy()[sel].sum())
        if k == 0:
            continue
        for j in range(n):
            tot[j] += vals[RNG.choice(sel, k, replace=False)].sum()
    return np.quantile(tot, 0.95), float((wR * w).sum())


def placebo_shift(B, on, n=2000):
    """POST-HOC (not registered): the gate's own ON/OFF pattern circularly shifted by a random offset (>= 26 weeks) over
    2019-26. Keeps the ON share and run lengths; tests whether the gate's TIMING beats a random timing of the same shape."""
    E = B[B.td >= EVAL0]
    wR = E.groupby("wk").r.sum().reindex(weeks[weeks >= EVAL0], fill_value=0.0).to_numpy()
    w = on[weeks >= EVAL0].to_numpy().astype(float); L = len(w)
    offs = RNG.integers(26, L - 26, n)
    tot = np.array([(wR * np.roll(w, o)).sum() for o in offs])
    return np.quantile(tot, 0.95), float((tot >= (wR * w).sum()).mean())


rows, grid_rows, yearly, daily = [], [], [], {}
GATES = ["G-CA", "G-ATR", "G-SHADOW", "G-ER", "G-COMBO"]
for name, B in BOOKS:
    M = masks(B)
    # fixed-parameter grid (description only)
    for k, m in M.items():
        s, _ = stats(B, m); grid_rows.append({"book": name, "gate": k[0], "param": str(k[1]), **s})
    for gate in GATES:
        on, chosen, wR = walk_forward(B, M, gate)
        s, dG = stats(B, on); q95, tot = placebo(B, on)
        p1 = s["gated 19-23"] >= -0.3 * abs(s["R 19-23"]) if s["R 19-23"] < 0 else s["gated 19-23"] >= 0.7 * s["R 19-23"]
        p2 = s["gated 24-26"] >= 0.8 * s["R 24-26"]
        p3 = tot > q95
        sq95, sp = placebo_shift(B, on)
        rows.append({"book": name, "gate": gate, **s, "placebo q95": q95, "rule1": p1, "rule2": p2, "rule3": p3,
                     "post-hoc shift q95": sq95, "post-hoc shift p": sp,
                     "PASS": p1 and p2 and p3, "params by year": " ".join(f"{y % 100}:{v}" for y, v in chosen.items()),
                     "ON now": bool(on.iloc[-1])})
        daily[(name, gate)] = dG
        E = B[B.td >= EVAL0]; keep = on.reindex(E.wk).fillna(True).astype(float).to_numpy()
        for y, g in E.assign(k=keep).groupby(E.td.dt.year):
            yearly.append({"book": name, "gate": gate, "year": y, "R": g.r.sum(), "gated": (g.r * g.k).sum(),
                           "ON %": 100 * on[wyear == y].mean()})
    print(name, "done", flush=True)

R = pd.DataFrame(rows); G = pd.DataFrame(grid_rows); Y = pd.DataFrame(yearly)
# combined TREND + SWARM-ATR (0.5 : 0.25) ret/DD for gates passing on both
comb = []
for gate in GATES:
    s = 0.5 * daily[("TREND", gate)].reindex(tdays, fill_value=0) + 0.25 * daily[("SWARM-ATR", gate)].reindex(tdays, fill_value=0)
    s = s[s.index >= EVAL0]; eq = s.cumsum(); dd = (eq - eq.cummax()).min()
    comb.append({"gate": gate, "combined R 19-26": eq.iloc[-1], "maxDD": dd, "ret/DD": eq.iloc[-1] / abs(dd),
                 "PASS both": bool(R[(R.gate == gate) & R.book.isin(["TREND", "SWARM-ATR"])].PASS.all())})
C = pd.DataFrame(comb)
# ungated combined reference
ub = []
for name, B in BOOKS[:2]:
    E = B[B.td >= EVAL0]; ub.append(E.r.groupby(E.td).sum() * (0.5 if name == "TREND" else 0.25))
u = pd.concat(ub, axis=1).fillna(0).sum(axis=1).reindex(tdays[tdays >= EVAL0], fill_value=0); eq = u.cumsum(); dd = (eq - eq.cummax()).min()
ref = f"Ungated TREND+SWARM-ATR (0.5:0.25) 2019–26: R {eq.iloc[-1]:.1f}, maxDD {dd:.1f}, ret/DD {eq.iloc[-1] / abs(dd):.2f}"

md = ["# REGIME GATE — results\n", "Pre-registration: docs/REGIME_GATE.md (written before this run). One run. Eval 2019-01 → 2026-11.\n",
      "## Walk-forward gates (verdict table)\n", R.round(3).to_markdown(index=False),
      "\n## Combined TREND + SWARM-ATR\n", ref + "\n", C.round(3).to_markdown(index=False),
      "\n## By year (walk-forward)\n", Y.pivot_table(index=["book", "year"], columns="gate", values="gated").round(1)
      .join(Y[Y.gate == "G-CA"].set_index(["book", "year"]).R.rename("UNGATED")).to_markdown(),
      "\n## ON % by year\n", Y.pivot_table(index=["book", "year"], columns="gate", values="ON %").round(0).to_markdown(),
      "\n## Fixed-parameter grid (description only, NOT the verdict)\n", G.round(3).to_markdown(index=False)]
(config.REPORTS / "regime_gate.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(R.drop(columns=["params by year"]).round(2).to_string()); print(ref); print(C.round(2).to_string())
print(R[["book", "gate", "params by year"]].to_string())
