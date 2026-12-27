"""UNIFIED_ENGINE_PLAN stage 1: per-family TP ladder from past MFE, E1/E2 ladder exits, exit choice per family each January.
For each decision year Y (2019..2026), from the family's trades with day in [Y-3, Y):
  TP1 = max(q40(MFE), 0.3), TP2 = max(q60, TP1 + 0.2), TP3 = max(q80, TP2 + 0.2)  (R units; MFE = no-target MFE in stage 0)
  family with < 300 trades in the window -> its class's targets.
Exits: E0 = source exit (stage 0 r_e0); E1 = 4 quarters (TP1, TP2, TP3, open to the forced exit), fixed stop;
E2 = E1 + after TP1 the stop moves to entry + commission (effective from the next bar).
Choice: the exit with the best daily Sharpe of the family's raw trades in [Y-3, Y) (each trade 1R). Applies to year Y.
Labels for year-Y targets are simulated for every trade up to the end of Y (training uses past rows with year-Y spec)."""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS, costs
from .cand_lab import load
from .unified_stage0 import DEST, PLAN, TRIAD_COST

YEARS = range(2019, 2027)


@numba.njit(parallel=True, cache=True)
def ladder(o, h, l, c, raw, ei, side, sl_dist, force, tp1, tp2, tp3, be, spread_add, min_spread, slip_mkt, slip_stop, comm):
    n = len(o); m = len(ei)
    r = np.full(m, np.nan); y1 = np.zeros(m, np.int8); y2 = np.zeros(m, np.int8); y3 = np.zeros(m, np.int8)
    for k in numba.prange(m):
        i0 = ei[k]; s = side[k]; fi = force[k]
        if i0 < 0 or i0 >= n or (fi >= 0 and i0 >= fi):
            continue
        sp0 = max(raw[i0] + spread_add, min_spread)
        fill = o[i0] + sp0 + slip_mkt if s > 0 else o[i0] - slip_mkt
        risk = sl_dist[k]
        if not (risk > 0):
            continue
        sl = fill - s * risk
        tps = (fill + s * tp1[k] * risk, fill + s * tp2[k] * risk, fill + s * tp3[k] * risk)
        got = np.zeros(3, np.int8); rem = 1.0; real = 0.0; moved = False
        i = i0; done = False
        while i < n:
            sp = max(raw[i] + spread_add, min_spread)
            first = i == i0
            if not first and fi >= 0 and i >= fi:
                xpx = o[i] - slip_mkt if s > 0 else o[i] + sp + slip_mkt
                real += rem * s * (xpx - fill); rem = 0.0; done = True; break
            if s > 0:
                adv = l[i]; fav = h[i]; op = o[i]
            else:
                adv = h[i] + sp; fav = l[i] + sp; op = o[i] + sp
            if not first and s * (op - sl) <= 0:
                real += rem * s * (op - s * slip_stop - fill); rem = 0.0; done = True; break
            if s * (adv - sl) <= 0:
                real += rem * s * (sl - s * slip_stop - fill); rem = 0.0; done = True; break
            for q in range(3):
                if got[q] == 0:
                    px = tps[q]
                    if (not first and s * (op - px) >= 0) or s * (fav - px) >= 0:
                        got[q] = 1; real += 0.25 * s * (px - fill); rem -= 0.25
            if be[k] and got[0] == 1 and not moved:
                new = fill + s * comm
                if s * (new - sl) > 0:
                    sl = new
                moved = True
            i += 1
        if not done:
            x = n - 1; sp = max(raw[x] + spread_add, min_spread); xpx = c[x] if s > 0 else c[x] + sp
            real += rem * s * (xpx - fill)
        r[k] = (real - comm) / risk; y1[k] = got[0]; y2[k] = got[1]; y3[k] = got[2]
    return r, y1, y2, y3


def targets(T: pd.DataFrame, Y: int) -> pd.DataFrame:
    w = T[(T["t"] >= f"{Y - 3}-01-01") & (T["t"] < f"{Y}-01-01")]

    def q(x):
        t1 = max(np.quantile(x, .4), 0.3); t2 = max(np.quantile(x, .6), t1 + 0.2); t3 = max(np.quantile(x, .8), t2 + 0.2)
        return pd.Series({"tp1": t1, "tp2": t2, "tp3": t3, "n": len(x)})
    fam = w.groupby("family")["mfe"].apply(q).unstack()
    cls = w.groupby("class")["mfe"].apply(q).unstack()
    fc = T.drop_duplicates("family").set_index("family")["class"]
    out = pd.DataFrame(index=fc.index)
    out["class"] = fc
    out = out.join(fam)
    small = out["n"].isna() | (out["n"] < 300)
    for col in ("tp1", "tp2", "tp3"):
        out.loc[small, col] = out.loc[small, "class"].map(cls[col])
    out["src"] = np.where(small, "class", "family"); out["Y"] = Y
    return out.reset_index()


