"""Descriptive: are there still against-H4-trend trades AFTER each engine's selection, and how do they do?"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS, costs
from .book_nt_r50 import r50_trades
from .cand_families2 import trend_sign
from .cand_lab import load
from .cand_pool import LAB, POOL_EXIT
from .mp_data import OUT
from .mp_eval import take
from .raw_traits2 import TS, at

WIN = {"19-23": ("2019-01-01", "2023-12-31"), "24-26": ("2024-01-01", "2026-11-05")}


def selected(b) -> dict[str, pd.DataFrame]:
    S = {}
    cand = pd.read_parquet(OUT / "cands.parquet"); P = pd.read_parquet(OUT / "preds_notarget.parquet")
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    k = take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))
    S["MODEL"] = pd.DataFrame({"pos": cand["m"].to_numpy()[k] + 1, "side": cand["side"].to_numpy()[k], "r": P["r"].to_numpy()[k]})
    cs = costs(); r5 = r50_trades(b, cs["commission_lot_rt"] / cs["contract_oz"])["partial"]
    S["$50"] = pd.DataFrame({"pos": r5["m"].to_numpy() + 1, "side": r5["side"].to_numpy(), "r": r5["r"].to_numpy()})
    z = pd.read_csv(REPORTS / "zones_v2_forward_trades.csv")
    S["ZONES (2024+)"] = pd.DataFrame({"pos": at(b.index, z["t_dec"]) + 1, "side": z["side"].to_numpy(), "r": z["r"].to_numpy()})
    c = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "exit", "r"]); c = c[c["exit"] == POOL_EXIT]
    S["COMP"] = pd.DataFrame({"pos": c["m"].to_numpy() + 1, "side": c["side"].to_numpy(), "r": c["r"].to_numpy()})
    lv = pd.read_parquet("research/trials/out/t12_engine_trades.parquet"); lv = lv[lv["src"] == "P1"]
    S["LEVELS"] = pd.DataFrame({"pos": at(b.index, lv["entry_time"]), "side": lv["side"].to_numpy(), "r": lv["r"].to_numpy()})
    tl = pd.read_parquet(TS + "newinfo1_levels_BASE.parquet")
    S["T_LEVELS"] = pd.DataFrame({"pos": at(b.index, tl["t"]), "side": tl["side"].to_numpy(), "r": tl["r"].to_numpy()})
    i5 = pd.read_parquet(TS + "intra5_cd_tp2_book.parquet")
    S["T_TREND"] = pd.DataFrame({"pos": at(b.index, i5["entry_time"]), "side": i5["side"].to_numpy(), "r": i5["r_tp2"].to_numpy()})
    sw = pd.read_parquet(TS + "regime_gate_swarm_books.parquet")
    sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6) & (sw.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))]
    af = pd.read_parquet(TS + "intra_fx_step3_books.parquet"); af = af[af.book.str.startswith("ARM F")]
    s2 = pd.concat([sw[["entry_time", "side", "r"]], af[["entry_time", "side", "r"]]])
    S["T_SWARM (2025+)"] = pd.DataFrame({"pos": at(b.index, s2["entry_time"]), "side": s2["side"].to_numpy(), "r": s2["r"].to_numpy()})
    return {n: d[(d["pos"] >= 0) & d["r"].notna()].reset_index(drop=True) for n, d in S.items()}


def main() -> None:
    b = load()
    n = len(b); tdv = b["tday"].to_numpy(); tday = pd.to_datetime(tdv)
    last = pd.Series(np.arange(n)).groupby(tdv).transform("max").to_numpy()
    o, c_, spr, atr = (b[x].to_numpy() for x in ("open", "close", "spread_px", "atr"))
    cs = costs(); comm = cs["commission_lot_rt"] / cs["contract_oz"]
    tr4 = trend_sign(b, "4h")
    rows = []
    for name, d in selected(b).items():
        p, s = d["pos"].to_numpy(), d["side"].to_numpy()
        e = np.minimum(p + 239, last[p])
        q = d.assign(t=tday[p], tr=tr4[p], m240=s * (c_[e] - o[p]) / atr[p] - (spr[p] + comm) / atr[p])
        q["grp"] = np.select([q["tr"] == q["side"], q["tr"] == 0], ["with", "flat"], "against")
        for w, (a, z) in WIN.items():
            x = q[(q["t"] >= a) & (q["t"] <= z)]
            if len(x) < 50:
                continue
            W, A = x[x["grp"] == "with"], x[x["grp"] == "against"]
            rows.append({"engine": name, "window": w, "trades": len(x), "against_share%": 100 * len(A) / len(x),
                         "R_with": W["r"].mean(), "R_against": A["r"].mean(), "n_against": len(A),
                         "total_R_with": W["r"].sum(), "total_R_against": A["r"].sum(),
                         "m240_with": W["m240"].mean(), "m240_against": A["m240"].mean(),
                         "R_against_by_year": A.groupby(A["t"].dt.year)["r"].mean().round(3).to_dict()})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "selected_trend.csv", index=False)
    pd.set_option("display.width", 260)
    print(R.drop(columns=["R_against_by_year"]).round(3).to_string(index=False))
    for _, x in R.iterrows():
        print(x["engine"], x["window"], "against R by year:", x["R_against_by_year"])


if __name__ == "__main__":
    main()
