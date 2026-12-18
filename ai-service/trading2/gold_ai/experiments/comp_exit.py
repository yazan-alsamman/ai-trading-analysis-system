"""Plan COMP_EXIT_PLAN.md: six exits for the composite strategy, raw and as BOOK4's fifth engine."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from . import book4
from .book4_weight import stats
from .cand_lab import entries_ok, load
from .cand_pool import LAB
from .exit_lab import context, sim_dyn, stops_targets
from .mp_data import OUT
from .mp_eval import take
from .new_engine_screen import equal_risk

PLAN = PKG / "plans" / "COMP_EXIT_PLAN.md"
LAB_EXITS = {"CUR": "S2_T2_HEOD", "NOTGT": "S2_T0_HEOD", "TRAIL": "S2_TRAIL_HEOD", "S1T2": "S1_T2_HEOD"}


def main() -> None:
    sha = verify(PLAN)
    log_run("COMP_EXIT", "started", plan=sha[:12])
    book4.LEVELS_END = pd.Timestamp("2026-11-30")
    b = load(); E = book4.engines(b)
    cand = pd.read_parquet(OUT / "cands.parquet"); P = pd.read_parquet(OUT / "preds_notarget.parquet")
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    M = cand[take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))]
    keyM = set(zip(M["m"], M["side"]))
    tday = b["tday"].to_numpy()
    lab = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "tday", "exit", "r"])
    X = {k: lab.loc[lab["exit"] == v, ["m", "side", "r"]].assign(t=lambda d: pd.to_datetime(tday[d["m"].to_numpy() + 1]))
         for k, v in LAB_EXITS.items()}
    c = lab.loc[lab["exit"] == "S2_T2_HEOD", ["m", "side"]].drop_duplicates()
    c = c[entries_ok(b, c["m"].to_numpy())].sort_values("m").reset_index(drop=True)
    cs = costs(); comm = cs["commission_lot_rt"] / cs["contract_oz"]
    risks, tg = stops_targets(b, c, context(b), comm)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    args = (o, h, l, b["spread_px"].to_numpy(np.float64), b.index.as_unit("ns").asi8,
            b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy(), (c["m"].to_numpy() + 1).astype(np.int64),
            c["side"].to_numpy().astype(np.int64), risks["atr125"].astype(np.float64))
    for name, td, part in (("DYN_PART", tg["atr125"]["partial"], 1), ("DYN_NONE", np.full(len(c), np.nan), 0)):
        r, *_ = sim_dyn(*args, td.astype(np.float64), part, comm)
        X[name] = c.assign(r=r, t=pd.to_datetime(tday[c["m"].to_numpy() + 1])).dropna(subset=["r"])
    days = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    days = days[(days >= "2018-01-01") & (days <= "2026-11-30")]
    eng = ["MODEL", "$50", "ZONES", "LEVELS"]
    D = pd.DataFrame({n: E[n].groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n in eng})
    N = pd.DataFrame({n: E[n].groupby("t")["r"].size().reindex(days, fill_value=0) for n in eng})
    start = {n: E[n]["t"].min() for n in eng} | {"COMP": pd.Timestamp("2016-01-01"), "LEVELS": pd.Timestamp("2019-01-01")}
    kB = days >= "2024-07-01"; kA = (days >= "2019-01-01") & (days <= "2023-12-31")
    rows = []
    for name in ["CUR", "NOTGT", "TRAIL", "S1T2", "DYN_PART", "DYN_NONE"]:
        x = X[name]
        y = x["t"].dt.year
        x5 = x[[k not in keyM for k in zip(x["m"], x["side"])]]
        D["COMP"] = x5.groupby("t")["r"].sum().reindex(days, fill_value=0.0)
        N["COMP"] = x5.groupby("t")["r"].size().reindex(days, fill_value=0)
        s5 = equal_risk(D, start, eng + ["COMP"], "2024-01")
        old = ["MODEL", "$50", "LEVELS", "COMP"]
        sA = equal_risk(D, start, old, "2019-01")
        stB, stA = stats(s5[kB], N.loc[kB, eng + ["COMP"]].sum(1).mean()), stats(sA[kA], N.loc[kA, old].sum(1).mean())
        row = {"exit": name, "trades": len(x), "R_2019_23": x.loc[(y >= 2019) & (y <= 2023), "r"].mean(),
               "R_2024_26": x.loc[y >= 2024, "r"].mean(), "years_pos": int((x.groupby(y)["r"].mean() > 0).sum()),
               "B_Sharpe": stB["dSharpe"], "B_top10%": stB["top10%"], "B_maxDD": stB["maxDD"], "B_total": stB["total_R"],
               "B_months+": stB["months+"], "A_Sharpe": stA["dSharpe"]}
        rows.append(row)
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
    R = pd.DataFrame(rows)
    cur = R.iloc[0]
    R["passes"] = (R["B_Sharpe"] >= cur["B_Sharpe"] + 0.05) & (R["A_Sharpe"] >= cur["A_Sharpe"]) & (R["B_top10%"] <= cur["B_top10%"] + 3)
    R.loc[0, "passes"] = False
    R.to_csv(REPORTS / "comp_exit.csv", index=False)
    pd.set_option("display.width", 240)
    print(R.round(3).to_string(index=False))
    win = R[R["passes"]].sort_values("B_Sharpe", ascending=False)
    print("CHOSEN:", win["exit"].iloc[0] if len(win) else "CUR (no alternative passes)")
    log_run("COMP_EXIT", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
