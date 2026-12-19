"""Plan TREND_FILTER_PLAN.md: drop against-H4-trend selected trades; BOOK5 + TRIAD daily Sharpe in A (2019-23) and B (2025-07..2026-11)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from .book4 import tday_of
from .book_nt_r50 import r50_trades
from .book_triad import END, TS, nyd, st
from .cand_families2 import trend_sign
from .cand_lab import load
from .cand_pool import LAB, POOL_EXIT
from .mp_data import OUT
from .mp_eval import take
from .new_engine_screen import equal_risk
from .raw_traits2 import at

PLAN = PKG / "plans" / "TREND_FILTER_PLAN.md"
OURS = ["MODEL", "$50", "ZONES", "LEVELS", "COMP"]
TRI = {"T_LEVELS": 1.0, "T_TREND": 0.5, "T_SWARM": 0.25}
ARMS = {"BASE": [], "F_ALL": OURS + list(TRI), "F_TS": ["T_TREND", "T_SWARM"], "F_NO50": [e for e in OURS + list(TRI) if e != "$50"]}


def trades(b) -> dict[str, pd.DataFrame]:
    """Each: pos (entry bar), side, r, t (day)."""
    tday = pd.to_datetime(b["tday"].to_numpy())
    T = {}
    cand = pd.read_parquet(OUT / "cands.parquet"); P = pd.read_parquet(OUT / "preds_notarget.parquet")
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    k = take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))
    M = pd.DataFrame({"m": cand["m"].to_numpy()[k], "side": cand["side"].to_numpy()[k], "r": P["r"].to_numpy()[k]})
    keyM = set(zip(M["m"], M["side"]))
    T["MODEL"] = M.assign(pos=M["m"] + 1, t=pd.to_datetime(cand["tday"].to_numpy()[k]))
    cs = costs(); r5 = r50_trades(b, cs["commission_lot_rt"] / cs["contract_oz"])["partial"]
    r5 = r5[[x not in keyM for x in zip(r5["m"], r5["side"])]]
    T["$50"] = r5.assign(pos=r5["m"] + 1)
    z = pd.read_csv(REPORTS / "zones_v2_forward_trades.csv")
    T["ZONES"] = pd.DataFrame({"pos": at(b.index, z["t_dec"]) + 1, "side": z["side"], "r": z["r"], "t": tday_of(b, z["t_dec"]).to_numpy()})
    lv = pd.read_parquet("research/trials/out/t12_engine_trades.parquet"); lv = lv[lv["src"] == "P1"]
    lv = pd.DataFrame({"pos": at(b.index, lv["entry_time"]), "side": lv["side"].to_numpy(), "r": lv["r"].to_numpy(),
                       "t": tday_of(b, lv["entry_time"]).to_numpy()})
    T["LEVELS"] = lv[lv["t"] <= pd.Timestamp("2026-11-30")]
    c = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "tday", "exit", "r"]); c = c[c["exit"] == POOL_EXIT]
    c = c[[x not in keyM for x in zip(c["m"], c["side"])]]
    T["COMP"] = pd.DataFrame({"pos": c["m"].to_numpy() + 1, "side": c["side"].to_numpy(), "r": c["r"].to_numpy(), "t": pd.to_datetime(c["tday"]).to_numpy()})
    tl = pd.read_parquet(TS + "newinfo1_levels_BASE.parquet")
    T["T_LEVELS"] = pd.DataFrame({"pos": at(b.index, tl["t"]), "side": tl["side"].to_numpy(), "r": (tl["r"] * tl["u"]).to_numpy(), "t": nyd(tl["t"])})
    i5 = pd.read_parquet(TS + "intra5_cd_tp2_book.parquet")
    T["T_TREND"] = pd.DataFrame({"pos": at(b.index, i5["entry_time"]), "side": i5["side"].to_numpy(), "r": i5["r_tp2"].to_numpy(), "t": nyd(i5["entry_time"])})
    sw = pd.read_parquet(TS + "regime_gate_swarm_books.parquet")
    sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6) & (sw.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))]
    af = pd.read_parquet(TS + "intra_fx_step3_books.parquet"); af = af[af.book.str.startswith("ARM F")]
    s2 = pd.concat([sw[["entry_time", "side", "r"]], af[["entry_time", "side", "r"]]])
    T["T_SWARM"] = pd.DataFrame({"pos": at(b.index, s2["entry_time"]), "side": s2["side"].to_numpy(), "r": s2["r"].to_numpy(), "t": nyd(s2["entry_time"])})
    tr4 = trend_sign(b, "4h")
    out = {}
    for n, d in T.items():
        d = d[d["pos"] >= 0].reset_index(drop=True)[["pos", "side", "r", "t"]]
        d["t"] = pd.to_datetime(d["t"])
        d["against"] = (tr4[d["pos"].to_numpy()] == -d["side"].to_numpy())
        out[n] = d
    return out


def main() -> None:
    sha = verify(PLAN)
    log_run("TREND_FILTER", "started", plan=sha[:12])
    b = load(); T = trades(b)
    days = pd.bdate_range("2018-01-01", END)
    kA = (days >= "2019-01-01") & (days <= "2023-12-31"); kB = (days >= "2025-07-01") & (days <= END)
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    rows, removed = [], []
    for arm, filt in ARMS.items():
        D = {}
        for n, d in T.items():
            x = d[~d["against"]] if n in filt else d
            if n in filt:
                for w, k in (("A", (d["t"] >= "2019-01-01") & (d["t"] <= "2023-12-31")), ("B", (d["t"] >= "2025-07-01") & (d["t"] <= END))):
                    y = d[k & d["against"]]
                    removed.append({"arm": arm, "engine": n, "window": w, "removed": len(y), "of": int(k.sum()), "R_removed": y["r"].sum()})
            D[n] = x.groupby("t")["r"].sum().reindex(days, fill_value=0.0)
        D = pd.DataFrame(D)
        res = {}
        # B: BOOK5 (5 engines) + TRIAD from 2025-01
        b5 = equal_risk(D, start, OURS, "2024-01")
        tri = (D[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
        BK = pd.DataFrame({"BOOK5": b5, "TRIAD": tri})
        res["B"] = equal_risk(BK, {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")}, ["BOOK5", "TRIAD"], "2024-01")
        # A: MODEL, $50, LEVELS, COMP + TRIAD (T_LEVELS + 0.5 T_TREND)
        oA = equal_risk(D, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
        tA = D["T_LEVELS"] + 0.5 * D["T_TREND"]
        BA = pd.DataFrame({"OURS": oA, "TRIAD": tA})
        res["A"] = equal_risk(BA, {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
        for w, k in (("A", kA), ("B", kB)):
            rows.append({"arm": arm, "window": w, **st(res[w][k]), "total": res[w][k].sum()})
    R = pd.DataFrame(rows); X = pd.DataFrame(removed)
    R.to_csv(REPORTS / "trend_filter.csv", index=False); X.to_csv(REPORTS / "trend_filter_removed.csv", index=False)
    pd.set_option("display.width", 260)
    print(R.round(3).to_string(index=False)); print(X.round(1).to_string(index=False))
    S = R.pivot(index="arm", columns="window", values="dSharpe"); Tp = R.pivot(index="arm", columns="window", values="top10%")
    base = S.loc["BASE"]; ok = []
    for a in S.index.drop("BASE"):
        ca = S.loc[a, "A"] >= base["A"] + 0.10 and S.loc[a, "B"] >= base["B"]
        cb = S.loc[a, "B"] >= base["B"] + 0.10 and S.loc[a, "A"] >= base["A"]
        if (ca or cb) and Tp.loc[a, "B"] <= Tp.loc["BASE", "B"] + 3:
            ok.append(a)
    ch = max(ok, key=lambda a: S.loc[a, "B"]) if ok else None
    print("PASSING:", ok, "| CHOSEN:", ch or "none -> no filter")
    log_run("TREND_FILTER", "finished", plan=sha[:12], chosen=str(ch))


if __name__ == "__main__":
    main()