def dsharpe(t: pd.Series, r: pd.Series) -> float:
    d = r.groupby(t).sum()
    d = d.reindex(pd.bdate_range(t.min(), t.max()), fill_value=0.0)
    return float(d.mean() / d.std() * np.sqrt(252)) if d.std() > 0 else np.nan


def main() -> None:
    sha = verify(PLAN); log_run("UNIFIED_STAGE1", "started", plan=sha[:12])
    b = load()
    T = pd.read_parquet(DEST / "trades.parquet")
    T["tid"] = np.arange(len(T))
    o, h, l, c = (b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close"))
    raw = b["spread"].to_numpy(np.float64) * costs()["point"]
    k = TRIAD_COST
    TG, LAB, CH = [], [], []
    for Y in YEARS:
        tg = targets(T, Y); TG.append(tg)
        X = T[T["t"] < f"{Y + 1}-01-01"]
        m = X[["family"]].merge(tg[["family", "tp1", "tp2", "tp3"]], on="family", how="left")
        args = (o, h, l, c, raw, X["pos"].to_numpy(np.int64), X["side"].to_numpy(np.int64), X["sl_dist"].to_numpy(np.float64),
                X["force"].to_numpy(np.int64), m["tp1"].to_numpy(np.float64), m["tp2"].to_numpy(np.float64), m["tp3"].to_numpy(np.float64))
        r1, y1, y2, y3 = ladder(*args, np.zeros(len(X), np.bool_), k["spread_add"], k["min_spread"], k["slip_mkt"], k["slip_stop"], k["comm"])
        r2, _, _, _ = ladder(*args, np.ones(len(X), np.bool_), k["spread_add"], k["min_spread"], k["slip_mkt"], k["slip_stop"], k["comm"])
        L = pd.DataFrame({"tid": X["tid"].to_numpy(), "Y": Y, "r_e1": r1, "r_e2": r2, "y1": y1, "y2": y2, "y3": y3})
        LAB.append(L)
        W = X.assign(r_e1=r1, r_e2=r2)
        W = W[(W["t"] >= f"{Y - 3}-01-01") & (W["t"] < f"{Y}-01-01")]
        for fam, g in W.groupby("family"):
            s = {e: dsharpe(g["t"], g[f"r_{e}"]) for e in ("e0", "e1", "e2")}
            best = max(s, key=lambda e: -np.inf if np.isnan(s[e]) else s[e])
            CH.append({"Y": Y, "family": fam, "trades": len(g), **{f"sharpe_{e}": v for e, v in s.items()}, "exit": best})
        print(Y, "simulated", len(X), flush=True)
    TG = pd.concat(TG, ignore_index=True); LAB = pd.concat(LAB, ignore_index=True); CH = pd.DataFrame(CH)
    TG.to_parquet(DEST / "stage1_targets.parquet"); LAB.to_parquet(DEST / "stage1_labels.parquet"); CH.to_csv(DEST / "stage1_exit_choice.csv", index=False)
    TG.to_csv(REPORTS / "unified_stage1_targets.csv", index=False); CH.to_csv(REPORTS / "unified_stage1_exit_choice.csv", index=False)
    # out-of-sample view: trades of year Y with year-Y spec
    oos = LAB.merge(T[["tid", "t", "family", "class", "r_e0"]], on="tid")
    oos = oos[oos["t"].dt.year == oos["Y"]].merge(CH[["Y", "family", "exit"]], on=["Y", "family"], how="left")
    oos["exit"] = oos["exit"].fillna("e0")
    oos["r_ch"] = np.select([oos["exit"] == "e1", oos["exit"] == "e2"], [oos["r_e1"], oos["r_e2"]], oos["r_e0"])
    oos["period"] = np.where(oos["t"] < "2024-01-01", "2019-23", "2024-26")
    pd.set_option("display.width", 220)
    S = oos.groupby("period").agg(trades=("tid", "size"), E0=("r_e0", "mean"), E1=("r_e1", "mean"), E2=("r_e2", "mean"),
                                  chosen=("r_ch", "mean"), hit_TP1=("y1", "mean"), hit_TP2=("y2", "mean"), hit_TP3=("y3", "mean"))
    print(S.round(4).to_string())
    print("exit chosen (family-years):", CH["exit"].value_counts().to_dict())
    print("targets median by year:", TG.groupby("Y")[["tp1", "tp2", "tp3"]].median().round(2).to_dict("index"))
    S.to_csv(REPORTS / "unified_stage1_summary.csv")
    oos.groupby(["period", "class"]).agg(E0=("r_e0", "mean"), E1=("r_e1", "mean"), E2=("r_e2", "mean"), chosen=("r_ch", "mean"),
                                         hit_TP1=("y1", "mean")).round(4).to_csv(REPORTS / "unified_stage1_by_class.csv")
    log_run("UNIFIED_STAGE1", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
