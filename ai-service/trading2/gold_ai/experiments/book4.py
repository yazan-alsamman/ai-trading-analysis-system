"""Plan BOOK4_PLAN.md: four-engine portfolio (no-target model, $50 raw, LEVELS <= 2025-06-30, locked zones v2)."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from ..settings import costs
from .book_nt_r50 import r50_trades
from .cand_lab import load
from .mp_data import OUT
from .mp_eval import take

import os
V2 = os.environ.get("BOOK4") == "v2"           # v2: owner allowed LEVELS after 2025-06 (2026-12-12)
PLAN = PKG / "plans" / ("BOOK4_PLAN_v2.md" if V2 else "BOOK4_PLAN.md")
LEVELS_END = pd.Timestamp("2026-11-30" if V2 else "2025-06-30")


def tday_of(b: pd.DataFrame, ts: pd.Series) -> pd.Series:
    ts = pd.to_datetime(ts, utc=True)
    i = b.index.searchsorted(ts.to_numpy(), side="left").clip(0, len(b) - 1)
    return pd.to_datetime(b["tday"].to_numpy()[i])


def engines(b) -> dict[str, pd.DataFrame]:
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    cand = pd.read_parquet(OUT / "cands.parquet")
    P = pd.read_parquet(OUT / "preds_notarget.parquet")
    cand["r"], cand["xi"] = P["r"].to_numpy(), P["xi"].to_numpy()
    cand["t"] = pd.to_datetime(cand["tday"])
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    model = cand[take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))][["m", "side", "r", "t"]]
    r5 = r50_trades(b, comm)["partial"]
    keyM = set(zip(model["m"], model["side"]))
    r5 = r5[[k not in keyM for k in zip(r5["m"], r5["side"])]][["r", "t"]]
    bk = pd.read_parquet("research/trials/out/t12_engine_trades.parquet")
    lv = bk[bk["src"] == "P1"].copy()
    lv["t"] = tday_of(b, lv["entry_time"])
    lv = lv[lv["t"] <= LEVELS_END][["r", "t"]]
    z = pd.read_csv(REPORTS / "zones_v2_forward_trades.csv")
    z["t"] = tday_of(b, z["t_dec"])
    return {"MODEL": model[["r", "t"]], "$50": r5, "LEVELS": lv, "ZONES": z[["r", "t"]]}


def summ(rs: list[pd.DataFrame], days) -> tuple[dict, pd.Series]:
    q = pd.concat(rs)
    d = q.groupby("t")["r"].sum().reindex(days, fill_value=0.0)
    traded = d[d != 0]; eq = d.cumsum(); mo = d.groupby(d.index.to_period("M")).sum()
    return ({"trades": len(q), "per_day": len(q) / len(days), "R/trade": q["r"].mean(), "total_R": d.sum(),
             "dSharpe": d.mean() / d.std() * np.sqrt(252), "days+%": 100 * (traded > 0).mean(),
             "top10%": 100 * d.nlargest(10).sum() / d.sum() if d.sum() > 0 else np.nan,
             "maxDD": (eq - eq.cummax()).min(), "months+": f"{(mo > 0).sum()}/{len(mo)}",
             "R_by_year": d.groupby(d.index.year).sum().round(1).to_dict()}, d)


def main() -> None:
    sha = verify(PLAN)
    log_run("BOOK4", "started", plan=sha[:12])
    b = load()
    E = engines(b)
    alld = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    wins = {"A 2024-01..2025-06": ("2024-01-01", "2025-06-30", ["MODEL", "$50", "LEVELS", "ZONES"]),
            "B 2024-01..2026-11": ("2024-01-01", "2026-11-30", ["MODEL", "$50", "ZONES"] + (["LEVELS"] if V2 else [])),
            "C 2019..2023": ("2019-01-01", "2023-12-31", ["MODEL", "$50", "LEVELS"])}
    rows = []
    for wn, (a, z, names) in wins.items():
        days = alld[(alld >= a) & (alld <= z)]
        f = {n: E[n][(E[n]["t"] >= a) & (E[n]["t"] <= z)] for n in names}
        ds = {}
        for n in names:
            s, ds[n] = summ([f[n]], days)
            rows.append({"window": wn, "book": n, **s})
        combos = [("MODEL", "$50")] + [c for k in range(3, len(names) + 1) for c in itertools.combinations(names, k)]
        for c in combos:
            s, _ = summ([f[n] for n in c], days)
            rows.append({"window": wn, "book": " + ".join(c), **s})
        print(wn, "daily corr:\n", pd.DataFrame(ds).corr().round(2).to_string(), flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / ("book4_v2.csv" if V2 else "book4.csv"), index=False)
    pd.set_option("display.width", 260); pd.set_option("display.max_colwidth", 60)
    print(R.drop(columns=["R_by_year"]).round(3).to_string(index=False))
    for _, x in R[R["book"].str.contains(r"\+")].iterrows():
        print(x["window"], x["book"], x["R_by_year"])
    log_run("BOOK4", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
