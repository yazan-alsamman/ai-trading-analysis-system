"""TRIAD P3 small-account lot rounding (docs/TRIAD_SIZING.md). Writes reports/triad_sizing.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
src = open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0]
exec(src)                                    # bars, idx, A, T, START, END, OZ_PER_LOT, STEP
from tsr import config  # noqa: E402

c = bars.close.to_numpy()
PCT = {"v1.2": 0.25, "INTRA-5": 0.125, "INTRA-F": 0.0625}
NAME = {"v1.2": "LEVELS", "INTRA-5": "TREND", "INTRA-F": "SWARM"}
PRI = {"v1.2": 0, "INTRA-5": 1, "INTRA-F": 2}
T = T.assign(pri=T.book.map(PRI)).sort_values(["e", "pri"]).reset_index(drop=True)
E_, X_, S_, ST, R_, W_, BK = (T.e.to_numpy(), T.x.to_numpy(), T.side.to_numpy(), T.stop.to_numpy(), T.r.to_numpy(),
                              T.w.to_numpy(), T.book.to_numpy())
CAP, CRASH = 30, 219.3
a0, a1 = idx.searchsorted(START), idx.searchsorted(END)
ev = sorted([(x, 0, k) for k, x in enumerate(X_)] + [(e, 1, k) for k, e in enumerate(E_)])


def run(dep, method, seed=0):
    rng = np.random.default_rng(seed)
    bal = dep; lots = np.zeros(len(T)); pnl = np.zeros(len(T)); want = np.zeros(len(T))
    acc = {b: 0.0 for b in PCT}; nside = {1: 0, -1: 0}
    for bar, kind, k in ev:
        if kind == 1:
            risk = bal * PCT[BK[k]] / 100 * W_[k]
            ls = risk / (ST[k] * OZ_PER_LOT); want[k] = risk
            if nside[S_[k]] >= CAP:
                continue
            if method == "IDEAL":
                lt = ls
            elif method == "FLOOR":
                lt = np.floor(ls / STEP + 1e-9) * STEP
            elif method == "UP":
                lt = max(np.floor(ls / STEP + 1e-9) * STEP, STEP)
            elif method == "SR":
                f = np.floor(ls / STEP + 1e-9); lt = (f + (rng.random() < ls / STEP - f)) * STEP
            else:                                                       # ACC
                acc[BK[k]] += ls; lt = np.floor(acc[BK[k]] / STEP + 1e-9) * STEP; acc[BK[k]] -= lt
            if lt < STEP * 0.999 and method != "IDEAL":
                continue
            lots[k] = lt; nside[S_[k]] += 1
        elif lots[k] > 0:
            pnl[k] = R_[k] * ST[k] * OZ_PER_LOT * lots[k]; bal += pnl[k]; nside[S_[k]] -= 1
    # equity on M1
    n = a1 - a0; closed = np.zeros(n + 1); S1 = np.zeros(n + 1); S0 = np.zeros(n + 1); SL = np.zeros(n + 1); SS = np.zeros(n + 1)
    o = lots > 0
    e = np.clip(E_[o] - a0, 0, n); x = np.clip(X_[o] - a0, 0, n); q = S_[o] * lots[o] * OZ_PER_LOT
    np.add.at(closed, x, pnl[o]); np.add.at(S1, e, q); np.add.at(S1, x, -q); np.add.at(S0, e, q * T.ep.to_numpy()[o]); np.add.at(S0, x, -q * T.ep.to_numpy()[o])
    oz = lots[o] * OZ_PER_LOT
    np.add.at(SL, e, oz * (S_[o] > 0)); np.add.at(SL, x, -oz * (S_[o] > 0)); np.add.at(SS, e, oz * (S_[o] < 0)); np.add.at(SS, x, -oz * (S_[o] < 0))
    balc = dep + np.cumsum(closed)[:n]; eq = balc + np.cumsum(S1)[:n] * c[a0:a1] - np.cumsum(S0)[:n]
    side_oz = np.maximum(np.cumsum(SL)[:n], np.cumsum(SS)[:n])
    eqs = pd.Series(eq, index=idx[a0:a1])
    daily = eqs.resample("D").last().dropna().diff().dropna()
    opened_risk = lots * ST * OZ_PER_LOT
    fid = {NAME[b]: opened_risk[BK == b].sum() / want[BK == b].sum() for b in PCT}
    out = {"return %": 100 * (eq[-1] - dep) / dep, "equity DD %": 100 * ((eqs - eqs.cummax()) / eqs.cummax()).min(),
           "Sharpe": daily.mean() / daily.std() * np.sqrt(252), "trades": int(o.sum()),
           **{f"fidelity {b}": v for b, v in fid.items()},
           "crash % bal": 100 * (side_oz * CRASH / np.maximum(balc, 1)).max()}
    return out, daily / dep


rows, daily_ideal = [], {}
for dep in (3_000, 5_000, 10_000, 25_000, 50_000):
    s, d_ideal = run(dep, "IDEAL"); rows.append({"deposit": dep, "method": "IDEAL", **s, "corr IDEAL": 1.0})
    for m in ("FLOOR", "UP", "SR", "ACC"):
        seeds = range(10) if m == "SR" else [0]
        res = []
        for sd in seeds:
            s, d = run(dep, m, sd)
            j = pd.concat([d, d_ideal], axis=1).fillna(0)
            s["corr IDEAL"] = j.corr().iloc[0, 1]; res.append(s)
        R = pd.DataFrame(res)
        med = R.median().to_dict()
        if m == "SR":
            med["SR return range"] = f"{R['return %'].min():.0f}…{R['return %'].max():.0f}"
        rows.append({"deposit": dep, "method": m, **med})
    print(dep, "done", flush=True)
D = pd.DataFrame(rows)
# decision rule
wins, lines = {}, []
for dep, g in D.groupby("deposit"):
    ideal_dd = g[g.method == "IDEAL"]["equity DD %"].iloc[0]
    ok = g[(g.method != "IDEAL") & (g["equity DD %"] >= 1.25 * ideal_dd)]       # DD is negative
    best = ok.sort_values("corr IDEAL", ascending=False).method.iloc[0] if len(ok) else "none"
    wins[dep] = best; lines.append(f"- ${dep:,}: **{best}** (IDEAL DD {ideal_dd:.1f}%)")
cnt = pd.Series(list(wins.values())).value_counts()
rec = cnt.index[0] if cnt.iloc[0] >= 4 else "no single method (wins split)"
fl = D[D.method == "FLOOR"]
fok = fl[(fl[[c_ for c_ in D.columns if c_.startswith("fidelity")]] >= 0.9).all(axis=1)].deposit
first_ok = f"${int(fok.min()):,}" if len(fok) else "none of the tested deposits"
md = ["# TRIAD P3 — small-account lot rounding\n", "Pre-registration: docs/TRIAD_SIZING.md. 2026 book, compounding, side cap 30, "
      "risk 0.25 / 0.125 / 0.0625 %. SR = median of 10 seeds.\n", D.round(3).to_markdown(index=False),
      "\n## Decision rule (best corr with IDEAL among methods with DD ≤ 1.25 × IDEAL)\n", *lines,
      f"\n**Recommended: {rec}** (wins: {cnt.to_dict()}).\n",
      f"Smallest tested deposit where FLOOR keeps fidelity ≥ 0.9 for all brains: {first_ok}.\n"]
(config.REPORTS / "triad_sizing.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md))
