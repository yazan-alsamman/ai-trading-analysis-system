"""Plan NEW_ENGINE_SCREEN_PLAN.md: does each raw family (exit S2_T2_HEOD) raise the equal-risk portfolio's daily Sharpe?"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from . import book4
from .book_triad import TS, nyd
from .cand_lab import load
from .cand_pool import LAB, POOL_EXIT

PLAN = PKG / "plans" / "NEW_ENGINE_SCREEN_PLAN.md"
SKIP = {"random", "zones_v2", "pool_dip8_S2T2", "r50_retouch_S2T2"}
WIN = {"A": ("2019-01-01", "2023-12-31", ["MODEL", "$50", "LEVELS", "T_LEVELS", "T_TREND"]),
       "B": ("2025-07-01", "2026-11-05", ["MODEL", "$50", "ZONES", "LEVELS", "T_LEVELS", "T_TREND", "T_SWARM"])}


def equal_risk(D: pd.DataFrame, start: dict, names: list[str], first: str) -> pd.Series:
    days = D.index
    W = pd.DataFrame(1.0, index=days, columns=names)
    for M in pd.period_range(first, days[-1].to_period("M"), freq="M"):
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time
        sd = {}
        for n in names:
            h = (days >= max(a, start[n])) & (days < z)
            sd[n] = D.loc[h, n].std() if h.sum() >= 120 else np.nan
        if not any(np.isnan(x) or x == 0 for x in sd.values()):
            inv = {n: 1 / sd[n] for n in names}; s = sum(inv.values())
            W.loc[(days >= M.start_time) & (days <= M.end_time), names] = [len(names) * inv[n] / s for n in names]
    return (W * D[names]).sum(1)


def sharpe(d):
    return d.mean() / d.std() * np.sqrt(252)


def main() -> None:
    sha = verify(PLAN)
    log_run("NEW_ENGINE_SCREEN", "started", plan=sha[:12])
    book4.LEVELS_END = pd.Timestamp("2026-11-30")
    b = load(); E = book4.engines(b)
    days = pd.bdate_range("2018-01-01", "2026-11-05")
    D = pd.DataFrame({n: E[n].groupby("t")["r"].sum() for n in ["MODEL", "$50", "ZONES", "LEVELS"]}).reindex(days).fillna(0.0)
    v = pd.read_parquet(TS + "v12_daily_R.parquet"); v.index = pd.to_datetime(v.index)
    i5 = pd.read_parquet(TS + "intra5_cd_tp2_book.parquet")
    sw = pd.read_parquet(TS + "regime_gate_swarm_books.parquet")
    sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6) & (sw.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))]
    af = pd.read_parquet(TS + "intra_fx_step3_books.parquet"); af = af[af.book.str.startswith("ARM F")]
    D["T_LEVELS"] = v.v12_R.reindex(days).fillna(0.0)
    D["T_TREND"] = pd.Series(i5.r_tp2.to_numpy(), index=nyd(i5.entry_time)).groupby(level=0).sum().reindex(days).fillna(0.0)
    D["T_SWARM"] = pd.concat([pd.Series(sw.r.to_numpy(), index=nyd(sw.entry_time)),
                              pd.Series(af.r.to_numpy(), index=nyd(af.entry_time))]).groupby(level=0).sum().reindex(days).fillna(0.0)
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "T_LEVELS": pd.Timestamp("2019-01-01"), "T_TREND": pd.Timestamp("2018-01-01"),
             "ZONES": E["ZONES"]["t"].min(), "T_SWARM": pd.Timestamp("2025-01-01")}
    first = {"A": "2019-01", "B": "2024-01"}
    base = {w: equal_risk(D, start, names, first[w]) for w, (_, _, names) in WIN.items()}
    base_sh = {w: sharpe(base[w][(days >= a) & (days <= z)]) for w, (a, z, _) in WIN.items()}
    print("base Sharpe", {w: round(x, 3) for w, x in base_sh.items()}, flush=True)
    rows = []
    for f in sorted(p.stem for p in LAB.glob("*.parquet")):
        if f in SKIP:
            continue
        import pyarrow.parquet as pq
        if not {"tday", "exit", "r"} <= set(pq.read_schema(LAB / f"{f}.parquet").names):
            print(f, "skipped: signals only, no exits stored", flush=True)
            continue
        e = pd.read_parquet(LAB / f"{f}.parquet", columns=["tday", "exit", "r"])
        e = e[e["exit"] == POOL_EXIT]
        if e.empty:
            continue
        D["NEW"] = e.groupby(pd.to_datetime(e["tday"]))["r"].sum().reindex(days).fillna(0.0)
        row = {"family": f}
        for w, (a, z, names) in WIN.items():
            k = (days >= a) & (days <= z)
            ek = e[(pd.to_datetime(e["tday"]) >= a) & (pd.to_datetime(e["tday"]) <= z)]
            withf = equal_risk(D, start | {"NEW": pd.Timestamp("2016-01-01")}, names + ["NEW"], first[w])
            row |= {f"{w}_per_day": len(ek) / k.sum(), f"{w}_R": ek["r"].mean(), f"{w}_Sharpe": sharpe(D.loc[k, "NEW"]),
                    f"{w}_corr": D.loc[k, "NEW"].corr(base[w][k]), f"{w}_dSharpe": sharpe(withf[k]) - base_sh[w]}
        row["pass"] = bool(row["A_dSharpe"] > 0 and row["B_dSharpe"] > 0 and row["A_R"] >= -0.02)
        rows.append(row)
        print(f, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items() if k != "family"}, flush=True)
    R = pd.DataFrame(rows).sort_values("B_dSharpe", ascending=False)
    R.to_csv(REPORTS / "new_engine_screen.csv", index=False)
    pd.set_option("display.width", 240)
    print(R.round(3).to_string(index=False))
    print("PASS:", R.loc[R["pass"], "family"].tolist())
    log_run("NEW_ENGINE_SCREEN", "finished", plan=sha[:12], passed=int(R["pass"].sum()))


if __name__ == "__main__":
    main()
